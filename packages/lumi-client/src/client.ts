// Modified for the standalone source preview; see CHANGES.md.
/**
 * `createLumiClient`: the typed data client every Lumi UI host reads and writes the workspace
 * through. Extracted from how the admin app talks to PostgREST today (`src/lib/eav.ts`,
 * `src/lib/record-save.ts`, `src/lib/activity.ts`), with the transport injected so the same
 * client runs in a web page (`fetchTransport`) and inside the Hermes desktop plugin
 * (`forwardTransport` over `ctx.rest`).
 */

import {
  archivePatch,
  assertArchiveStatusAllowed,
  objectHasStatusProperty,
  unarchivePatch,
} from './archive.js'
import { LumiError, lumiErrorFromResponse } from './errors.js'
import {
  buildRecordsQuery,
  RECORD_COLUMNS,
  type RecordsPage,
  type RecordsQuery,
} from './query.js'
import {
  clampPage,
  clampPageSize,
  eqParam,
  inListParam,
  isNullParam,
  parseContentRange,
  rangeHeader,
} from './postgrest.js'
import {
  normalizeRequestAnswer,
  REQUESTS_OBJECT_SLUG,
  requestAnsweredAt,
  toRequestItem,
} from './request-item.js'
import {
  asString,
  asTimestamp,
  isJsonObject,
  isUuidText,
  type BrainRecord,
  type JsonObject,
} from './util.js'
import type {
  LumiActivityEvent,
  LumiMe,
  LumiMemberRole,
  LumiObject,
  LumiObjectDetail,
  LumiProperty,
  LumiRecord,
  LumiRequestStatusFilter,
  LumiWorkspace,
  RequestItem,
} from './types.js'
import type { LumiTransport, LumiTransportRequest, LumiTransportResponse } from './transport.js'
import { propertyOptions } from './values.js'

const WORKSPACE_COLUMNS = ['id', 'owner_id', 'name', 'slug', 'created_at'] as const
const OBJECT_COLUMNS = ['id', 'workspace_id', 'slug', 'name', 'primary_property', 'created_at', 'proposal_gate', 'archived_at'] as const
const PROPERTY_COLUMNS = ['id', 'object_id', 'slug', 'name', 'type', 'options', 'relation_object_id', 'position', 'archived_at'] as const
const ACTIVITY_COLUMNS = ['id', 'user_id', 'workspace_id', 'actor_kind', 'actor_id', 'action', 'entity_type', 'entity_slug', 'payload', 'created_at', 'record_id', 'source', 'origin', 'session_kind'] as const

/** The channel header `public.lumi_stamp_activity_source` reads (SPEC section 10). */
const UI_ACTIVITY_SOURCE_HEADER = 'x-lumi-source'
const UI_WRITE_HEADERS: Record<string, string> = { [UI_ACTIVITY_SOURCE_HEADER]: 'ui' }
const WRITE_HEADERS: Record<string, string> = { prefer: 'return=representation', ...UI_WRITE_HEADERS }

const REQUESTS_MISSING_MESSAGE =
  'This workspace has no `requests` object, so "Needs you" has nothing to read. Adding the object is a workspace task; clients never create it.'

/** HTTP 416: the requested window starts past the last row. */
const RANGE_NOT_SATISFIABLE = 416

export const DEFAULT_PAGE_SIZE = 25
export const DEFAULT_ACTIVITY_LIMIT = 100

export type LumiClientOptions = {
  /** Workspace slug (`personal`, `example`) or workspace id. Resolved once, lazily. */
  workspace: string
}

/** A record update: `values` replaces the stored `values` object, guarded by `updated_at`. */
export type RecordUpdatePatch = {
  values?: JsonObject
}

export type RecordWriteOptions = {
  /** `updated_at` the editor loaded. Omitted: the client re-reads the record and guards on that. */
  expectedUpdatedAt?: string
}

export type ActivityForRecordOptions = {
  limit?: number
}

export type RequestsListOptions = {
  status?: LumiRequestStatusFilter
  page?: number
  pageSize?: number
}

export type RequestsPage = {
  items: RequestItem[]
  total: number
  page: number
  pageSize: number
}

