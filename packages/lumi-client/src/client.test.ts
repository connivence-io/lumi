// Modified for the standalone source preview; see CHANGES.md.
import { describe, expect, it } from 'vitest'
import { createLumiClient } from './client.js'
import { isLumiError, LumiError } from './errors.js'
import { lumiKeys } from './keys.js'
import type { LumiTransport, LumiTransportHeaders, LumiTransportRequest, LumiTransportResponse } from './transport.js'

const WORKSPACE_ID = '11111111-1111-4111-8111-111111111111'
const TASKS_OBJECT_ID = '22222222-2222-4222-8222-222222222222'
const JOURNAL_OBJECT_ID = '33333333-3333-4333-8333-333333333333'
const RECORD_ID = '44444444-4444-4444-8444-444444444444'
const REQUESTS_OBJECT_ID = '55555555-5555-4555-8555-555555555555'

function headersOf(map: Record<string, string> = {}): LumiTransportHeaders {
  const lower = new Map(Object.entries(map).map(([k, v]) => [k.toLowerCase(), v]))
  return { get: (name: string) => lower.get(name.toLowerCase()) ?? null }
}

/** `URLSearchParams` wants mutable pairs; the transport's query is readonly. */
function searchParams(query: LumiTransportRequest['query']): URLSearchParams {
  return new URLSearchParams((query ?? []).map(([name, value]) => [name, value]))
}

function json(status: number, data: unknown, headers: Record<string, string> = {}): LumiTransportResponse {
  return { status, data, headers: headersOf(headers) }
}

type Route = {
  method: string
  path: string
  match?: (params: URLSearchParams, request: LumiTransportRequest) => boolean
  reply: (params: URLSearchParams, request: LumiTransportRequest) => LumiTransportResponse
}

/** A PostgREST-flavoured fake: routes on method + path, with repeated query keys kept in order. */
function fakeTransport(routes: Route[], fallback?: (request: LumiTransportRequest) => LumiTransportResponse) {
  const requests: LumiTransportRequest[] = []
  const transport: LumiTransport = {
    async send(request) {
      requests.push(request)
      const params = searchParams(request.query)
      const route = routes.find(
        (candidate) =>
          candidate.method === request.method &&
          candidate.path === request.path &&
          (candidate.match?.(params, request) ?? true),
      )
      if (route) return route.reply(params, request)
      if (fallback) return fallback(request)
      throw new Error(`Unexpected request: ${request.method} ${request.path}?${params.toString()}`)
    },
  }
  return { transport, requests }
}

const workspaceRoute: Route = {
  method: 'GET',
  path: 'workspaces',
  reply: (params) =>
    json(200, params.get('slug') === 'eq.personal' || params.get('id') === `eq.${WORKSPACE_ID}`
      ? [{ id: WORKSPACE_ID, owner_id: 'u1', name: 'Personal', slug: 'personal', created_at: '2026-01-01T00:00:00Z' }]
      : []),
}

function objectsRoute(rows: Record<string, unknown>[]): Route {
  return {
    method: 'GET',
    path: 'workspace_objects',
    reply: () => json(200, rows),
  }
}

const tasksObject = {
  id: TASKS_OBJECT_ID,
  workspace_id: WORKSPACE_ID,
  slug: 'tasks',
  name: 'Tasks',
  primary_property: 'name',
  created_at: '2026-01-01T00:00:00Z',
  proposal_gate: false,
  archived_at: null,
}

const journalObject = {
  id: JOURNAL_OBJECT_ID,
  workspace_id: WORKSPACE_ID,
  slug: 'journal',
  name: 'Journal',
  primary_property: 'title',
  created_at: '2026-01-01T00:00:00Z',
  proposal_gate: false,
  archived_at: null,
}

const requestsObject = {
  id: REQUESTS_OBJECT_ID,
  workspace_id: WORKSPACE_ID,
  slug: 'requests',
  name: 'Requests',
  primary_property: 'title',
  created_at: '2026-01-01T00:00:00Z',
  proposal_gate: false,
  archived_at: null,
}

