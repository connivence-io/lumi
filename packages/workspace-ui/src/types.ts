// What a view is told and what it tells back. A view holds no routing: the
// host owns where "open this" leads, and keeps the position (SPEC section 6).

/** One filter of a table, as the person typed it. The operator follows the
 *  field's type (see `toRecordFilters` in table-query.ts). */
export interface TableFilter {
  field: string
  value: string
  /** Upper bound of a date range. */
  to?: string
}

/** Everything that decides which rows a table shows. Part of the position. */
export interface TableQuery {
  search?: string
  sort?: { field: string; dir: 'asc' | 'desc' } | null
  filters?: TableFilter[]
  page?: number
  includeArchived?: boolean
}

/** A place inside the Lumi page. Plain JSON, so a host can store it. */
export type LumiTarget =
  | { view: 'home' }
  | { view: 'records'; object: string; query?: TableQuery }
  | { view: 'record'; id: string }
  | { view: 'new-record'; object: string }
  | { view: 'missions' }
  | { view: 'needs-you' }

export type OnNavigate = (target: LumiTarget) => void

export type OnOpenRecord = (recordId: string) => void

export const HOME: LumiTarget = { view: 'home' }

const isText = (value: unknown): value is string => typeof value === 'string' && value !== ''

function isObject(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value)
}

function parseTableQuery(value: unknown): TableQuery | undefined {
  if (!isObject(value)) {
    return undefined
  }

  const query: TableQuery = {}

  if (typeof value.search === 'string') {
    query.search = value.search
  }

  if (isObject(value.sort) && isText(value.sort.field) && (value.sort.dir === 'asc' || value.sort.dir === 'desc')) {
    query.sort = { field: value.sort.field, dir: value.sort.dir }
  }

  if (Array.isArray(value.filters)) {
    query.filters = value.filters.flatMap(filter =>
      isObject(filter) && isText(filter.field) && typeof filter.value === 'string'
        ? [{ field: filter.field, value: filter.value, ...(typeof filter.to === 'string' ? { to: filter.to } : {}) }]
        : []
    )
  }

  if (typeof value.page === 'number' && Number.isInteger(value.page) && value.page > 0) {
    query.page = value.page
  }

  if (value.includeArchived === true) {
    query.includeArchived = true
  }

  return query
}

/** A stored position, checked field by field. Anything that is not a position is the home. */
export function parseTarget(value: unknown): LumiTarget {
  if (!isObject(value)) {
    return HOME
  }

  switch (value.view) {
    case 'records': {
      if (!isText(value.object)) {
        return HOME
      }

      const query = parseTableQuery(value.query)

      return query ? { view: 'records', object: value.object, query } : { view: 'records', object: value.object }
    }
    case 'record':
      return isText(value.id) ? { view: 'record', id: value.id } : HOME
    case 'new-record':
      return isText(value.object) ? { view: 'new-record', object: value.object } : HOME
    case 'missions': return { view: 'missions' }
    case 'needs-you':
      return { view: 'needs-you' }
    default:
      return HOME
  }
}