export type LumiClient = {
  /** The workspace slug or id the client was created with. */
  readonly workspaceRef: string
  /** The bound workspace row. */
  workspace(): Promise<LumiWorkspace>
  /** The bound workspace id. */
  workspaceId(): Promise<string>
  objects: {
    list(options?: { includeArchived?: boolean }): Promise<LumiObject[]>
    /** One object plus its live property definitions, or null. */
    get(slugOrId: string): Promise<LumiObjectDetail | null>
  }
  records: {
    /** Rows and total for one object. */
    query(object: string | LumiObject, query?: RecordsQuery): Promise<RecordsPage>
    get(id: string): Promise<LumiRecord | null>
    create(object: string | LumiObject, values?: JsonObject): Promise<LumiRecord>
    /** Replace `values`, guarded by `updated_at`. */
    update(id: string, patch: RecordUpdatePatch, options?: RecordWriteOptions): Promise<LumiRecord>
    archive(id: string, options?: RecordWriteOptions): Promise<LumiRecord>
    unarchive(id: string, options?: RecordWriteOptions): Promise<LumiRecord>
  }
  activity: {
    /** The trail for one record, newest first. */
    forRecord(id: string, options?: ActivityForRecordOptions): Promise<LumiActivityEvent[]>
  }
  requests: {
    list(options?: RequestsListOptions): Promise<RequestsPage>
    /** Answer in place: sets `answer`, `status=answered`, `answered_at`. */
    answer(id: string, answer: string, options?: RecordWriteOptions): Promise<RequestItem>
  }
  /** The caller's standing in the bound workspace. PostgREST cannot reveal `auth.uid()`; the user id stays a host concern. */
  me(): Promise<LumiMe>
}

function asLumiWorkspace(row: BrainRecord): LumiWorkspace {
  return {
    id: asString(row.id),
    owner_id: row.owner_id == null ? null : asString(row.owner_id),
    name: asString(row.name),
    slug: asString(row.slug),
    created_at: asTimestamp(row.created_at),
  }
}

function asLumiObject(row: BrainRecord): LumiObject {
  return {
    id: asString(row.id),
    workspace_id: asString(row.workspace_id),
    slug: asString(row.slug),
    name: asString(row.name),
    primary_property: row.primary_property == null ? null : asString(row.primary_property),
    created_at: asTimestamp(row.created_at),
    proposal_gate: row.proposal_gate === true,
    archived_at: row.archived_at == null ? null : asTimestamp(row.archived_at),
  }
}

function asLumiProperty(row: BrainRecord): LumiProperty {
  return {
    id: asString(row.id),
    object_id: asString(row.object_id),
    slug: asString(row.slug),
    name: asString(row.name),
    type: asString(row.type || 'text'),
    options: row.options ?? [],
    relation_object_id: row.relation_object_id == null ? null : asString(row.relation_object_id),
    position: typeof row.position === 'number' ? row.position : Number(row.position ?? 0),
    archived_at: row.archived_at == null ? null : asTimestamp(row.archived_at),
  }
}

function asLumiRecord(row: BrainRecord): LumiRecord {
  return {
    id: asString(row.id),
    object_id: asString(row.object_id),
    values: isJsonObject(row.values) ? row.values : {},
    created_at: asTimestamp(row.created_at),
    updated_at: asTimestamp(row.updated_at),
    archived_at: row.archived_at == null ? null : asTimestamp(row.archived_at),
  }
}

function asLumiActivityEvent(row: BrainRecord): LumiActivityEvent {
  return {
    id: asString(row.id),
    user_id: row.user_id == null ? null : asString(row.user_id),
    workspace_id: row.workspace_id == null ? null : asString(row.workspace_id),
    actor_kind: row.actor_kind == null ? null : asString(row.actor_kind),
    actor_id: row.actor_id == null ? null : asString(row.actor_id),
    action: row.action == null ? null : asString(row.action),
    entity_type: row.entity_type == null ? null : asString(row.entity_type),
    entity_slug: row.entity_slug == null ? null : asString(row.entity_slug),
    payload: isJsonObject(row.payload) ? row.payload : null,
    created_at: asTimestamp(row.created_at),
    record_id: row.record_id == null ? null : asString(row.record_id),
    source: row.source == null ? null : asString(row.source),
    origin: row.origin == null ? null : asString(row.origin),
    session_kind: row.session_kind == null ? null : asString(row.session_kind),
  }
}

/**
 * A table read or a `return=representation` write answers with a JSON array. Anything else on
 * a 2xx (an empty body, an HTML page from a proxy, a host that dropped the payload) is a broken
 * channel, and reading it as "no rows" would turn it into a silent not-found.
 */