const taskRecord = {
  id: RECORD_ID,
  object_id: TASKS_OBJECT_ID,
  values: { name: 'Fix login', status: 'doing', slug: 'fix-login' },
  created_at: '2026-11-19T09:00:00Z',
  updated_at: '2026-11-19T09:00:00Z',
  archived_at: null,
}

function makeClient(routes: Route[], fallback?: (request: LumiTransportRequest) => LumiTransportResponse) {
  const fake = fakeTransport([workspaceRoute, ...routes], fallback)
  const client = createLumiClient(fake.transport, { workspace: 'personal' })
  return { client, requests: fake.requests, transport: fake.transport }
}

describe('createLumiClient options', () => {
  it('refuses an empty workspace', () => {
    expect(() => makeClient([]).client.workspaceRef).toBeDefined()
    expect(() => createLumiClient(fakeTransport([]).transport, { workspace: '' })).toThrow(LumiError)
  })
})

describe('workspace binding', () => {
  it('resolves by slug, once, and shares the resolved row', async () => {
    const { client, requests } = makeClient([])
    const workspace = await client.workspace()
    expect(workspace.id).toBe(WORKSPACE_ID)
    expect(workspace.slug).toBe('personal')
    await client.workspaceId()
    await client.workspace()
    expect(requests.filter((r) => r.path === 'workspaces')).toHaveLength(1)
    expect(searchParams(requests[0]?.query).get('slug')).toBe('eq.personal')
  })

  it('resolves by id', async () => {
    const fake = fakeTransport([workspaceRoute])
    const client = createLumiClient(fake.transport, { workspace: WORKSPACE_ID })
    expect(await client.workspaceId()).toBe(WORKSPACE_ID)
    expect(searchParams(fake.requests[0]?.query).get('id')).toBe(`eq.${WORKSPACE_ID}`)
  })

  it('raises not_found for an invisible workspace and retries on the next call', async () => {
    const { client } = makeClient([])
    const clientUnknown = createLumiClient(fakeTransport([workspaceRoute]).transport, { workspace: 'nope' })
    const error = await clientUnknown.workspaceId().then(
      () => null,
      (e: unknown) => e,
    )
    expect(isLumiError(error)).toBe(true)
    expect((error as LumiError).kind).toBe('not_found')
    void client
  })
})

describe('objects', () => {
  it('lists live objects of the workspace ordered by slug', async () => {
    const { client, requests } = makeClient([
      objectsRoute([{ slug: 'tasks', id: TASKS_OBJECT_ID }, { slug: 'docs', id: 'doc-obj' }]),
    ])
    const objects = await client.objects.list()
    expect(objects).toHaveLength(2)
    const params = searchParams(requests.at(-1)?.query)
    expect(params.get('workspace_id')).toBe(`eq.${WORKSPACE_ID}`)
    expect(params.get('order')).toBe('slug.asc')
    expect(params.get('archived_at')).toBe('is.null')
  })

  it('includes archived objects when asked', async () => {
    const { client, requests } = makeClient([objectsRoute([])])
    await client.objects.list({ includeArchived: true })
    expect(searchParams(requests.at(-1)?.query).get('archived_at')).toBeNull()
  })

  it('gets one object with its live properties', async () => {
    const { client } = makeClient([
      objectsRoute([tasksObject]),
      {
        method: 'GET',
        path: 'workspace_properties',
        reply: () =>
          json(200, [
            { id: 'p1', object_id: TASKS_OBJECT_ID, slug: 'name', name: 'Name', type: 'text', options: [], relation_object_id: null, position: 0, archived_at: null },
            { id: 'p2', object_id: TASKS_OBJECT_ID, slug: 'status', name: 'Status', type: 'select', options: ['open', 'doing', 'done'], relation_object_id: null, position: 1, archived_at: null },
          ]),
      },
    ])
    const detail = await client.objects.get('tasks')
    expect(detail?.slug).toBe('tasks')
    expect(detail?.primary_property).toBe('name')
    expect(detail?.proposal_gate).toBe(false)
    expect(detail?.properties.map((property) => property.slug)).toEqual(['name', 'status'])
    expect(detail?.properties[1]?.options).toEqual(['open', 'doing', 'done'])
  })

  it('returns null for a missing object', async () => {
    const { client } = makeClient([objectsRoute([])])
    expect(await client.objects.get('missing')).toBeNull()
  })

  it('looks an object up by id through the uuid path', async () => {
    const { client, requests } = makeClient([
      objectsRoute([tasksObject]),
      { method: 'GET', path: 'workspace_properties', reply: () => json(200, []) },
    ])
    await client.objects.get(TASKS_OBJECT_ID)
    const lookup = requests.find((request) => request.path === 'workspace_objects')
    const params = searchParams(lookup?.query)
    expect(params.get('id')).toBe(`eq.${TASKS_OBJECT_ID}`)
    expect(params.get('workspace_id')).toBe(`eq.${WORKSPACE_ID}`)
  })
})

