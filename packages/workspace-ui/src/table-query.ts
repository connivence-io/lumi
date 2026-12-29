// From what the person set on a table (types.ts, `TableQuery`) to the query
// the typed client runs. Pure.
import { BODY_PROPERTY_KEYS, type LumiProperty, type RecordFilter, type RecordsQuery } from '@lumi/client'

import { PAGE_SIZE } from './data'
import { knownType } from './format'
import type { TableFilter, TableQuery } from './types'

/** How one field is filtered: the operator follows the property's type. */
export type FilterKind = 'contains' | 'choice' | 'boolean' | 'number' | 'dateRange'

/**
 * How a field is filtered, or `null` when it cannot be. A lookup is computed,
 * not stored, so the core has nothing to match. A relation stores record ids:
 * `records.query` has no join, so it could only match an id, which nobody types.
 */
export function filterKind(property: Pick<LumiProperty, 'type'>, hasOptions: boolean): FilterKind | null {
  const type = knownType(property.type)

  if (type === null) {
    return 'contains'
  }

  switch (type) {
    case 'select':
      // A select with no declared choice is matched as text: the schema lists nothing to pick from.
      return hasOptions ? 'choice' : 'contains'
    case 'boolean':
      return 'boolean'
    case 'number':
      return 'number'
    case 'date':
      return 'dateRange'
    // A multi-select is stored as a JSON list: `values->>key` reads the list as
    // text, so one choice is matched as a substring of it.
    case 'multi_select':
    case 'text':
    case 'email':
      return 'contains'
    case 'relation':
    case 'lookup':
      return null
    default: {
      const unhandled: never = type

      return unhandled
    }
  }
}

/** The client filter for one table filter, or `null` while it is incomplete. */
export function toRecordFilter(filter: TableFilter, kind: FilterKind): RecordFilter | null {
  const value = filter.value.trim()
  const to = filter.to?.trim() ?? ''

  switch (kind) {
    case 'contains':
      return value ? { field: filter.field, op: 'contains', value } : null
    case 'choice':
      return value ? { field: filter.field, op: 'in', values: [value] } : null
    case 'boolean':
      return value === 'true' || value === 'false' ? { field: filter.field, op: 'eq', value } : null
    case 'number':
      return value !== '' && Number.isFinite(Number(value)) ? { field: filter.field, op: 'eq', value: Number(value) } : null
    case 'dateRange':
      return value || to
        ? { field: filter.field, op: 'dateRange', ...(value ? { from: value } : {}), ...(to ? { to } : {}) }
        : null
    default: {
      const unhandled: never = kind

      return unhandled
    }
  }
}

/** The query `records.query` runs for a table. Filters on fields the object no longer has are dropped. */
export function toRecordsQuery(
  query: TableQuery,
  properties: readonly LumiProperty[],
  kindOf: (property: LumiProperty) => FilterKind | null
): RecordsQuery {
  const filter = (query.filters ?? []).flatMap(item => {
    const property = properties.find(candidate => candidate.slug === item.field)
    const kind = property ? kindOf(property) : null
    const built = kind ? toRecordFilter(item, kind) : null

    return built ? [built] : []
  })
  const search = query.search?.trim() ?? ''

  return {
    page: query.page ?? 1,
    pageSize: PAGE_SIZE,
    ...(filter.length ? { filter } : {}),
    ...(query.sort ? { sort: query.sort } : {}),
    ...(search ? { search, searchKeys: [...BODY_PROPERTY_KEYS] } : {}),
    ...(query.includeArchived ? { includeArchived: true } : {})
  }
}

/**
 * Whether a column can be sorted. The core orders by `values->>field`, the
 * field read as text: a lookup is not stored, and a relation would order by id.
 */
export function isSortable(property: Pick<LumiProperty, 'type'>): boolean {
  return property.type !== 'lookup' && property.type !== 'relation'
}

/** Click a column: ascending, then descending, then the default order again. */
export function nextSort(current: TableQuery['sort'], field: string): TableQuery['sort'] {
  if (current?.field !== field) {
    return { field, dir: 'asc' }
  }

  return current.dir === 'asc' ? { field, dir: 'desc' } : null
}
