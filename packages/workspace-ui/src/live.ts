// Which queries a change touches. Pure: the host hears the event and
// invalidates what this returns.
import { lumiKeys, REQUESTS_OBJECT_SLUG } from '@lumi/client'

import type { LumiQueryKey } from './host/contract'

/** Every Lumi query: the answer when a change cannot be placed. */
export const ALL_LUMI_KEYS: LumiQueryKey = ['lumi']

const text = (value: unknown): string | null => (typeof value === 'string' && value.trim() ? value.trim() : null)

/**
 * The keys to invalidate for one `plugin.lumi.changed` payload:
 * `{object_id, record_id, object}`, every field optional (SPEC section 11).
 *
 * Record lists are keyed by object slug, so only a payload that names the slug
 * can be placed. Anything else, a payload with only ids included, invalidates
 * every Lumi query: a list must not stay stale because the event was terse.
 * `workspace` is the string the client was created with, `null` before the
 * backend said which.
 */
export function changedKeys(payload: unknown, workspace: string | null): LumiQueryKey[] {
  if (workspace === null || typeof payload !== 'object' || payload === null) {
    return [ALL_LUMI_KEYS]
  }

  const { object, record_id } = payload as Record<string, unknown>
  const slug = text(object)

  if (slug === null) {
    return [ALL_LUMI_KEYS]
  }

  const keys: LumiQueryKey[] = [lumiKeys.records(workspace, slug)]
  const recordId = text(record_id)

  if (recordId !== null) {
    keys.push(lumiKeys.record(workspace, recordId), lumiKeys.recordActivity(workspace, recordId))
  } else {
    // The object is known, the record is not: every open record and trail of the workspace.
    keys.push(lumiKeys.record(workspace, '').slice(0, 3), lumiKeys.recordActivity(workspace, '').slice(0, 3))
  }

  if (slug === REQUESTS_OBJECT_SLUG) {
    keys.push(lumiKeys.requests(workspace))
  }

  return keys
}