function rowsOf(response: LumiTransportResponse): BrainRecord[] {
  if (Array.isArray(response.data)) return response.data as BrainRecord[]
  const got = response.data === null || response.data === undefined ? 'an empty body' : `a ${typeof response.data}`
  throw new LumiError('server', `Expected a list of rows from the server, got ${got} (status ${response.status}).`, {
    status: response.status,
    body: response.data,
  })
}

function asMemberRole(value: unknown): LumiMemberRole | null {
  const raw = asString(value).trim()
  return raw === 'owner' || raw === 'admin' || raw === 'member' || raw === 'guest' ? raw : null
}

export function createLumiClient(transport: LumiTransport, options: LumiClientOptions): LumiClient {
  const workspaceRef = options.workspace.trim()
  if (!workspaceRef) {
    throw new LumiError('validation', 'createLumiClient needs a workspace slug or id.')
  }

  async function send(request: LumiTransportRequest): Promise<LumiTransportResponse> {
    try {
      return await transport.send(request)
    } catch (error) {
      throw new LumiError('network', error instanceof Error ? error.message : 'The request did not reach the server.', {
        cause: error,
      })
    }
  }

  async function sendJson(request: LumiTransportRequest): Promise<unknown> {
    const response = await send(request)
    if (response.status >= 200 && response.status < 300) return response.data
    throw lumiErrorFromResponse(response)
  }

  async function sendRows(request: LumiTransportRequest): Promise<BrainRecord[]> {
    const response = await send(request)
    if (response.status < 200 || response.status >= 300) throw lumiErrorFromResponse(response)
    return rowsOf(response)
  }

  /**
   * One `Range` + `count=exact` window. PostgREST answers 416 (`PGRST103`) when the window
   * starts past the last row, with a `content-range` that still carries the total. That happens
   * when rows left the list after the pager was drawn: it is an empty page with the real total,
   * not a failure. A response without a total falls back to the number of rows on the page.
   */
  async function sendPage(request: LumiTransportRequest): Promise<{ rows: BrainRecord[]; total: number }> {
    const response = await send(request)
    const total = parseContentRange(response.headers.get('content-range'))
    if (response.status === RANGE_NOT_SATISFIABLE) return { rows: [], total: total ?? 0 }
    if (response.status < 200 || response.status >= 300) throw lumiErrorFromResponse(response)
    const rows = rowsOf(response)
    return { rows, total: total ?? rows.length }
  }

  let workspacePromise: Promise<LumiWorkspace> | null = null

  async function resolveWorkspace(): Promise<LumiWorkspace> {
    if (!workspacePromise) {
      const run = async (): Promise<LumiWorkspace> => {
        const query: (readonly [string, string])[] = [['select', WORKSPACE_COLUMNS.join(',')]]
        if (isUuidText(workspaceRef)) query.push(eqParam('id', workspaceRef))
        else query.push(eqParam('slug', workspaceRef))
        const rows = await sendRows({ method: 'GET', path: 'workspaces', query })
        const row = rows[0]
        if (!row) {
          throw new LumiError(
            'not_found',
            `Workspace "${workspaceRef}" was not found, or is not visible to the signed-in member.`,
          )
        }
        return asLumiWorkspace(row)
      }
      workspacePromise = run().catch((error: unknown) => {
        workspacePromise = null
        throw error
      })
    }
    return workspacePromise
  }

  async function objectRow(slugOrId: string): Promise<LumiObject | null> {
    const workspace = await resolveWorkspace()
    const query: (readonly [string, string])[] = [
      ['select', OBJECT_COLUMNS.join(',')],
      eqParam('workspace_id', workspace.id),
    ]
    if (isUuidText(slugOrId)) query.push(eqParam('id', slugOrId))
    else query.push(eqParam('slug', slugOrId))
    const row = (await sendRows({ method: 'GET', path: 'workspace_objects', query }))[0]
    return row ? asLumiObject(row) : null
  }

  async function propertyRows(objectId: string, includeArchived: boolean): Promise<LumiProperty[]> {
    const query: (readonly [string, string])[] = [
      ['select', PROPERTY_COLUMNS.join(',')],
      eqParam('object_id', objectId),
      ['order', 'position.asc,id.asc'],
    ]
    if (!includeArchived) query.push(isNullParam('archived_at'))
    const rows = await sendRows({ method: 'GET', path: 'workspace_properties', query })
    return rows.map(asLumiProperty)
  }

  async function resolveObject(object: string | LumiObject): Promise<LumiObject> {
    if (typeof object !== 'string') return object
    const row = await objectRow(object)
    if (!row) {
      throw new LumiError('not_found', `Object "${object}" was not found in workspace "${workspaceRef}".`)
    }
    return row
  }

  async function getRecordRow(id: string): Promise<LumiRecord> {
    const row = (
      await sendRows({
        method: 'GET',
        path: 'workspace_records',
        query: [
          ['select', RECORD_COLUMNS.join(',')],
          eqParam('id', id),
        ],
      })
    )[0]
    if (!row) throw new LumiError('not_found', `Record ${id} was not found.`)
    return asLumiRecord(row)
  }

  /**
   * Every record write after create: PATCH guarded by the `updated_at` the editor loaded. Zero
   * matching rows means someone else saved first (or the record is gone) and nothing was
   * overwritten. The client also stamps `updated_at` itself because the v0 schema has no
   * BEFORE UPDATE trigger maintaining it (the admin app relies on one on Supabase).
   */
  async function patchGuarded(
    id: string,
    patch: Record<string, unknown>,
    expectedUpdatedAt: string | undefined,
  ): Promise<LumiRecord> {
    let token = expectedUpdatedAt?.trim() ?? ''
    if (!token) {
      const current = await getRecordRow(id)
      token = current.updated_at
    }
    const rows = await sendRows({
      method: 'PATCH',
      path: 'workspace_records',
      query: [
        eqParam('id', id),
        eqParam('updated_at', token),
        ['select', RECORD_COLUMNS.join(',')],
      ],
      body: { ...patch, updated_at: new Date().toISOString() },
      headers: WRITE_HEADERS,
    })
    const saved = rows[0]
    if (!saved) {
      throw new LumiError(
        'conflict',
        'Someone else edited this record while you had it open. Nothing was overwritten.',
      )
    }
    return asLumiRecord(saved)
  }

  async function archiveContext(id: string) {
    const current = await getRecordRow(id)
    const object = await objectRow(current.object_id)
    if (!object) {
      throw new LumiError('not_found', `The object of record ${id} was not found.`)
    }
    const properties = await propertyRows(object.id, true)
    return { current, object, properties, hasStatusProperty: objectHasStatusProperty(properties) }
  }

  const records = {
    async query(object: string | LumiObject, query: RecordsQuery = {}): Promise<RecordsPage> {
      const resolved = await resolveObject(object)
      const page = clampPage(query.page ?? 1)
      const pageSize = clampPageSize(query.pageSize ?? DEFAULT_PAGE_SIZE)
      const plan = buildRecordsQuery(resolved.id, resolved.primary_property, query)
      const window = await sendPage({ method: 'GET', path: 'workspace_records', ...plan })
      return { rows: window.rows.map(asLumiRecord), total: window.total, page, pageSize }
    },

    async get(id: string): Promise<LumiRecord | null> {
      const row = (
        await sendRows({
          method: 'GET',
          path: 'workspace_records',
          query: [
            ['select', RECORD_COLUMNS.join(',')],
            eqParam('id', id),
          ],
        })
      )[0]
      return row ? asLumiRecord(row) : null
    },

    async create(object: string | LumiObject, values: JsonObject = {}): Promise<LumiRecord> {
      const resolved = await resolveObject(object)
      const row = (
        await sendRows({
          method: 'POST',
          path: 'workspace_records',
          body: { object_id: resolved.id, values },
          headers: WRITE_HEADERS,
        })
      )[0]
      if (!row) {
        throw new LumiError('server', 'The record was not created; PostgREST returned no row.')
      }
      return asLumiRecord(row)
    },

    async update(id: string, patch: RecordUpdatePatch, options?: RecordWriteOptions): Promise<LumiRecord> {
      if (patch.values === undefined) {
        throw new LumiError('validation', 'The update patch needs `values`.')
      }
      if (!isJsonObject(patch.values)) {
        throw new LumiError('validation', 'The update patch `values` must be an object.')
      }
      return patchGuarded(id, { values: patch.values }, options?.expectedUpdatedAt)
    },

    async archive(id: string, options?: RecordWriteOptions): Promise<LumiRecord> {
      const context = await archiveContext(id)
      const now = new Date().toISOString()
      const patch = archivePatch(context.current.values, now, context.hasStatusProperty)
      if ('values' in patch) {
        const statusProperty = context.properties.find((property) => property.slug === 'status')
        assertArchiveStatusAllowed(
          asString(patch.values.status).trim(),
          statusProperty ? propertyOptions(statusProperty) : [],
          context.object.slug,
        )
      }
      return patchGuarded(id, patch, options?.expectedUpdatedAt ?? context.current.updated_at)
    },

    async unarchive(id: string, options?: RecordWriteOptions): Promise<LumiRecord> {
      const context = await archiveContext(id)
      const patch = unarchivePatch(context.current.values, undefined, context.hasStatusProperty)
      return patchGuarded(id, patch, options?.expectedUpdatedAt ?? context.current.updated_at)
    },
  }

  const requests = {
    async list(options: RequestsListOptions = {}): Promise<RequestsPage> {
      const object = await objectRow(REQUESTS_OBJECT_SLUG)
      if (!object) throw new LumiError('not_found', REQUESTS_MISSING_MESSAGE)
      const status = options.status ?? 'open'
      const page = clampPage(options.page ?? 1)
      const pageSize = clampPageSize(options.pageSize ?? DEFAULT_PAGE_SIZE)
      const query: (readonly [string, string])[] = [
        ['select', RECORD_COLUMNS.join(',')],
        eqParam('object_id', object.id),
        isNullParam('archived_at'),
        ['order', 'created_at.asc,id.asc'],
      ]
      if (status !== 'all') {
        query.push(inListParam('values->>status', [status]))
      }
      const window = await sendPage({
        method: 'GET',
        path: 'workspace_records',
        query,
        headers: { range: rangeHeader(page, pageSize), prefer: 'count=exact' },
      })
      const items = window.rows.map((row) => toRequestItem(asLumiRecord(row)))
      return { items, total: window.total, page, pageSize }
    },

    async answer(id: string, answer: string, options?: RecordWriteOptions): Promise<RequestItem> {
      const record = await getRecordRow(id)
      const object = await objectRow(REQUESTS_OBJECT_SLUG)
      if (!object) throw new LumiError('not_found', REQUESTS_MISSING_MESSAGE)
      if (record.object_id !== object.id) {
        throw new LumiError('validation', `Record ${id} is not a "requests" item.`)
      }
      const item = toRequestItem(record)
      const normalized = normalizeRequestAnswer(item, answer)
      const values: JsonObject = {
        ...record.values,
        answer: normalized,
        status: 'answered',
        answered_at: requestAnsweredAt(),
      }
      const saved = await patchGuarded(id, { values }, options?.expectedUpdatedAt ?? record.updated_at)
      return toRequestItem(saved)
    },
  }

  return {
    workspaceRef,
    workspace: resolveWorkspace,
    workspaceId: async () => (await resolveWorkspace()).id,
    objects: {
      async list(options: { includeArchived?: boolean } = {}): Promise<LumiObject[]> {
        const workspace = await resolveWorkspace()
        const query: (readonly [string, string])[] = [
          ['select', OBJECT_COLUMNS.join(',')],
          eqParam('workspace_id', workspace.id),
          ['order', 'slug.asc'],
        ]
        if (!options.includeArchived) query.push(isNullParam('archived_at'))
        const rows = await sendRows({ method: 'GET', path: 'workspace_objects', query })
        return rows.map(asLumiObject)
      },
      async get(slugOrId: string): Promise<LumiObjectDetail | null> {
        const object = await objectRow(slugOrId)
        if (!object) return null
        return { ...object, properties: await propertyRows(object.id, false) }
      },
    },
    records,
    activity: {
      async forRecord(id: string, options: ActivityForRecordOptions = {}): Promise<LumiActivityEvent[]> {
        const limit = Math.min(Math.max(1, Math.trunc(options.limit ?? DEFAULT_ACTIVITY_LIMIT)), 1000)
        const rows = await sendRows({
          method: 'GET',
          path: 'activity_events',
          query: [
            ['select', ACTIVITY_COLUMNS.join(',')],
            eqParam('record_id', id),
            ['order', 'created_at.desc'],
            ['limit', String(limit)],
          ],
        })
        return rows.map(asLumiActivityEvent)
      },
    },
    requests,
    async me(): Promise<LumiMe> {
      const workspace = await resolveWorkspace()
      const body = { p_workspace_id: workspace.id }
      const [roleData, canManageData] = await Promise.all([
        sendJson({ method: 'POST', path: 'rpc/lumi_workspace_role', body }),
        sendJson({ method: 'POST', path: 'rpc/lumi_can_manage', body }),
      ])
      return {
        workspaceId: workspace.id,
        role: asMemberRole(roleData),
        canManage: canManageData === true,
      }
    },
  }
}

