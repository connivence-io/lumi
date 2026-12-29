/**
 * Record search, ported from the admin app (`src/lib/eav-search.ts`) so the client matches
 * the ilike behaviour the table views already run on: case-insensitive substring match on
 * `values->>title`, `values->>name`, `values->>slug`, the object's primary property, and any
 * extra keys (docs pass `body`, `body_md`).
 */

import { SAFE_KEY } from './postgrest.js'
import type { JsonObject } from './util.js'

export const RECORD_SEARCH_KEYS = ['title', 'name', 'slug'] as const

/** Strips what would break out of a quoted PostgREST filter value or act as a wildcard. */
export function sanitizeSearchTerm(input: string): string {
  return input.replace(/[*%\\"]/g, ' ').replace(/\s+/g, ' ').trim()
}

function searchKeys(primaryProperty?: string | null, extraKeys?: readonly string[]): string[] {
  const keys: string[] = [...RECORD_SEARCH_KEYS]
  if (primaryProperty && SAFE_KEY.test(primaryProperty) && !keys.includes(primaryProperty)) {
    keys.push(primaryProperty)
  }
  for (const key of extraKeys ?? []) {
    if (SAFE_KEY.test(key) && !keys.includes(key)) keys.push(key)
  }
  return keys
}

/**
 * One PostgREST `or` body: `values->>key.ilike."*term*"` clauses, comma-joined. Null when there
 * is nothing to search. The caller wraps it in `or=(…)`.
 */
export function recordSearchFilter(
  input: string,
  primaryProperty?: string | null,
  extraKeys?: readonly string[],
): string | null {
  const term = sanitizeSearchTerm(input)
  if (!term) return null
  return searchKeys(primaryProperty, extraKeys)
    .map((key) => `values->>${key}.ilike."*${term}*"`)
    .join(',')
}

/** In-memory form of {@link recordSearchFilter}, for a result set that was already loaded. */
export function recordMatchesQuery(
  values: JsonObject,
  query: string,
  primaryProperty?: string | null,
  extraKeys?: readonly string[],
): boolean {
  const term = sanitizeSearchTerm(query).toLowerCase()
  if (!term) return true
  return searchKeys(primaryProperty, extraKeys).some((key) =>
    String(values[key] ?? '').toLowerCase().includes(term),
  )
}