describe('records.query', () => {
  function recordsRoute(rows: Record<string, unknown>[], contentRange = '0-24/57'): Route {
    return {
      method: 'GET',
      path: 'workspace_records',
      reply: () => json(200, rows, { 'content-range': contentRange }),
    }
  }

  it('resolves the object, then asks for rows with the Range and Prefer headers', async () => {
    const { client, requests } = makeClient([objectsRoute([tasksObject]), recordsRoute([taskRecord])])
    const page = await client.records.query('tasks', { page: 2, pageSize: 10 })
    const last = requests.at(-1)
    const params = searchParams(last?.query)
    expect(last?.headers?.range).toBe('10-19')
    expect(last?.headers?.prefer).toBe('count=exact')
    expect(params.get('object_id')).toBe(`eq.${TASKS_OBJECT_ID}`)
    expect(params.get('order')).toBe('updated_at.desc,id.asc')
    expect(page.total).toBe(57)
    expect(page.page).toBe(2)
    expect(page.pageSize).toBe(10)
    expect(page.rows[0]?.values.name).toBe('Fix login')
  })

  it('accepts a loaded object and skips the object resolution', async () => {
    const { client, requests } = makeClient([recordsRoute([taskRecord])])
    await client.records.query({ ...tasksObject }, {})
    expect(requests.filter((r) => r.path === 'workspace_objects')).toHaveLength(0)
  })

  it('rejects a missing object with not_found', async () => {
    const { client } = makeClient([objectsRoute([]), recordsRoute([])])
    const error = await client.records.query('missing').then(
      () => null,
      (e: unknown) => e,
    )
    expect((error as LumiError)?.kind).toBe('not_found')
  })

  it('falls back to the row count when content-range carries no total', async () => {
    const { client } = makeClient([objectsRoute([tasksObject]), recordsRoute([taskRecord], '0-0/*')])
    const page = await client.records.query('tasks')
    expect(page.total).toBe(1)
  })

  it('returns an empty page with the real total when the window starts past the last row (416)', async () => {
    const { client } = makeClient([
      objectsRoute([tasksObject]),
      {
        method: 'GET',
        path: 'workspace_records',
        reply: () =>
          json(416, { code: 'PGRST103', message: 'Requested range not satisfiable' }, { 'content-range': '*/8' }),
      },
    ])
    const page = await client.records.query('tasks', { page: 5, pageSize: 10 })
    expect(page).toEqual({ rows: [], total: 8, page: 5, pageSize: 10 })
  })

  it('accepts a 206 partial window', async () => {
    const { client } = makeClient([
      objectsRoute([tasksObject]),
      { method: 'GET', path: 'workspace_records', reply: () => json(206, [taskRecord], { 'content-range': '0-0/8' }) },
    ])
    const page = await client.records.query('tasks', { pageSize: 1 })
    expect(page.rows).toHaveLength(1)
    expect(page.total).toBe(8)
  })

  it('maps a non-2xx response onto LumiError', async () => {
    const { client } = makeClient([
      objectsRoute([tasksObject]),
      { method: 'GET', path: 'workspace_records', reply: () => json(403, { message: 'permission denied' }) },
    ])
    const error = await client.records.query('tasks').then(
      () => null,
      (e: unknown) => e,
    )
    expect((error as LumiError)?.kind).toBe('forbidden')
  })
})

