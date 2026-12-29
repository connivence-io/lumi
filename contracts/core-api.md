<!-- Modified for the standalone source preview. -->
# Workspace client contract

Historical wire and schema observations, not fresh integration evidence. The standalone kit includes only local unit fixtures. Paths to database internals refer to the reference implementation, not to files you need to run.

- **[doc]** PostgREST's documented behaviour, not executed.

## Server configuration the client depends on

The self-host deploy (`deploy/selfhost/lib/envfile.sh`) writes a PostgREST config with:

- `db-schemas = "public"` — every path below is `public`, no `Accept-Profile` needed. **[schema]**
- `db-anon-role = "anon"` — a request without a token gets the `anon` role. `fetchTransport`
  sends no `authorization` header when the host's `getToken` returns nothing; RLS then shows
  `anon` no workspace and the client raises `not_found` for the workspace, not `auth`.
  **[schema]** **[rest]**
- `db-pre-request = "public.lumi_stamp_activity_source"` — runs before every request. **[schema]**
- `jwt-secret` — HS256, the same secret the gateway (`deploy/selfhost/server/lumi-gateway.mjs`)
  mints member JWTs with. **[schema]**

## Role and claims expected

The client's requests carry a member's JWT:

- `Authorization: Bearer <jwt>` **[rest]**. A token PostgREST cannot verify is `401` with
  code `PGRST301`. **[rest]**
