// Modified for the standalone source preview; see CHANGES.md.
/**
 * The v0 model, derived from `deploy/selfhost/schema/seed.sql` and the columns the admin
 * app reads (`src/lib/collections.ts`, `src/lib/eav.ts`). Column names are 1:1 with the
 * schema; no DTO or rename layer.
 */

import type { JsonObject } from './util.js'

/** `public.workspaces`. */
export type LumiWorkspace = {
  id: string
  owner_id: string | null
  name: string
  slug: string
  created_at: string
}

/** `workspace_members.role`, plus `admin`, the legacy manager role `lumi_workspace_role` can still return. */
export type LumiMemberRole = 'owner' | 'admin' | 'member' | 'guest'

/** `public.workspace_members`. */
export type LumiMember = {
  id: string
  workspace_id: string
  user_id: string
  role: LumiMemberRole
  created_at: string
}

/** `public.workspace_objects`: the type registry entry for one object. */
export type LumiObject = {
  id: string
  workspace_id: string
  slug: string
  name: string
  /** Values key holding the record title (docs: `title`, tasks: `name`). */
  primary_property: string | null
  created_at: string
  /**
   * Opt-in gate. True stores an agent-session update of `workspace_records.values` as a
   * `record_proposals` row and leaves `values` unchanged. Writes carrying a member JWT
   * (every write this client makes) always apply.
   */
  proposal_gate: boolean
  /** Soft hide; NULL = live. */
  archived_at: string | null
}

/** `workspace_properties.type`, matching the prod `workspace_properties_type_check` list. */
export type LumiPropertyType =
  | 'text'
  | 'email'
  | 'select'
  | 'multi_select'
  | 'date'
  | 'number'
  | 'boolean'
  | 'relation'
  | 'lookup'

/** `public.workspace_properties`: one typed field definition. */
export type LumiProperty = {
  id: string
  object_id: string
  slug: string
  name: string
  type: LumiPropertyType | string
  /** Select/multi_select options; lookup config `{ relation_property, target_property }` lives here too. */
  options: unknown
  /** Target object when `type` is `relation`. */
  relation_object_id: string | null
  position: number
  /** Soft hide; NULL = live. Record values for an archived property are kept. */
  archived_at: string | null
}

/** An object plus its live property definitions, as `objects.get` returns it. */
export type LumiObjectDetail = LumiObject & {
  properties: LumiProperty[]
}

/** `public.workspace_records`. `values` holds the typed fields the properties describe. */
export type LumiRecord = {
  id: string
  object_id: string
  values: JsonObject
  created_at: string
  updated_at: string
  /** Soft archive stamp; NULL = live. */
  archived_at: string | null
}

/**
 * `activity_events.source`: the channel the write came in on. `api` is the legacy value the
 * CHECK keeps. From `lumi.activity_source`, else `lumi.source`, else `sql`. Not client-writable.
 */
export type LumiActivitySource = 'ui' | 'api' | 'mcp' | 'sql' | 'system' | 'agent'

/**
 * `activity_events.origin`: `human` when the request carried a JWT subject, else the session
 * `lumi.actor_kind`, else `system`. Stamped by `private.activity_events_stamp`; not client-writable.
 */
export type LumiActivityOrigin = 'human' | 'agent' | 'system' | 'untrusted'

/** `public.activity_events`, one row per mutation of a watched table. */
export type LumiActivityEvent = {
  id: string
  user_id: string | null
  workspace_id: string | null
  /** `human`, `agent`, `system`, or a stored legacy value. */
  actor_kind: string | null
  /** Human: the user id. Agent: the 3-segment `demo.<brain>.<slug>` seat id when signed. */
  actor_id: string | null
  action: string | null
  entity_type: string | null
  entity_slug: string | null
  payload: JsonObject | null
  created_at: string
  /** UUID of the mutated row when the source table has a uuid id. */
  record_id: string | null
  source: LumiActivitySource | string | null
  origin: LumiActivityOrigin | string | null
  /** Optional `lumi.session_kind` (trimmed, max 64); null until the vocabulary is locked. */
  session_kind: string | null
}

/** The caller's standing in the bound workspace, from the RPCs the schema exposes. */
export type LumiMe = {
  workspaceId: string
  role: LumiMemberRole | null
  /** `lumi_can_manage`: role is owner/admin and the workspace is not `personal`. */
  canManage: boolean
}

/** SPEC section 10: `kind` of a "Needs you" item. */
export type LumiRequestKind = 'question' | 'approval'

/** SPEC section 10: `status` of a "Needs you" item. */
export type LumiRequestStatus = 'open' | 'answered' | 'dismissed'

/** Statuses `requests.list` can filter on. `all` lifts the filter. */
export type LumiRequestStatusFilter = LumiRequestStatus | 'all'

/**
 * A "Needs you" item: a record of the object with slug `requests`, mapped from its `values`
 * (SPEC section 10). No table is added; a workspace without the object gets a clear error.
 */
export type RequestItem = {
  id: string
  /** `values.title`: the question or the approval asked, in one line. */
  title: string
  kind: LumiRequestKind | ''
  status: LumiRequestStatus | ''
  /** `values.detail`: context for the human, markdown allowed. */
  detail: string
  /** `values.choices`: one allowed answer per line; empty means a free answer. */
  choices: string[]
  /** `values.answer`: what the human answered. */
  answer: string
  /** `values.asked_by`: id of the agent that asked. */
  askedBy: string
  /** `values.about`: the record the item is about (relation: record id or list of ids). */
  about: string | string[] | null
  /** `values.answered_at`: when the human answered. */
  answeredAt: string
  createdAt: string
  updatedAt: string
  archivedAt: string | null
  /** The raw `values` object, for any field the mapping does not name. */
  values: JsonObject
}