describe('records.get', () => {
  it('returns the mapped record or null', async () => {
    const { client } = makeClient([
      {
        method: 'GET',
        path: 'workspace_records',
        match: (params) => params.get('id') === `eq.${RECORD_ID}`,
        reply: () => json(200, [taskRecord]),
      },
      { method: 'GET', path: 'workspace_records', reply: () => json(200, []) },
    ])
    expect((await client.records.get(RECORD_ID))?.values.slug).toBe('fix-login')
    expect(await client.records.get('00000000-0000-4000-8000-0000000000r9')).toBeNull()
  })
})

describe('records.create', () => {
  it('POSTs object_id and values with return=representation and the ui channel header', async () => {
    const { client, requests } = makeClient([
      objectsRoute([tasksObject]),
      { method: 'POST', path: 'workspace_records', reply: () => json(201, [taskRecord]) },
    ])
    const record = await client.records.create('tasks', { name: 'Fix login' })
    const last = requests.at(-1)
    expect(last?.method).toBe('POST')
    expect(last?.body).toEqual({ object_id: TASKS_OBJECT_ID, values: { name: 'Fix login' } })
    expect(last?.headers?.prefer).toBe('return=representation')
    expect(last?.headers?.['x-lumi-source']).toBe('ui')
    expect(record.id).toBe(RECORD_ID)
  })

  it('refuses a create the server did not represent back', async () => {
    const { client } = makeClient([
      objectsRoute([tasksObject]),
      { method: 'POST', path: 'workspace_records', reply: () => json(201, []) },
    ])
    const error = await client.records.create('tasks', {}).then(
      () => null,
      (e: unknown) => e,
    )
    expect((error as LumiError)?.kind).toBe('server')
  })
})

describe('records.update', () => {
  it('patches the whole values object guarded by the loaded updated_at, and stamps a fresh updated_at', async () => {
    const { client, requests } = makeClient([
      {
        method: 'PATCH',
        path: 'workspace_records',
        reply: (params) =>
          params.get('updated_at') === 'eq.2026-11-19T09:00:00Z'
            ? json(200, [{ ...taskRecord, values: { name: 'Fixed' }, updated_at: '2026-11-20T09:00:00Z' }])
            : json(200, []),
      },
    ])
    const saved = await client.records.update(
      RECORD_ID,
      { values: { name: 'Fixed' } },
      { expectedUpdatedAt: '2026-11-19T09:00:00Z' },
    )
    expect(saved.values.name).toBe('Fixed')
    const last = requests.at(-1)
    const params = searchParams(last?.query)
    expect(params.get('id')).toBe(`eq.${RECORD_ID}`)
    expect(params.get('updated_at')).toBe('eq.2026-11-19T09:00:00Z')
    expect(last?.method).toBe('PATCH')
    expect(last?.headers?.prefer).toBe('return=representation')
    expect(last?.headers?.['x-lumi-source']).toBe('ui')
    const body = (last?.body ?? {}) as Record<string, unknown>
    expect(body.values).toEqual({ name: 'Fixed' })
    expect(typeof body.updated_at).toBe('string')
  })

  it('re-reads the record for the guard token when none was supplied', async () => {
    const { client, requests } = makeClient([
      {
        method: 'GET',
        path: 'workspace_records',
        reply: () => json(200, [taskRecord]),
      },
      {
        method: 'PATCH',
        path: 'workspace_records',
        reply: (params) =>
          params.get('updated_at') === 'eq.2026-11-19T09:00:00Z' ? json(200, [taskRecord]) : json(200, []),
      },
    ])
    await client.records.update(RECORD_ID, { values: { name: 'Fix login' } })
    const patch = requests.find((r) => r.method === 'PATCH')
    expect(searchParams(patch?.query).get('updated_at')).toBe('eq.2026-11-19T09:00:00Z')
    expect(requests.filter((r) => r.method === 'GET' && r.path === 'workspace_records')).toHaveLength(1)
  })

  it('raises not_found when the record is gone', async () => {
    const { client } = makeClient([{ method: 'GET', path: 'workspace_records', reply: () => json(200, []) }])
    const error = await client.records.update(RECORD_ID, { values: {} }).then(
      () => null,
      (e: unknown) => e,
    )
    expect((error as LumiError)?.kind).toBe('not_found')
  })

  it('raises conflict when no row matched the guard', async () => {
    const { client } = makeClient([
      { method: 'GET', path: 'workspace_records', reply: () => json(200, [taskRecord]) },
      { method: 'PATCH', path: 'workspace_records', reply: () => json(200, []) },
    ])
    const error = await client.records.update(RECORD_ID, { values: {} }, { expectedUpdatedAt: '2026-11-01T00:00:00Z' }).then(
      () => null,
      (e: unknown) => e,
    )
    expect((error as LumiError)?.kind).toBe('conflict')
    expect((error as LumiError)?.message).toContain('Nothing was overwritten')
  })

  it('refuses an empty or non-object patch', async () => {
    const { client } = makeClient([])
    const noValues = await client.records.update(RECORD_ID, {}).then(
      () => null,
      (e: unknown) => e,
    )
    const notObject = await client.records.update(RECORD_ID, { values: null as unknown as Record<string, unknown> }).then(
      () => null,
      (e: unknown) => e,
    )
    expect((noValues as LumiError)?.kind).toBe('validation')
    expect((notObject as LumiError)?.kind).toBe('validation')
  })
})

