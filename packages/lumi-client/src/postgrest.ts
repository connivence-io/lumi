/**
 * Pure PostgREST wire helpers: filter-value quoting, parameter building, Range/Prefer
 * handling, and `content-range` parsing. No I/O; the client and both transports compose these.
 */

import { LumiError } from './errors.js'

/** List elements with none of PostgREST's reserved characters go bare; everything else is quoted. */
const PLAIN_FILTER_VALUE = /^[A-Za-z0-9_@.:+/-]+$/

/** Property/value keys that are safe to embed in `values->>key` paths and `order` expressions. */
export const SAFE_KEY = /^[A-Za-z0-9_]+$/

/** One query parameter as an ordered `[name, value]` pair (repeated names are two bounds). */
export type QueryParam = readonly [string, string]

/** Characters the PostgREST `in.(…)` list cannot carry through quoting (admin parity: `UNSAFE_IN_VALUE`). */
const UNSAFE_IN_VALUE = /["\\]/

export function checkSafeKey(key: string, what: string): string {
  const trimmed = key.trim()
  if (!trimmed || !SAFE_KEY.test(trimmed)) {
    throw new LumiError('validation', `${what} "${key}" is not a safe property key (letters, digits, underscore).`)
  }
  return trimmed
}

/**
 * One element of an `in.(…)` list or of an `or=(…)` clause, as PostgREST expects it there:
 * bare when plain (dates, uuids, numbers, safe tokens), else double-quoted. PostgREST only
 * reads double quotes inside a list or a logic tree. On a top-level filter (`col=eq.<value>`)
 * the quotes would be part of the compared text, so those use {@link filterValue}.
 */
export function quoteFilterValue(value: string | number | boolean): string {
  if (typeof value === 'number') return Number.isFinite(value) ? String(value) : JSON.stringify(String(value))
  if (typeof value === 'boolean') return value ? 'true' : 'false'
  if (value === '') return '""'
  return PLAIN_FILTER_VALUE.test(value) ? value : JSON.stringify(value)
}

export function inListValue(values: readonly (string | number | boolean)[]): string {
  if (values.length === 0) {
    throw new LumiError('validation', 'A set-membership filter needs at least one value.')
  }
  for (const value of values) {
    if (typeof value === 'string' && UNSAFE_IN_VALUE.test(value)) {
      throw new LumiError('validation', 'Set-membership values cannot carry a double quote or a backslash.')
    }
  }
  return values.map((value) => quoteFilterValue(value)).join(',')
}

/**
 * The value of a top-level filter (`col=<op>.<value>`). PostgREST takes everything after the
 * operator verbatim, reserved characters and double quotes included, so nothing is quoted or
 * escaped here; the transport percent-encodes the query string.
 */
export function filterValue(value: string | number | boolean): string {
  return typeof value === 'boolean' ? (value ? 'true' : 'false') : String(value)
}

/** `col=eq.<value>` */
export function eqParam(column: string, value: string | number | boolean): QueryParam {
  return [column, `eq.${filterValue(value)}`]
}

/** `col=is.null` */
export function isNullParam(column: string): QueryParam {
  return [column, 'is.null']
}

/** `col=in.(a,b)` */
export function inListParam(column: string, values: readonly (string | number | boolean)[]): QueryParam {
  return [column, `in.(${inListValue(values)})`]
}

/** `col=ilike.*term*`; the term must already be sanitized (no `*`, `%`, backslash). */
export function containsParam(column: string, term: string): QueryParam {
  return [column, `ilike.*${term}*`]
}

/** `col=gte.<value>` / `col=lt.<value>` — text comparison, as the admin's date-range scan does. */
export function gteParam(column: string, value: string): QueryParam {
  return [column, `gte.${filterValue(value)}`]
}

export function ltParam(column: string, value: string): QueryParam {
  return [column, `lt.${filterValue(value)}`]
}

/** Values path for one field inside `values`, e.g. `values->>status`. */
export function valuesPath(field: string): string {
  return `values->>${checkSafeKey(field, 'filter field')}`
}

/** PostgREST `order=` expression for one sort: row column, or a `values` path for a property. */
export function orderExpression(field: string, dir: 'asc' | 'desc'): string {
  return `${sortPath(field)}.${dir}`
}

const ROW_SORT_COLUMNS = new Set(['id', 'object_id', 'workspace_id', 'created_at', 'updated_at', 'archived_at'])

function sortPath(field: string): string {
  const trimmed = field.trim()
  if (ROW_SORT_COLUMNS.has(trimmed)) return trimmed
  return valuesPath(trimmed)
}

/** Page window as the `Range` header PostgREST pages with. */
export function rangeHeader(page: number, pageSize: number): string {
  const from = (page - 1) * pageSize
  return `${from}-${from + pageSize - 1}`
}

/**
 * Total out of a `content-range` header. `0-24/57` → 57, a star-range head with a count
 * (`star/57`) → 57, an unknown total (`0-24/star`) → null.
 */
export function parseContentRange(value: string | null): number | null {
  if (!value) return null
  const total = value.split('/')[1]
  if (!total) return null
  const parsed = Number(total)
  return Number.isFinite(parsed) ? parsed : null
}

export function clampPage(page: number): number {
  if (!Number.isFinite(page)) return 1
  return Math.min(Math.max(1, Math.trunc(page)), 1_000_000)
}

export function clampPageSize(pageSize: number): number {
  if (!Number.isFinite(pageSize) || pageSize < 1) return 25
  return Math.min(Math.trunc(pageSize), 1000)
}