- Claims: `sub` = the member's `auth.users` id, `role` = `authenticated`, `aud` =
  `authenticated` (the gateway's `newSession` shape). **[schema]** (gateway source) **[rest]**
  (a token with exactly these claims plus `exp`)
- PostgREST switches to the `authenticated` role and sets `request.jwt.claims`, which drives
  `auth.uid()`: the RLS policies and the activity trigger key on it. **[schema]** **[run]**
  **[rest]**
- Grants for `authenticated` exist on every table the client touches
  (`postgrest-grants.sql`). **[schema]**

## Headers the client sends

| header | where | value |
| --- | --- | --- |
| `accept` | every request | `application/json` |
| `authorization` | when a token is available | `Bearer <jwt>` (added by `fetchTransport`) |
| `content-type` | requests with a body | `application/json` |
| `prefer` | writes | `return=representation` — the row comes back in the response |
| `prefer` | list queries | `count=exact` — the total comes back in `content-range` |
| `range` | list queries | `<from>-<to>` (inclusive window) |
| `x-lumi-source` | every write | `ui` |

`x-lumi-source: ui` on an authenticated request makes `lumi_stamp_activity_source` set
`lumi.activity_source=ui`, and the activity trigger then stores `source=ui`. The same write
without the header stores `source=sql` (the trigger default). **[schema]** **[run]** **[rest]**

## Query grammar used (the whole subset)

- `select=<col1,col2,…>` — explicit column lists on every read and on `PATCH`. `POST` sends
  no `select`: the representation carries every column.
- Filters: `col=eq.<v>`, `col=is.null`, `col=in.(v1,v2)`, `col=ilike.*term*`,
  `col=gte.<v>`, `col=lt.<v>` — on row columns and on `values->>key` (a text read of the
  jsonb). Two bounds on one column are two query entries with the same name. **[rest]**
- Top-level filter values go **verbatim**, never quoted: `values->>status=eq.in progress`,
  `values->>name=eq.Quinn, Alex`, `values->>name=ilike.*n, ale*`. PostgREST takes everything
  after the operator as the value; a double quote there is compared as text
  (`eq."in progress"` matches no row whose status is `in progress`). **[rest]**
- Elements of an `in.(…)` list are bare when they contain only `[A-Za-z0-9_@.:+/-]`,
  otherwise double-quoted (`in.(open,"in progress","a,b")`). The client refuses an element
  that holds a double quote or a backslash. **[rest]** for the quoted elements.
- `or=(values->>title.ilike."*term*",…)` — one level, for search only. Inside `or` the
  values are double-quoted, so a term may hold commas and parentheses. The client strips
  `*`, `%`, `\` and `"` from a search or contains term first. **[rest]**
- `order=<expr>.<dir>[,id.asc]` — expr is a row column or a `values->>key` path. **[rest]**
- `limit=<n>` — activity trail reads. **[rest]**
- Query values are percent-encoded once by the transport (`fetchTransport` builds the URL
  with `URLSearchParams`); a forwarding host does the same. **[rest]**
- `content-range` with `Range` + `Prefer: count=exact`: `<from>-<to>/<total>` on a page with
  rows; `*/<total>` on an empty one; `/*` means no total. A page with fewer rows than the
  total is status `206`, a full result is `200`. A window that starts **past** the last row
  is `416` with code `PGRST103` and `content-range: */<total>`; a window that starts exactly
  at the total is an empty `206`. The client reads the 416 as an empty page with that
  total. **[rest]**

## Tables

No views: the v0 schema creates none, and the client uses no view. **[schema]**

The client touches five tables. The column list after each is the exact `select` it sends.

### `workspaces` — read

`id,owner_id,name,slug,created_at`
Filters: `id=eq.<uuid>` (binding by id) or `slug=eq.<slug>` (binding by slug). Exactly one
row is expected; zero rows is a client `not_found`. **[run]**

### `workspace_objects` — read

`id,workspace_id,slug,name,primary_property,created_at,proposal_gate,archived_at`
Filters: `workspace_id=eq.<wid>` (+ `archived_at=is.null` unless archived are included) for
`objects.list`; `workspace_id=eq.<wid>` + (`slug=eq.<slug>` or `id=eq.<uuid>`) for
`objects.get`. Order: `slug.asc` for lists. `workspace_id` + `slug` and `workspace_id` + `id`
are unique. **[schema]** **[run]**

### `workspace_properties` — read

`id,object_id,slug,name,type,options,relation_object_id,position,archived_at`
Filters: `object_id=eq.<oid>` + `archived_at=is.null` (archive/unarchive reads include
archived properties: no `archived_at` filter). Order: `position.asc,id.asc`. **[run]**

### `workspace_records` — read and write

`id,object_id,values,created_at,updated_at,archived_at`

Reads (`records.query`):

- `object_id=eq.<oid>` always; `archived_at=is.null` unless `includeArchived`.
- Property filters on `values->>key` as above.
- Search: `or=(values->>title.ilike."*t*",values->>name.ilike."*t*",values->>slug.ilike."*t*"[,values->>primary][,values->>extra]…)`
  — the term is sanitized (no `* % \ "`), the title key list is `title,name,slug` plus the
  object's primary property and extra keys. **[run]** **[rest]**
- Default order `updated_at.desc,id.asc`; a sort on a property is
  `values->>key.dir,id.asc`. **[run]** **[rest]**
- Paging: `Range` header + `Prefer: count=exact`; the page's total comes from
  `content-range`, on a `200`, a `206` and a `416` alike. **[run]** **[rest]**
- `requests.list` reads the same table scoped to the `requests` object, with
  `values->>status=in.(<status>)` where the status is one of `open`, `answered`,
  `dismissed` (no status filter for `all`), order `created_at.asc,id.asc`. **[run]** **[rest]**

Writes:

- `POST` with body `{"object_id":"<uuid>","values":{…}}`, `Prefer: return=representation`,
  `x-lumi-source: ui` → `201` + `[row]`. **[run]** **[rest]**
- `PATCH` with body `{"values":{…}, "archived_at":…, "updated_at":"<now>"}` (archive and
  unarchive add `archived_at`; every write stamps `updated_at` — the v0 schema has no
  trigger maintaining it), `Prefer: return=representation`, `x-lumi-source: ui`, filters
  `id=eq.<uuid>` + `updated_at=eq.<token>` → `200` + `[row]`, or `200` + `[]` when the
  guard matched nothing (the client raises `conflict`). **[run]** **[rest]**
- The guard token is the `updated_at` text exactly as PostgREST returned it
  (`2026-11-20T20:42:15.201868+00:00`, microseconds included). A host must not pass it
  through `Date`: that drops the microseconds and the guard never matches. **[rest]**
- The stamped `updated_at` is the client's clock, in milliseconds. It is a concurrency
  token and the default sort key, not an audit time; `activity_events.created_at` is the
  server's. **[schema]**
- A table read or a `return=representation` write that answers `2xx` with anything but a
  JSON array is a `server` error in the client, never an empty result.

### `activity_events` — read

`id,user_id,workspace_id,actor_kind,actor_id,action,entity_type,entity_slug,payload,created_at,record_id,source,origin,session_kind`
Filter: `record_id=eq.<uuid>`. Order: `created_at.desc`. `limit` (default 100, clamped to
1..1000). **[run]** **[rest]**

## RPC functions

The client calls two, both by `POST <root>/rpc/<name>` with a JSON object body and
`accept: application/json`; the scalar result is the response body. **[run]** **[rest]**

| function | signature | returns | used by |
| --- | --- | --- | --- |
| `lumi_workspace_role` | `(p_workspace_id uuid) → text` | the caller's role (`owner`, `admin`, `member`, `guest`) or null | `me()` |
| `lumi_can_manage` | `(p_workspace_id uuid) → boolean` | role is owner/admin **and** the workspace is not `personal` | `me()` |

Present in the schema, used by other surfaces, **not** used by this client:

- `lumi_activity_last_by_entity_type(p_workspace_id uuid) → table(entity_type text, last_at timestamptz)`
  — SECURITY INVOKER (caller RLS applies); the admin object index batches one call per
  workspace. **[schema]**
- `accept_workspace_invite(token text) → uuid` — the admin invite flow. **[schema]**
- `promote_record_proposal`, `reject_record_proposal`, `submit_record_write` — proposal
  decision and agent write paths; they read the session settings `lumi.actor_kind` /
  `lumi.proposal_decide`, not PostgREST client headers. **[schema]**

## Authorship, as the schema records it (SPEC section 10)

Every watched-table mutation writes one `activity_events` row through
`private.activity_log_mutation()`:

- With a JWT subject (`auth.uid()`), the actor is that user with kind `human`. **[run]**
- Otherwise the session pair `lumi.actor_kind` / `lumi.actor_id` — an agent write path this
  client never takes (its writes are human writes). **[schema]**
- `source` comes from `lumi.activity_source` (set by the pre-request hook for
  `x-lumi-source: ui`), else `lumi.source`, else `sql`. The accepted set is
  `ui, api, mcp, sql, system, agent` — the SPEC prose lists five and omits `agent`, which
  `private.activity_resolved_source()` and the column CHECK accept. **[schema]**
- `origin` is stamped by `private.activity_events_stamp()` from the same inputs; it is not
  client-writable. **[schema]**
- `private.gate_agent_record_write()`: an update of `workspace_records.values` with **no**
  JWT subject, session `lumi.actor_kind=agent`, and the object's `proposal_gate` set, lands
  in `record_proposals` and leaves `values` unchanged. A member-JWT write (all of this
  client's writes) always applies. **[schema]**

## Error mapping

PostgREST responses map onto one `LumiError` with a `kind`:

| response | kind |
| --- | --- |
| 401 | `auth` **[rest]** (`PGRST301`, a token that does not verify) |
| 403, or body code `42501` on any status but 401 | `forbidden` **[rest]** (an insert RLS refuses is `403` + `42501`) |
| 404 | `not_found` **[rest]** (`PGRST205` unknown table and `PGRST202` unknown function are both `404`); client-side not-found paths **[run]** |
| 409, or body code `23505` | `conflict` **[rest]** (`409` + `23505` on the unique index on `(object_id, values->>slug)` for live rows) |
| 400, 422, any other 4xx | `validation` **[rest]** for `400` + `22P02` (an id that is not a uuid); 422 **[doc]** |
| 416 on a paged list (`PGRST103`) | no error: an empty page with the total **[rest]** |
| 429, 5xx | `server` **[doc]** |
| 2xx whose body is not a JSON array, on a table read or a representation write | `server` |
| transport rejected (no response) | `network` **[rest]** (connection refused) |
| `PATCH` guarded on `updated_at` returns `200 []` | `conflict` **[run]** **[rest]** |

## Per-method request table

| client call | requests issued |
| --- | --- |
| `workspace()` / `workspaceId()` (lazy, cached, retryable after failure) | `GET workspaces?select=…&slug=eq.<slug>` (or `id=eq.<uuid>`) |
| `objects.list({includeArchived})` | `GET workspace_objects?select=…&workspace_id=eq.<wid>&order=slug.asc[&archived_at=is.null]` |
| `objects.get(slugOrId)` | `GET workspace_objects?…&workspace_id=eq.<wid>&slug=eq.<slug>` (or `id=eq.<uuid>`), then `GET workspace_properties?…&object_id=eq.<oid>&order=position.asc,id.asc&archived_at=is.null` |
| `records.query(object, q)` | object row as in `objects.get` (skipped when an object is passed), then `GET workspace_records?…` with the filters/search/order from `q`, headers `Range` + `Prefer: count=exact`; `200`, `206` and `416` are all read as a page |
| `records.get(id)` | `GET workspace_records?select=…&id=eq.<uuid>` |
| `records.create(object, values)` | object row, then `POST workspace_records` |
| `records.update(id, {values}, {expectedUpdatedAt})` | (no token: `records.get` first) `PATCH workspace_records?id=eq…&updated_at=eq…` |
| `records.archive(id)` / `unarchive(id)` | `records.get`, object row, properties (archived included), then guarded `PATCH` |
| `activity.forRecord(id, {limit})` | `GET activity_events?…&record_id=eq…&order=created_at.desc&limit=<n>` |
| `requests.list({status,page,pageSize})` | object row for slug `requests` (absent → `not_found`), then `GET workspace_records?…&object_id=eq…&archived_at=is.null&order=created_at.asc,id.asc[&values->>status=in.(…)]` with `Range` + `count=exact`; `200`, `206` and `416` are all read as a page |
| `requests.answer(id, answer)` | `records.get`, `requests` object row, then guarded `PATCH` with `answer`, `status=answered`, `answered_at=<UTC date>` |
| `me()` | `POST rpc/lumi_workspace_role`, `POST rpc/lumi_can_manage` (in parallel) |

## What this contract deliberately does not include

- No realtime: the client holds no subscription (the admin app holds none either; desktop
  live updates come from the plugin event channel, SPEC section 4). **[schema]** (no
  `postgres_changes` usage anywhere in the admin app)
- No DDL, no table creation, no implicit schema change — including for the `requests` object. **[run]**
- No deletes: the client only writes `values`, `archived_at` and `updated_at` on
  `workspace_records`. **[run]**