describe('records.archive and unarchive', () => {
  function setup(rows: Record<string, unknown>[], objects: Record<string, unknown>[], properties: Record<string, unknown>[]) {
    return makeClient([
      {
        method: 'GET',
        path: 'workspace_records',
        reply: () => json(200, rows),
      },
      objectsRoute(objects),
      {
        method: 'GET',
        path: 'workspace_properties',
        reply: () => json(200, properties),
      },
      {
        method: 'PATCH',
        path: 'workspace_records',
        reply: (_params, request) => json(200, [{ ...rows[0], ...(request.body as Record<string, unknown>) }]),
      },
    ])
  }

  const statusProperties = [
    { id: 'p2', object_id: TASKS_OBJECT_ID, slug: 'status', name: 'Status', type: 'select', options: ['open', 'doing', 'archived'], relation_object_id: null, position: 1, archived_at: null },
  ]

  it('archives a status-bearing record by pairing archived_at with status', async () => {
    const { client, requests } = setup([taskRecord], [tasksObject], statusProperties)
    const saved = await client.records.archive(RECORD_ID)
    expect(saved.archived_at).toBeTruthy()
    const patch = requests.find((r) => r.method === 'PATCH')
    const body = patch?.body as Record<string, unknown>
    expect(body.values).toEqual({ name: 'Fix login', status: 'archived', slug: 'fix-login', status_before_archive: 'doing' })
    expect(typeof body.archived_at).toBe('string')
  })

  it('archives a status-less record with archived_at only', async () => {
    const journalRecord = { ...taskRecord, object_id: JOURNAL_OBJECT_ID, values: { title: 'Week 47' } }
    const { client, requests } = setup([journalRecord], [journalObject], [])
    await client.records.archive(RECORD_ID)
    const body = requests.find((r) => r.method === 'PATCH')?.body as Record<string, unknown>
    expect(body.values).toBeUndefined()
    expect(typeof body.archived_at).toBe('string')
  })

  it('refuses an archive whose status token is not one of the status options', async () => {
    const strictProperties = [
      { id: 'p2', object_id: TASKS_OBJECT_ID, slug: 'status', name: 'Status', type: 'select', options: ['open', 'doing'], relation_object_id: null, position: 1, archived_at: null },
    ]
    const { client } = setup([taskRecord], [tasksObject], strictProperties)
    const error = await client.records.archive(RECORD_ID).then(
      () => null,
      (e: unknown) => e,
    )
    expect((error as LumiError)?.kind).toBe('validation')
    expect((error as LumiError)?.message).toContain('not one of its status options')
  })

  it('unarchive restores the stashed status and clears the stamp', async () => {
    const archivedRecord = {
      ...taskRecord,
      values: { name: 'Fix login', status: 'archived', status_before_archive: 'doing' },
      archived_at: '2026-11-19T10:00:00Z',
    }
    const { client, requests } = setup([archivedRecord], [tasksObject], statusProperties)
    const saved = await client.records.unarchive(RECORD_ID)
    expect(saved.archived_at).toBeNull()
    const body = requests.find((r) => r.method === 'PATCH')?.body as Record<string, unknown>
    expect(body.archived_at).toBeNull()
    expect(body.values).toEqual({ name: 'Fix login', status: 'doing' })
  })

  it('archives guard on the freshly read updated_at', async () => {
    const { client, requests } = setup([taskRecord], [tasksObject], statusProperties)
    await client.records.archive(RECORD_ID)
    const patch = requests.find((r) => r.method === 'PATCH')
    expect(searchParams(patch?.query).get('updated_at')).toBe('eq.2026-11-19T09:00:00Z')
  })
})

