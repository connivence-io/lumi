/**
 * Archive semantics, ported from the admin app's `src/lib/record-save.ts`, without its
 * per-object policy table: the schema-generic rule is that a row with a `status` property and a
 * stored status pairs `values.status` with `archived_at`; a row without either sets or clears
 * `archived_at` alone. The previous status is stashed on `values.status_before_archive`.
 */

import type { JsonObject } from './util.js'
import { asString } from './util.js'
import { LumiError } from './errors.js'

export const ARCHIVED_STATUS = 'archived'
export const STATUS_BEFORE_ARCHIVE = 'status_before_archive'
/** Unarchive uses this when nothing restorable was stashed. */
export const RESTORED_STATUS_FALLBACK = 'active'

export type HasStatusProperty = { slug: string }

/** True when the object defines a `status` property. */
export function objectHasStatusProperty(properties: readonly HasStatusProperty[]): boolean {
  return properties.some((property) => property.slug === 'status')
}

/**
 * Status is paired with `archived_at` only when the object has a status property and this row
 * has a status. A journal row (no status property) or a status-less row is `archived_at` only.
 */
export function archivePairsStatus(values: JsonObject, hasStatusProperty: boolean): boolean {
  if (!hasStatusProperty) return false
  return asString(values.status).trim() !== ''
}

export type ArchivePatch = { archived_at: string } | { archived_at: string; values: JsonObject }

/** The write archive makes: `archived_at` now, plus the status pairing when the row has a status. */
export function archivePatch(values: JsonObject, now: string, hasStatusProperty: boolean): ArchivePatch {
  if (!archivePairsStatus(values, hasStatusProperty)) return { archived_at: now }
  const previous = asString(values.status).trim()
  const next: JsonObject = { ...values, status: ARCHIVED_STATUS }
  if (previous && previous !== ARCHIVED_STATUS) next[STATUS_BEFORE_ARCHIVE] = previous
  return { archived_at: now, values: next }
}

export type UnarchivePatch = { archived_at: null } | { archived_at: null; values: JsonObject }

/** The write unarchive makes: clear `archived_at`, restore the stashed status when the row pairs. */
export function unarchivePatch(
  values: JsonObject,
  explicitStatus: string | undefined,
  hasStatusProperty: boolean,
): UnarchivePatch {
  if (!archivePairsStatus(values, hasStatusProperty)) return { archived_at: null }
  const explicit = explicitStatus?.trim() ?? ''
  const stashed = asString(values[STATUS_BEFORE_ARCHIVE]).trim()
  const current = asString(values.status).trim()
  if (!explicit && !stashed && !current) return { archived_at: null }
  const restored =
    explicit && explicit !== ARCHIVED_STATUS
      ? explicit
      : stashed && stashed !== ARCHIVED_STATUS
        ? stashed
        : RESTORED_STATUS_FALLBACK
  const next: JsonObject = { ...values, status: restored }
  delete next[STATUS_BEFORE_ARCHIVE]
  return { archived_at: null, values: next }
}

/** True when the row counts as archived (a paired row needs the stamp or the archive status). */
export function countsAsArchived(input: {
  values: JsonObject
  archivedAt: string | null
  hasStatusProperty: boolean
}): boolean {
  const stamped = input.archivedAt != null && input.archivedAt !== ''
  if (!input.hasStatusProperty) return stamped
  if (!archivePairsStatus(input.values, true)) return stamped
  const status = asString(input.values.status).trim()
  return status === ARCHIVED_STATUS || stamped
}

/**
 * Refuse an archive whose status token is outside the status property's option list. An empty
 * option list is not a closed list (admin parity: `archiveStatusAllowed`).
 */
export function assertArchiveStatusAllowed(status: string, options: readonly string[], objectSlug: string): void {
  if (options.length === 0) return
  if (options.includes(status)) return
  const target = objectSlug ? `a ${objectSlug} record` : 'this record'
  throw new LumiError('validation', `Can't archive ${target}. "${status}" is not one of its status options.`)
}
