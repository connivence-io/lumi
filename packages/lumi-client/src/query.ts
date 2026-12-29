/**
 * The record-list query every host runs: filters on fields inside `values` (equality, contains,
 * set membership, date ranges), search, sort, paging. Parameter building mirrors the admin's
 * `src/lib/eav.ts` listRecords and its server-side view filters.
 */

import { LumiError } from './errors.js'
import {
  checkSafeKey,
  clampPage,
  clampPageSize,
  containsParam,
  eqParam,
  gteParam,
  inListParam,
  isNullParam,
  ltParam,
  orderExpression,
  quoteFilterValue,
  rangeHeader,
  type QueryParam,
} from './postgrest.js'
import { recordSearchFilter, sanitizeSearchTerm } from './search.js'
import type { LumiRecord } from './types.js'

export type RecordFilter =
  | { field: string; op: 'eq'; value: string | number | boolean }
  | { field: string; op: 'contains'; value: string }
  | { field: string; op: 'in'; values: (string | number | boolean)[] }
  | { field: string; op: 'dateRange'; from?: string; to?: string }

export type RecordSort = {
  field: string
  dir: 'asc' | 'desc'
}

export type RecordsQuery = {
  filter?: RecordFilter[]
  sort?: RecordSort | null
  /** Case-insensitive substring match on title/name/slug, the primary property, and `searchKeys`. */
  search?: string
  page?: number
  pageSize?: number
  /** Archived rows are excluded unless this is true. */
  includeArchived?: boolean
  /** Extra `values` keys searched with the same ilike (docs pass body keys). */
  searchKeys?: string[]
}

export type RecordsPage = {
  rows: LumiRecord[]
  total: number
  page: number
  pageSize: number
}

export const RECORD_COLUMNS = ['id', 'object_id', 'values', 'created_at', 'updated_at', 'archived_at'] as const

/** The request `records.query` sends: URL query entries plus the `Range` and `Prefer` headers. */
export type RecordsRequestPlan = {
  query: QueryParam[]
  headers: Record<string, string>
}

export function buildRecordsQuery(
  objectId: string,
  primaryProperty: string | null,
  query: RecordsQuery = {},
): RecordsRequestPlan {
  const page = clampPage(query.page ?? 1)
  const pageSize = clampPageSize(query.pageSize ?? 25)
  const entries: QueryParam[] = [
    ['select', RECORD_COLUMNS.join(',')],
    eqParam('object_id', objectId),
  ]
  if (!query.includeArchived) entries.push(isNullParam('archived_at'))

  for (const filter of query.filter ?? []) {
    const column = `values->>${checkSafeKey(filter.field, 'filter field')}`
    switch (filter.op) {
      case 'eq':
        // Admin parity: an empty string filter value filters nothing and is skipped.
        if (filter.value !== '') entries.push(eqParam(column, filter.value))
        break
      case 'contains': {
        const term = sanitizeSearchTerm(filter.value)
        if (term) entries.push(containsParam(column, term))
        break
      }
      case 'in':
        entries.push(inListParam(column, filter.values))
        break
      case 'dateRange': {
        const from = filter.from?.trim()
        const to = filter.to?.trim()
        if (!from && !to) {
          throw new LumiError('validation', `Date-range filter on "${filter.field}" needs a from or a to bound.`)
        }
        if (from) entries.push(gteParam(column, from))
        if (to) entries.push(ltParam(column, to))
        break
      }
      default: {
        const exhaustive: never = filter
        throw new LumiError('validation', `Unknown filter on "${String(exhaustive)}".`)
      }
    }
  }

  const search = recordSearchFilter(query.search ?? '', primaryProperty, query.searchKeys)
  if (search) entries.push(['or', `(${search})`])

  const sort = query.sort ?? null
  entries.push(['order', sort ? `${orderExpression(sort.field, sort.dir)},id.asc` : 'updated_at.desc,id.asc'])

  return {
    query: entries,
    headers: {
      range: rangeHeader(page, pageSize),
      prefer: 'count=exact',
    },
  }
}

/** Canonical identity of one query, so hosts key and cache it the same way regardless of field order. */
export function recordsQueryKey(query: RecordsQuery = {}): string {
  const page = clampPage(query.page ?? 1)
  const pageSize = clampPageSize(query.pageSize ?? 25)
  // Sorted on the whole canonical filter: two filters on one field with one operator must not
  // depend on the order the host listed them in.
  const filters = (query.filter ?? [])
    .map((filter) => canonicalFilter(filter))
    .map((filter) => ({ filter, order: JSON.stringify([filter.field, filter.op, filter.value]) }))
    .sort((a, b) => (a.order < b.order ? -1 : a.order > b.order ? 1 : 0))
    .map((entry) => entry.filter)
  const searchKeys = [...new Set((query.searchKeys ?? []).map((key) => key.trim()).filter(Boolean))].sort()
  return JSON.stringify({
    page,
    pageSize,
    includeArchived: query.includeArchived === true,
    search: sanitizeSearchTerm(query.search ?? ''),
    searchKeys,
    sort: query.sort ? `${query.sort.field.trim()}.${query.sort.dir}` : null,
    filters,
  })
}

type CanonicalFilter = { field: string; op: string; value: string | string[] }

function canonicalFilter(filter: RecordFilter): CanonicalFilter {
  const field = filter.field.trim()
  switch (filter.op) {
    case 'eq':
      return { field, op: 'eq', value: String(filter.value) }
    case 'contains':
      return { field, op: 'contains', value: sanitizeSearchTerm(filter.value) }
    case 'in':
      return {
        field,
        op: 'in',
        value: [...new Set(filter.values.map((item) => quoteFilterValue(item)))].sort(),
      }
    case 'dateRange':
      return { field, op: 'dateRange', value: [filter.from?.trim() ?? '', filter.to?.trim() ?? ''] }
    default: {
      const exhaustive: never = filter
      return { field: String(exhaustive), op: 'unknown', value: '' }
    }
  }
}