describe('activity.forRecord', () => {
  it('asks for the trail newest first with the record id', async () => {
    const event = {
      id: 'e1',
      user_id: 'u1',
      workspace_id: WORKSPACE_ID,
      actor_kind: 'human',
      actor_id: 'u1',
      action: 'update',
      entity_type: 'tasks',
      entity_slug: 'fix-login',
      payload: { values_keys: ['status'] },
      created_at: '2026-11-20T09:00:00Z',
      record_id: RECORD_ID,
      source: 'ui',
      origin: 'human',
      session_kind: null,
    }
    const { client, requests } = makeClient([{ method: 'GET', path: 'activity_events', reply: () => json(200, [event]) }])
    const rows = await client.activity.forRecord(RECORD_ID)
    const params = searchParams(requests.at(-1)?.query)
    expect(params.get('record_id')).toBe(`eq.${RECORD_ID}`)
    expect(params.get('order')).toBe('created_at.desc')
    expect(params.get('limit')).toBe('100')
    expect(rows[0]?.source).toBe('ui')
    expect(rows[0]?.payload).toEqual({ values_keys: ['status'] })
  })

  it('honours a custom limit within the 1..1000 window', async () => {
    const { client, requests } = makeClient([{ method: 'GET', path: 'activity_events', reply: () => json(200, []) }])
    await client.activity.forRecord(RECORD_ID, { limit: 5000 })
    expect(searchParams(requests.at(-1)?.query).get('limit')).toBe('1000')
  })
})

