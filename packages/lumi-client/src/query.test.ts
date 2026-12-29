// Modified for the standalone source preview; see CHANGES.md.
import { describe, expect, it } from 'vitest'
import { buildRecordsQuery, recordsQueryKey, type RecordsQuery } from './query.js'
import { LumiError } from './errors.js'

function params(query: ReturnType<typeof buildRecordsQuery>): URLSearchParams {
  return new URLSearchParams(query.query.map(([name, value]) => [name, value]))
}

describe('buildRecordsQuery', () => {
  it('scopes to the object, hides archived rows, and orders by updated_at desc with an id tiebreak', () => {
    const plan = buildRecordsQuery('obj-1', 'name', {})
    const search = params(plan)
    expect(search.get('select')).toBe('id,object_id,values,created_at,updated_at,archived_at')
    expect(search.get('object_id')).toBe('eq.obj-1')
    expect(search.get('archived_at')).toBe('is.null')
    expect(search.get('order')).toBe('updated_at.desc,id.asc')
    expect(plan.headers).toEqual({ range: '0-24', prefer: 'count=exact' })
  })

  it('keeps archived rows when asked and pages with the Range header', () => {
    const plan = buildRecordsQuery('obj-1', null, { includeArchived: true, page: 3, pageSize: 10 })
    expect(params(plan).get('archived_at')).toBeNull()
    expect(plan.headers.range).toBe('20-29')
  })

  it('builds an equality filter on values fields', () => {
    const plan = buildRecordsQuery('obj-1', null, { filter: [{ field: 'status', op: 'eq', value: 'done' }] })
    expect(params(plan).get('values->>status')).toBe('eq.done')
  })

  it('skips an empty-string equality filter (admin parity) but keeps false and 0', () => {
    const plan = buildRecordsQuery('obj-1', null, {
      filter: [
        { field: 'status', op: 'eq', value: '' },
        { field: 'flag', op: 'eq', value: false },
        { field: 'points', op: 'eq', value: 0 },
      ],
    })
    const search = params(plan)
    expect(search.get('values->>status')).toBeNull()
    expect(search.get('values->>flag')).toBe('eq.false')
    expect(search.get('values->>points')).toBe('eq.0')
  })

  it('builds contains and set-membership filters', () => {
    const plan = buildRecordsQuery('obj-1', null, {
      filter: [
        { field: 'name', op: 'contains', value: 'Ann%' },
        { field: 'status', op: 'in', values: ['open', 'a,b'] },
      ],
    })
    const search = params(plan)
    expect(search.get('values->>name')).toBe('ilike.*Ann*')
    expect(search.get('values->>status')).toBe('in.(open,"a,b")')
  })

  it('sends an equality value with reserved characters verbatim', () => {
    const plan = buildRecordsQuery('obj-1', null, {
      filter: [
        { field: 'status', op: 'eq', value: 'in progress' },
        { field: 'owner', op: 'eq', value: 'Quinn, Alex' },
      ],
    })
    const search = params(plan)
    expect(search.get('values->>status')).toBe('eq.in progress')
    expect(search.get('values->>owner')).toBe('eq.Quinn, Alex')
  })

  it('builds a date range as two bounds on one values field', () => {
    const plan = buildRecordsQuery('obj-1', null, {
      filter: [{ field: 'due_at', op: 'dateRange', from: '2026-11-01', to: '2026-12-01' }],
    })
    const bounds = params(plan).getAll('values->>due_at')
    expect(bounds).toEqual(['gte.2026-11-01', 'lt.2026-12-01'])
  })

  it('accepts a half-open date range and refuses a fully open one', () => {
    expect(params(buildRecordsQuery('o', null, { filter: [{ field: 'due_at', op: 'dateRange', to: '2026-12-01' }] })).get('values->>due_at')).toBe('lt.2026-12-01')
    expect(() => buildRecordsQuery('o', null, { filter: [{ field: 'due_at', op: 'dateRange' }] })).toThrow(LumiError)
  })

  it('refuses an unsafe filter field', () => {
    expect(() => buildRecordsQuery('o', null, { filter: [{ field: 'a;b', op: 'eq', value: 'x' }] })).toThrow(LumiError)
  })

  it('searches title, name, slug, the primary property and extra keys through one or expression', () => {
    const plan = buildRecordsQuery('obj-1', 'title', { search: 'fix it', searchKeys: ['body'] })
    expect(params(plan).get('or')).toBe(
      '(values->>title.ilike."*fix it*",values->>name.ilike."*fix it*",values->>slug.ilike."*fix it*",values->>body.ilike."*fix it*")',
    )
  })

  it('orders by a values field when the sort names one', () => {
    const plan = buildRecordsQuery('obj-1', null, { sort: { field: 'name', dir: 'asc' } })
    expect(params(plan).get('order')).toBe('values->>name.asc,id.asc')
    expect(params(buildRecordsQuery('o', null, { sort: { field: 'archived_at', dir: 'desc' } })).get('order')).toBe('archived_at.desc,id.asc')
  })
})

describe('recordsQueryKey', () => {
  it('is order-independent for filters and search keys', () => {
    const a: RecordsQuery = {
      filter: [
        { field: 'status', op: 'eq', value: 'open' },
        { field: 'name', op: 'contains', value: 'ann' },
      ],
      searchKeys: ['body', 'notes'],
      search: 'Ann',
    }
    const b: RecordsQuery = {
      search: 'Ann ',
      searchKeys: ['notes', 'body'],
      filter: [
        { field: 'name', op: 'contains', value: 'ann' },
        { field: 'status', op: 'eq', value: 'open' },
      ],
    }
    expect(recordsQueryKey(a)).toBe(recordsQueryKey(b))
  })

  it('is order-independent for two filters on one field with one operator', () => {
    const open: RecordsQuery['filter'] = [{ field: 'tag', op: 'contains', value: 'red' }]
    const both = [...open, { field: 'tag', op: 'contains' as const, value: 'blue' }]
    expect(recordsQueryKey({ filter: both })).toBe(recordsQueryKey({ filter: [...both].reverse() }))
    expect(recordsQueryKey({ filter: both })).not.toBe(recordsQueryKey({ filter: open }))
  })

  it('keys a date range on its trimmed bounds, as the request is built', () => {
    expect(recordsQueryKey({ filter: [{ field: 'due_at', op: 'dateRange', from: ' 2026-11-01 ' }] })).toBe(
      recordsQueryKey({ filter: [{ field: 'due_at', op: 'dateRange', from: '2026-11-01' }] }),
    )
  })

  it('dedupes and sorts set-membership values, and separates page, page size, archived and sort', () => {
    const base: RecordsQuery = { filter: [{ field: 'status', op: 'in', values: ['b', 'a', 'b'] }] }
    expect(recordsQueryKey(base)).toBe(recordsQueryKey({ filter: [{ field: 'status', op: 'in', values: ['a', 'b'] }] }))
    expect(recordsQueryKey({ page: 2 })).not.toBe(recordsQueryKey({}))
    expect(recordsQueryKey({ pageSize: 10 })).not.toBe(recordsQueryKey({}))
    expect(recordsQueryKey({ includeArchived: true })).not.toBe(recordsQueryKey({}))
    expect(recordsQueryKey({ sort: { field: 'name', dir: 'asc' } })).not.toBe(recordsQueryKey({}))
  })

  it('normalizes out-of-range pages', () => {
    expect(recordsQueryKey({ page: 0 })).toBe(recordsQueryKey({ page: 1 }))
    expect(recordsQueryKey({ page: 2.9 })).toBe(recordsQueryKey({ page: 2 }))
  })
})
