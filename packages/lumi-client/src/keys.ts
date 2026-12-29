/**
 * Query keys so every host caches and invalidates the same way. `workspace` is the exact string
 * the client was created with (slug or id). Prefix keys (no trailing segments) are what hosts
 * pass to `invalidateQueries({ queryKey: … })` after a write.
 */

import { clampPage, clampPageSize } from './postgrest.js'
import { recordsQueryKey, type RecordsQuery } from './query.js'
import type { LumiRequestStatusFilter } from './types.js'

function key(...parts: (string | number)[]): string[] {
  return ['lumi', ...parts.map(String)]
}

export const lumiKeys = {
  /** The bound workspace row. */
  workspace: (workspace: string) => key('workspace', workspace),

  /** The object list; the key carries its own archived flag. */
  objects: (workspace: string, includeArchived = false) => key('objects', workspace, includeArchived ? 'with-archived' : 'live'),

  /**
   * One object with its properties. Its own family, like `record` beside `records`: under
   * `objects` an object whose slug is `live` or `with-archived` would share the list's key.
   */
  object: (workspace: string, slugOrId: string) => key('object', workspace, slugOrId),

  /** Every record list of one object, any query. Invalidate after a write. */
  records: (workspace: string, object: string) => key('records', workspace, object),

  /** One record list result. */
  recordsQuery: (workspace: string, object: string, query: RecordsQuery = {}) =>
    key('records', workspace, object, recordsQueryKey(query)),

  /** One record by id. */
  record: (workspace: string, id: string) => key('record', workspace, id),

  /** The activity trail of one record. */
  recordActivity: (workspace: string, id: string) => key('activity', workspace, 'record', id),

  /** Every "Needs you" list, any status. Invalidate after `requests.answer`. */
  requests: (workspace: string) => key('requests', workspace),

  /** One "Needs you" list page. Page and page size are part of the key: two pages are two results. */
  requestsList: (workspace: string, status: LumiRequestStatusFilter = 'open', page = 1, pageSize = 25) =>
    key('requests', workspace, status, clampPage(page), clampPageSize(pageSize)),

  /** The caller's standing in the bound workspace. */
  me: (workspace: string) => key('me', workspace),
} as const