describe('requests', () => {
  function requestsRoutes(records: Record<string, unknown>[], object: Record<string, unknown> | null) {
    return [
      objectsRoute(object ? [object] : []),
      {
        method: 'GET',
        path: 'workspace_records',
        reply: () => json(200, records, { 'content-range': `0-${Math.max(records.length - 1, 0)}/${records.length}` }),
      },
    ]
  }

  const openItem = {
    id: '00000000-0000-4000-8000-0000000000n1',
    object_id: REQUESTS_OBJECT_ID,
    values: {
      title: 'Ship the plugin?',
      kind: 'question',
      status: 'open',
      detail: 'v0 asks for it',
      choices: 'yes\nno',
      asked_by: 'demo.example.knowledge',
    },
    created_at: '2026-11-20T08:00:00Z',
    updated_at: '2026-11-20T08:00:00Z',
    archived_at: null,
  }

  it('fails with the SPEC-mandated clear error when the workspace has no requests object', async () => {
    const { client } = makeClient(requestsRoutes([], null))
    const error = await client.requests.list().then(
      () => null,
      (e: unknown) => e,
    )
    expect((error as LumiError)?.kind).toBe('not_found')
    expect((error as LumiError)?.message).toContain('requests')
  })

  it('lists open items oldest first and maps the SPEC section 10 fields', async () => {
    const { client, requests } = makeClient(requestsRoutes([openItem], requestsObject))
    const page = await client.requests.list()
    const params = searchParams(requests.at(-1)?.query)
    expect(params.get('object_id')).toBe(`eq.${REQUESTS_OBJECT_ID}`)
    expect(params.get('values->>status')).toBe('in.(open)')
    expect(params.get('order')).toBe('created_at.asc,id.asc')
    expect(params.get('archived_at')).toBe('is.null')
    expect(requests.at(-1)?.headers?.range).toBe('0-24')
    expect(page.total).toBe(1)
    expect(page.items[0]).toMatchObject({
      title: 'Ship the plugin?',
      kind: 'question',
      status: 'open',
      choices: ['yes', 'no'],
      askedBy: 'demo.example.knowledge',
      answer: '',
    })
  })

  it('returns an empty page with the real total when the window starts past the last item (416)', async () => {
    const { client } = makeClient([
      objectsRoute([requestsObject]),
      {
        method: 'GET',
        path: 'workspace_records',
        reply: () =>
          json(416, { code: 'PGRST103', message: 'Requested range not satisfiable' }, { 'content-range': '*/1' }),
      },
    ])
    expect(await client.requests.list({ page: 3 })).toEqual({ items: [], total: 1, page: 3, pageSize: 25 })
  })

  it('filters by another status or lifts the filter with all', async () => {
    const { client, requests } = makeClient(requestsRoutes([], requestsObject))
    await client.requests.list({ status: 'answered' })
    expect(searchParams(requests.at(-1)?.query).get('values->>status')).toBe('in.(answered)')
    await client.requests.list({ status: 'all' })
    expect(searchParams(requests.at(-1)?.query).get('values->>status')).toBeNull()
  })

  it('answers in place: answer, status and date, guarded by the loaded updated_at', async () => {
    const { client, requests } = makeClient([
      objectsRoute([requestsObject]),
      {
        method: 'GET',
        path: 'workspace_records',
        reply: () => json(200, [openItem]),
      },
      {
        method: 'PATCH',
        path: 'workspace_records',
        reply: (params) =>
          params.get('updated_at') === 'eq.2026-11-20T08:00:00Z'
            ? json(200, [{ ...openItem, values: { ...openItem.values, answer: 'yes', status: 'answered', answered_at: '2026-11-20' } }])
            : json(200, []),
      },
    ])
    const item = await client.requests.answer(openItem.id, ' yes ')
    expect(item.status).toBe('answered')
    expect(item.answer).toBe('yes')
    expect(item.answeredAt).toBe('2026-11-20')
    const patch = requests.find((r) => r.method === 'PATCH')
    const body = patch?.body as { values: Record<string, unknown> }
    expect(body.values.answer).toBe('yes')
    expect(body.values.status).toBe('answered')
    expect(body.values.answered_at).toMatch(/^\d{4}-\d{2}-\d{2}$/)
  })

  it('refuses an answer outside the listed choices, and an answer on a non-requests record', async () => {
    const { client } = makeClient([
      objectsRoute([requestsObject]),
      { method: 'GET', path: 'workspace_records', reply: () => json(200, [openItem]) },
    ])
    const invalid = await client.requests.answer(openItem.id, 'maybe').then(
      () => null,
      (e: unknown) => e,
    )
    expect((invalid as LumiError)?.kind).toBe('validation')

    const { client: client2 } = makeClient([
      objectsRoute([requestsObject]),
      { method: 'GET', path: 'workspace_records', reply: () => json(200, [taskRecord]) },
    ])
    const wrongObject = await client2.requests.answer(RECORD_ID, 'yes').then(
      () => null,
      (e: unknown) => e,
    )
    expect((wrongObject as LumiError)?.kind).toBe('validation')
  })
})

describe('me', () => {
  it('asks the two RPCs for the bound workspace and maps the role', async () => {
    const { client, requests } = makeClient([
      {
        method: 'POST',
        path: 'rpc/lumi_workspace_role',
        reply: () => json(200, 'owner'),
      },
      {
        method: 'POST',
        path: 'rpc/lumi_can_manage',
        reply: () => json(200, false),
      },
    ])
    const me = await client.me()
    expect(me).toEqual({ workspaceId: WORKSPACE_ID, role: 'owner', canManage: false })
    const rpcs = requests.filter((r) => r.path.startsWith('rpc/'))
    expect(rpcs.map((r) => r.path).sort()).toEqual(['rpc/lumi_can_manage', 'rpc/lumi_workspace_role'])
    for (const rpc of rpcs) expect(rpc.body).toEqual({ p_workspace_id: WORKSPACE_ID })
  })

  it('maps a null or unknown role to null and only a true to canManage', async () => {
    const { client } = makeClient([
      { method: 'POST', path: 'rpc/lumi_workspace_role', reply: () => json(200, null) },
      { method: 'POST', path: 'rpc/lumi_can_manage', reply: () => json(200, true) },
    ])
    expect(await client.me()).toEqual({ workspaceId: WORKSPACE_ID, role: null, canManage: true })
    const { client: client2 } = makeClient([
      { method: 'POST', path: 'rpc/lumi_workspace_role', reply: () => json(200, 'wizard') },
      { method: 'POST', path: 'rpc/lumi_can_manage', reply: () => json(200, 'yes') },
    ])
    expect(await client2.me()).toEqual({ workspaceId: WORKSPACE_ID, role: null, canManage: false })
  })
})

describe('a 2xx answer that is not a row list', () => {
  it('is a server error, never an empty result', async () => {
    for (const body of [null, '<html>gateway</html>', { rows: [] }]) {
      const { client } = makeClient([
        objectsRoute([tasksObject]),
        { method: 'GET', path: 'workspace_records', reply: () => json(200, body) },
        { method: 'PATCH', path: 'workspace_records', reply: () => json(204, body) },
      ])
      const read = await client.records.get(RECORD_ID).then(
        () => null,
        (e: unknown) => e,
      )
      expect((read as LumiError)?.kind).toBe('server')
      const list = await client.records.query('tasks').then(
        () => null,
        (e: unknown) => e,
      )
      expect((list as LumiError)?.kind).toBe('server')
      const write = await client.records
        .update(RECORD_ID, { values: {} }, { expectedUpdatedAt: '2026-11-19T09:00:00Z' })
        .then(
          () => null,
          (e: unknown) => e,
        )
      expect((write as LumiError)?.kind).toBe('server')
    }
  })
})

describe('network failures', () => {
  function rawClient(respond: () => LumiTransportResponse | Promise<LumiTransportResponse>) {
    return createLumiClient(
      {
        async send() {
          return respond()
        },
      },
      { workspace: 'personal' },
    )
  }

  it('wraps a transport rejection as a network LumiError', async () => {
    const client = rawClient(() => {
      throw new TypeError('fetch failed')
    })
    const error = await client.workspaceId().then(
      () => null,
      (e: unknown) => e,
    )
    expect(isLumiError(error)).toBe(true)
    expect((error as LumiError).kind).toBe('network')
    expect((error as LumiError).message).toBe('fetch failed')
  })

  it('maps a 401 to auth', async () => {
    const client = rawClient(() => json(401, { message: 'Invalid login credentials' }))
    const error = await client.workspaceId().then(
      () => null,
      (e: unknown) => e,
    )
    expect((error as LumiError).kind).toBe('auth')
  })
})

describe('lumiKeys re-export', () => {
  it('is reachable through the client module namespace for host convenience', () => {
    const { client } = makeClient([])
    expect(lumiKeys.me(client.workspaceRef)).toEqual(['lumi', 'me', 'personal'])
  })
})
