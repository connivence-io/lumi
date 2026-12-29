# Modified for the standalone source preview; see CHANGES.md.
"""The workspace tools, as plain functions of a `LumiCore`.

Every function returns a small dict a model can read: ids, titles and the fields asked for.
Failures raise `LumiError`. `registry.py` holds the names, descriptions and argument schemas.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from datetime import datetime, timedelta, timezone
from typing import Any

from .core import LumiCore, Params, is_uuid
from .errors import LumiError
from .schema import ObjectDef, Property, unknown_object, unknown_property, validate_values

RECORD_COLUMNS = "id,object_id,values,created_at,updated_at,archived_at"
ACTIVITY_COLUMNS = "created_at,actor_kind,actor_id,action,entity_type,record_id,source,payload"

DOCS_OBJECT = "docs"
TASKS_OBJECT = "tasks"
#: "Needs you" items, the original interface specification section 10. Never `inbox`.
REQUESTS_OBJECT = "requests"
REQUEST_KINDS = ("question", "approval")
#: First-class decisions, spec `spec-decision-object-v0`. A question with a recommendation.
DECISIONS_OBJECT = "decisions"

#: Same pairing as the admin app (`src/lib/archive-status.ts`, `src/lib/record-save.ts`).
_ARCHIVE_STATUS = {"agents": "retired", "instruction_blocks": "retired"}
_STATUS_BEFORE_ARCHIVE = "status_before_archive"

_BODY_KEYS = ("body", "body_md")
_SEARCHABLE_TYPES = ("text", "email", "select")
_SAFE_KEY = re.compile(r"^[A-Za-z0-9_]+$")
_SLUG = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
_CLIP = 200
_WRITE_ATTEMPTS = 3

Record = dict[str, Any]


# -- shared helpers ---------------------------------------------------------------------------


def _object(core: LumiCore, slug: str) -> ObjectDef:
    registry = core.registry()
    if slug not in registry.objects:
        registry = core.registry(refresh=True)
    obj = registry.objects.get(slug)
    if obj is None:
        raise unknown_object(registry, slug)
    return obj


def _checked(core: LumiCore, obj: ObjectDef, values: dict[str, Any]) -> ObjectDef:
    """Validate against the registry. An unknown name is retried once on a fresh registry."""
    try:
        validate_values(obj, values)
        return obj
    except LumiError as error:
        if error.code != "unknown_property":
            raise
    fresh = _object_by_id(core, obj.id, refresh=True)
    if fresh is None:
        raise unknown_object(core.registry(), obj.slug)
    validate_values(fresh, values)
    return fresh


def _object_by_id(core: LumiCore, object_id: str, *, refresh: bool = False) -> ObjectDef | None:
    return core.registry(refresh=refresh).by_id(object_id)


def _not_found(record_id: str) -> LumiError:
    return LumiError(
        "not_found",
        f"No record {record_id} in this workspace.",
        hint="Use records_search to find the record and its id.",
    )


def _fetch(core: LumiCore, record_id: str) -> Record | None:
    rows = core.select("workspace_records", [("id", f"eq.{record_id}"), ("select", RECORD_COLUMNS)])
    return rows[0] if rows else None


def _load(core: LumiCore, record_id: str) -> tuple[Record, ObjectDef]:
    if not is_uuid(record_id):
        raise LumiError("invalid_arguments", f"'{record_id}' is not a record id (a UUID).")
    row = _fetch(core, record_id)
    if row is None:
        raise _not_found(record_id)
    obj = _object_by_id(core, row["object_id"]) or _object_by_id(core, row["object_id"], refresh=True)
    if obj is None:
        # A record of another workspace, or of an archived object: not addressable from here.
        raise _not_found(record_id)
    return row, obj


def _values(row: Record) -> dict[str, Any]:
    values = row.get("values")
    return values if isinstance(values, dict) else {}


def _clip(value: Any) -> Any:
    if isinstance(value, str) and len(value) > _CLIP:
        return value[:_CLIP] + "…"
    return value


def _check_fields(obj: ObjectDef, fields: list[str] | None) -> list[str]:
    wanted = list(dict.fromkeys(fields or []))
    unknown = [slug for slug in wanted if slug not in obj.properties]
    if unknown:
        raise unknown_property(obj, unknown)
    return wanted


def _brief(obj: ObjectDef, row: Record, fields: list[str]) -> dict[str, Any]:
    values = _values(row)
    out: dict[str, Any] = {"id": row["id"], "title": obj.title_of(values)}
    for slug in fields:
        out[slug] = _clip(values.get(slug))
    if row.get("archived_at"):
        out["archived"] = True
    return out


def _receipt(obj: ObjectDef, row: Record) -> dict[str, Any]:
    return {
        "id": row["id"],
        "object": obj.slug,
        "title": obj.title_of(_values(row)),
        "updated_at": row.get("updated_at"),
    }


def _parse_instant(value: Any) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def _same_instant(left: Any, right: Any) -> bool:
    a, b = _parse_instant(left), _parse_instant(right)
    return a == b if a and b else left == right


def _next_stamp(loaded: Any) -> str:
    """A fresh `updated_at`, strictly after the one that was read.

    The guard below matches on `updated_at`, so the column has to move on every write. Where a
    trigger owns it, the trigger's value wins; where none does (self-host), this one stands.
    """
    now = datetime.now(timezone.utc)
    previous = _parse_instant(loaded)
    if previous and now <= previous:
        now = previous + timedelta(microseconds=1)
    return now.isoformat(timespec="microseconds")


def _guarded_write(
    core: LumiCore,
    row: Record,
    build: Callable[[Record], dict[str, Any] | None],
    *,
    pinned: bool,
) -> tuple[Record, dict[str, Any] | None]:
    """Write `build(row)` only if the row is still the one that was read.

    `where id = ? and updated_at = <read>`: zero rows means someone else saved first. The patch is
    then rebuilt on the fresh row and retried, unless the caller pinned a version (`pinned`).
    Zero rows while the version is still the one that was read is row-level security: an update
    this token may not make matches no row, it does not fail.
    """
    for attempt in range(_WRITE_ATTEMPTS):
        patch = build(row)
        if patch is None:
            return row, None
        saved = core.update(
            "workspace_records",
            [("id", f"eq.{row['id']}"), ("updated_at", f"eq.{row['updated_at']}")],
            {**patch, "updated_at": _next_stamp(row["updated_at"])},
            select=RECORD_COLUMNS,
        )
        if saved:
            return saved[0], patch
        fresh = _fetch(core, row["id"])
        if fresh is None:
            raise _not_found(row["id"])
        if _same_instant(fresh.get("updated_at"), row.get("updated_at")):
            raise LumiError(
                "forbidden",
                f"This token may read record {row['id']} but not change it. Nothing was written.",
                hint="The token's user needs a writing role (owner, admin or member) in this workspace.",
            )
        if pinned or attempt == _WRITE_ATTEMPTS - 1:
            raise _conflict(fresh)
        row = fresh
    raise _conflict(row)


def _conflict(current: Record) -> LumiError:
    return LumiError(
        "conflict",
        "The record changed since it was read. Nothing was overwritten.",
        hint="Read it again with record_get, then retry.",
        details={"updated_at": current.get("updated_at")},
    )


def _archive_status(obj: ObjectDef) -> str:
    return _ARCHIVE_STATUS.get(obj.slug, "archived")


def _create(core: LumiCore, obj: ObjectDef, values: dict[str, Any]) -> Record:
    values = {key: value for key, value in values.items() if value is not None}
    obj = _checked(core, obj, values)
    title_key = obj.title_key
    if title_key and not str(values.get(title_key) or "").strip():
        raise LumiError("invalid_value", f"A '{obj.slug}' record needs its title property '{title_key}'.")
    try:
        row = core.insert("workspace_records", {"object_id": obj.id, "values": values}, select=RECORD_COLUMNS)
    except LumiError as error:
        if error.code == "conflict" and values.get("slug"):
            raise LumiError(
                "conflict",
                f"A '{obj.slug}' record with slug '{values['slug']}' already exists. Nothing was created.",
                hint="Find it with records_search, or choose another slug.",
            ) from None
        raise
    core.notify_write({"action": "create", "object": obj.slug, "record_id": row["id"]})
    return row


def _update(
    core: LumiCore,
    row: Record,
    obj: ObjectDef,
    patch: dict[str, Any],
    *,
    expected_updated_at: str | None = None,
) -> dict[str, Any]:
    """Merge `patch` into the stored values. Keys that are not named keep their stored value."""
    if not patch:
        raise LumiError("invalid_arguments", "Nothing to update: give at least one property.")
    obj = _checked(core, obj, patch)
    if "status" in obj.properties and patch.get("status") == _archive_status(obj):
        raise LumiError(
            "invalid_value",
            f"Status '{patch['status']}' archives a '{obj.slug}' record. Nothing was written.",
            hint="Use record_archive: it sets the status and the archive date together.",
        )
    if expected_updated_at is not None and not _same_instant(expected_updated_at, row.get("updated_at")):
        raise _conflict(row)

    def build(current: Record) -> dict[str, Any] | None:
        if current.get("archived_at"):
            raise LumiError(
                "archived",
                f"Record {current['id']} is archived, so it was not changed.",
                hint="A human restores it in the app before it can be edited.",
            )
        merged = {**_values(current), **patch}
        return None if merged == _values(current) else {"values": merged}

    before = _values(row)
    saved, written = _guarded_write(core, row, build, pinned=expected_updated_at is not None)
    receipt = _receipt(obj, saved)
    if written is None:
        return {**receipt, "changed": [], "note": "The record already had these values."}
    if _values(saved) != written["values"]:
        # `private.gate_agent_record_write` returns the old row when it stores a proposal instead.
        return {
            **receipt,
            "applied": False,
            "note": "The workspace kept this change as a proposal for a human to review. The record is unchanged.",
        }
    after = _values(saved)
    receipt["changed"] = [key for key in patch if before.get(key) != after.get(key)]
    core.notify_write({"action": "update", "object": obj.slug, "record_id": saved["id"]})
    return receipt


# -- reading ----------------------------------------------------------------------------------


def workspace_info(core: LumiCore) -> dict[str, Any]:
    workspace = core.workspace()
    registry = core.registry()
    return {
        "workspace": {"id": workspace["id"], "slug": workspace["slug"], "name": workspace["name"]},
        "objects": list(registry.objects),
        "needs_you": REQUESTS_OBJECT in registry.objects,
        "has_decisions": DECISIONS_OBJECT in registry.objects,
        "acting": core.acting(),
    }


def _describe_property(core: LumiCore, prop: Property) -> dict[str, Any]:
    out: dict[str, Any] = {"slug": prop.slug, "name": prop.name, "type": prop.type}
    if prop.options:
        out["options"] = list(prop.options)
    if prop.relation_object_id:
        target = _object_by_id(core, prop.relation_object_id)
        if target:
            out["relation_to"] = target.slug
    return out


def objects_list(core: LumiCore, *, object: str | None = None) -> dict[str, Any]:
    registry = core.registry(refresh=True)
    chosen = [_object(core, object)] if object else list(registry.objects.values())
    listed = []
    for obj in chosen:
        records = core.count("workspace_records", [("object_id", f"eq.{obj.id}"), ("archived_at", "is.null")])
        entry: dict[str, Any] = {
            "slug": obj.slug,
            "name": obj.name,
            "title_property": obj.title_key,
            "records": records,
        }
        if object:
            entry["properties"] = [_describe_property(core, prop) for prop in obj.properties.values()]
        else:
            entry["properties"] = {prop.slug: prop.type for prop in obj.properties.values()}
        listed.append(entry)
    return {"objects": listed}


def _quote(value: str) -> str:
    """A PostgREST quoted value: reserved characters are safe inside double quotes."""
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _text_clause(obj: ObjectDef, text: str) -> str:
    keys = [obj.title_key] if obj.title_key else []
    keys += [prop.slug for prop in obj.properties.values() if prop.type in _SEARCHABLE_TYPES]
    keys = [key for key in dict.fromkeys(keys) if _SAFE_KEY.match(key)]
    if not keys:
        raise LumiError("invalid_arguments", f"Object '{obj.slug}' has no text property to search.")
    literal = text.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    pattern = _quote(f"*{literal}*")
    return "(" + ",".join(f"values->>{key}.ilike.{pattern}" for key in keys) + ")"


def _filter_text(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def _filter_params(obj: ObjectDef, filters: dict[str, Any] | None) -> list[tuple[str, str]]:
    if not filters:
        return []
    unknown = [slug for slug in filters if slug not in obj.properties]
    if unknown:
        raise unknown_property(obj, unknown)
    params: list[tuple[str, str]] = []
    for slug, wanted in filters.items():
        prop = obj.properties[slug]
        if not _SAFE_KEY.match(slug) or prop.type == "lookup":
            raise LumiError("invalid_arguments", f"Records cannot be filtered on '{slug}'.")
        if wanted is None:
            params.append((f"values->>{slug}", "is.null"))
        elif isinstance(wanted, (dict,)):
            raise LumiError("invalid_arguments", f"Filter '{slug}' must be a value or a list of values.")
        elif prop.type in ("multi_select", "relation"):
            items = wanted if isinstance(wanted, list) else [wanted]
            contains = f"values->{slug}.cs.{_quote(json.dumps([_filter_text(item) for item in items]))}"
            if prop.type == "relation" and len(items) == 1:
                # A relation is stored as one id or as a list of ids.
                single = f"values->>{slug}.eq.{_quote(_filter_text(items[0]))}"
                params.append(("or", f"({single},{contains})"))
            else:
                params.append(("or", f"({contains})"))
        elif isinstance(wanted, list):
            listed = ",".join(_quote(_filter_text(item)) for item in wanted)
            params.append((f"values->>{slug}", f"in.({listed})"))
        else:
            params.append((f"values->>{slug}", f"eq.{_filter_text(wanted)}"))
    return params


def records_search(
    core: LumiCore,
    *,
    object: str,
    text: str | None = None,
    filters: dict[str, Any] | None = None,
    fields: list[str] | None = None,
    limit: int = 20,
    include_archived: bool = False,
) -> dict[str, Any]:
    obj = _object(core, object)
    wanted = _check_fields(obj, fields)
    params: list[tuple[str, str]] = [("object_id", f"eq.{obj.id}"), ("select", RECORD_COLUMNS)]
    if not include_archived:
        params.append(("archived_at", "is.null"))
    params += _filter_params(obj, filters)
    if text and text.strip():
        params.append(("or", _text_clause(obj, text)))
    params += [("order", "updated_at.desc,id.asc"), ("limit", str(limit + 1))]
    rows = core.select("workspace_records", params)
    return {
        "object": obj.slug,
        "records": [_brief(obj, row, wanted) for row in rows[:limit]],
        "more": len(rows) > limit,
    }


def record_get(core: LumiCore, *, id: str, fields: list[str] | None = None) -> dict[str, Any]:
    row, obj = _load(core, id)
    values = _values(row)
    if fields is not None:
        values = {slug: values.get(slug) for slug in _check_fields(obj, fields)}
    out: dict[str, Any] = {
        "id": row["id"],
        "object": obj.slug,
        "title": obj.title_of(_values(row)),
        "values": values,
        "created_at": row.get("created_at"),
        "updated_at": row.get("updated_at"),
    }
    if row.get("archived_at"):
        out["archived_at"] = row["archived_at"]
    return out


def activity_recent(
    core: LumiCore,
    *,
    limit: int = 20,
    record_id: str | None = None,
    object: str | None = None,
) -> dict[str, Any]:
    params: list[tuple[str, str]] = [
        ("workspace_id", f"eq.{core.workspace()['id']}"),
        ("select", ACTIVITY_COLUMNS),
    ]
    if record_id is not None:
        if not is_uuid(record_id):
            raise LumiError("invalid_arguments", f"'{record_id}' is not a record id (a UUID).")
        params.append(("record_id", f"eq.{record_id}"))
    if object is not None:
        params.append(("entity_type", f"eq.{_object(core, object).slug}"))
    params += [("order", "created_at.desc"), ("limit", str(limit))]
    events = []
    for row in core.select("activity_events", params):
        payload = row.get("payload") if isinstance(row.get("payload"), dict) else {}
        event: dict[str, Any] = {
            "at": row.get("created_at"),
            "actor": f"{row.get('actor_kind')}:{row.get('actor_id')}",
            "action": row.get("action"),
            "object": row.get("entity_type"),
            "record_id": row.get("record_id"),
        }
        if payload.get("record_title"):
            event["title"] = _clip(payload["record_title"])
        if payload.get("values_keys"):
            event["changed"] = payload["values_keys"]
        if payload.get("archive"):
            event["archived"] = True
        if row.get("source"):
            event["source"] = row["source"]
        events.append(event)
    return {"events": events}


# -- writing ----------------------------------------------------------------------------------


def record_create(core: LumiCore, *, object: str, values: dict[str, Any]) -> dict[str, Any]:
    obj = _object(core, object)
    if not values:
        raise LumiError("invalid_arguments", "values is empty: give at least the title property.")
    return _receipt(obj, _create(core, obj, values))


def record_update(
    core: LumiCore,
    *,
    id: str,
    values: dict[str, Any],
    expected_updated_at: str | None = None,
) -> dict[str, Any]:
    row, obj = _load(core, id)
    return _update(core, row, obj, values, expected_updated_at=expected_updated_at)


def record_archive(core: LumiCore, *, id: str) -> dict[str, Any]:
    row, obj = _load(core, id)
    if row.get("archived_at"):
        return {**_receipt(obj, row), "archived_at": row["archived_at"], "note": "The record was already archived."}

    token = _archive_status(obj)
    status_property = obj.properties.get("status")

    def build(current: Record) -> dict[str, Any] | None:
        if current.get("archived_at"):
            return None
        patch: dict[str, Any] = {"archived_at": datetime.now(timezone.utc).isoformat(timespec="microseconds")}
        values = _values(current)
        previous = str(values.get("status") or "").strip()
        # Journal is archived by the date alone; agents always carry a status; any other object
        # pairs the status only when it has that property and the record has a status.
        pairs = obj.slug != "journal" and (obj.slug == "agents" or (status_property is not None and previous != ""))
        if pairs:
            if status_property is not None and status_property.options and token not in status_property.options:
                raise LumiError(
                    "invalid_value",
                    f"Can't archive a '{obj.slug}' record: \"{token}\" is not one of its status options.",
                    hint="Ask the human to add that option to the status property.",
                )
            paired = {**values, "status": token}
            if previous and previous != token:
                paired[_STATUS_BEFORE_ARCHIVE] = previous
            patch["values"] = paired
        return patch

    saved, written = _guarded_write(core, row, build, pinned=False)
    if written is not None and not saved.get("archived_at"):
        return {
            **_receipt(obj, saved),
            "applied": False,
            "note": "The workspace kept this change as a proposal for a human to review. The record is unchanged.",
        }
    if written is not None:
        core.notify_write({"action": "archive", "object": obj.slug, "record_id": saved["id"]})
    return {**_receipt(obj, saved), "archived_at": saved.get("archived_at")}


# -- docs -------------------------------------------------------------------------------------


def _body_key(obj: ObjectDef) -> str:
    for key in _BODY_KEYS:
        if key in obj.properties:
            return key
    raise LumiError("unknown_property", f"Object '{obj.slug}' has no 'body' property to hold markdown.")


def _find_doc(core: LumiCore, obj: ObjectDef, ref: str) -> Record | None:
    if is_uuid(ref):
        params: Params = [("id", f"eq.{ref}"), ("object_id", f"eq.{obj.id}"), ("select", RECORD_COLUMNS)]
    else:
        params = [
            ("object_id", f"eq.{obj.id}"),
            ("values->>slug", f"eq.{ref}"),
            ("archived_at", "is.null"),
            ("select", RECORD_COLUMNS),
            ("order", "updated_at.desc"),
            ("limit", "1"),
        ]
    rows = core.select("workspace_records", params)
    return rows[0] if rows else None


def _slugify(title: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:80].strip("-")


def doc_get(core: LumiCore, *, doc: str) -> dict[str, Any]:
    obj = _object(core, DOCS_OBJECT)
    row = _find_doc(core, obj, doc.strip())
    if row is None:
        raise LumiError(
            "not_found",
            f"No doc '{doc}' in this workspace.",
            hint="records_search on object 'docs' finds a doc by its title.",
        )
    values = _values(row)
    out: dict[str, Any] = {
        "id": row["id"],
        "slug": values.get("slug"),
        "title": obj.title_of(values),
        "status": values.get("status"),
        "body": next((values[key] for key in _BODY_KEYS if isinstance(values.get(key), str)), ""),
        "updated_at": row.get("updated_at"),
    }
    if row.get("archived_at"):
        out["archived_at"] = row["archived_at"]
    return out


def doc_put(
    core: LumiCore,
    *,
    body: str,
    doc: str | None = None,
    title: str | None = None,
    status: str | None = None,
) -> dict[str, Any]:
    obj = _object(core, DOCS_OBJECT)
    body_key = _body_key(obj)
    title_key = obj.title_key
    ref = (doc or "").strip()
    existing = _find_doc(core, obj, ref) if ref else None

    if existing is not None:
        patch: dict[str, Any] = {body_key: body}
        if title is not None and title_key:
            patch[title_key] = title
        if status is not None:
            patch["status"] = status
        result = _update(core, existing, obj, patch)
        return {**result, "slug": _values(existing).get("slug"), "created": False}

    if is_uuid(ref):
        raise _not_found(ref)
    if not (title or "").strip() or not title_key:
        raise LumiError(
            "invalid_arguments",
            f"No doc '{ref}' exists yet, and a new doc needs a title." if ref else "A new doc needs a title.",
        )
    values: dict[str, Any] = {title_key: title.strip(), body_key: body}
    if status is not None:
        values["status"] = status
    slug = ref or _slugify(title)
    if slug and "slug" in obj.properties:
        if not _SLUG.match(slug):
            raise LumiError(
                "invalid_value",
                f"'{slug}' is not a doc slug: use lowercase letters, digits and single hyphens.",
            )
        if not ref and _find_doc(core, obj, slug) is not None:
            raise LumiError(
                "conflict",
                f"A doc with slug '{slug}' already exists. Nothing was written.",
                hint=f"Pass doc='{slug}' to replace its body, or choose another title.",
            )
        values["slug"] = slug
    row = _create(core, obj, values)
    return {**_receipt(obj, row), "slug": _values(row).get("slug"), "created": True}


# -- tasks ------------------------------------------------------------------------------------


def _task_fields(obj: ObjectDef, *, title: str | None, status: str | None, body: str | None) -> dict[str, Any]:
    fields: dict[str, Any] = {}
    if title is not None:
        if not obj.title_key:
            raise LumiError("unknown_property", f"Object '{obj.slug}' has no title property.")
        fields[obj.title_key] = title
    if status is not None:
        fields["status"] = status
    if body is not None:
        fields["body"] = body
    return fields


def task_create(
    core: LumiCore,
    *,
    title: str,
    status: str | None = None,
    body: str | None = None,
    values: dict[str, Any] | None = None,
) -> dict[str, Any]:
    obj = _object(core, TASKS_OBJECT)
    merged = {**(values or {}), **_task_fields(obj, title=title, status=status, body=body)}
    row = _create(core, obj, merged)
    return {**_receipt(obj, row), "status": _values(row).get("status")}


def task_update(
    core: LumiCore,
    *,
    id: str,
    title: str | None = None,
    status: str | None = None,
    body: str | None = None,
    values: dict[str, Any] | None = None,
) -> dict[str, Any]:
    row, obj = _load(core, id)
    if obj.slug != TASKS_OBJECT:
        raise LumiError(
            "wrong_object",
            f"Record {id} is a '{obj.slug}' record, not a task. Nothing was written.",
            hint="Use record_update for it.",
        )
    patch = {**(values or {}), **_task_fields(obj, title=title, status=status, body=body)}
    return _update(core, row, obj, patch)


# -- needs you --------------------------------------------------------------------------------


def ask_human(
    core: LumiCore,
    *,
    question: str,
    kind: str = "question",
    choices: list[str] | None = None,
    detail: str | None = None,
    about: str | None = None,
) -> dict[str, Any]:
    if not core.agent_id:
        raise LumiError(
            "agent_id_required",
            "The question was not sent: this tool does not know which agent is asking.",
            hint="Set the agent id where the tools are configured (LUMI_AGENT_ID for the MCP server).",
        )
    registry = core.registry()
    if REQUESTS_OBJECT not in registry.objects:
        registry = core.registry(refresh=True)
    obj = registry.objects.get(REQUESTS_OBJECT)
    if obj is None:
        raise LumiError(
            "needs_you_unavailable",
            f"This workspace has no '{REQUESTS_OBJECT}' object, so the question was not sent. Nothing was created.",
            hint="The workspace owner adds that object (the original interface specification section 10). Tell the human in chat instead.",
        )
    values: dict[str, Any] = {
        "title": question.strip(),
        "kind": kind,
        "status": "open",
        "asked_by": core.agent_id,
    }
    if detail is not None and detail.strip():
        values["detail"] = detail
    if choices:
        cleaned = [choice.strip() for choice in choices]
        if any(not choice or "\n" in choice for choice in cleaned):
            raise LumiError("invalid_value", "Each choice is one non-empty line.")
        values["choices"] = "\n".join(cleaned)
    if about is not None:
        _load(core, about)
        values["about"] = about
    row = _create(core, obj, values)
    return {
        "id": row["id"],
        "status": "open",
        "title": values["title"],
        "asked_by": core.agent_id,
        "next": "record_get with this id: when status is 'answered', the reply is in values.answer.",
    }


def ask_decision(
    core: LumiCore,
    *,
    question: str,
    recommendation: str,
    choices: list[str] | None = None,
    owner: str | None = None,
    deadline: str | None = None,
    detail: str | None = None,
    about: str | None = None,
) -> dict[str, Any]:
    """A decision is a first-class record: question, recommendation, owner, answer and reason.

    `ask_human` stays for pure questions and approvals; this one is for a choice the agent
    can recommend, so the human answers it in one click from `Needs you` (spec-decision-object-v0).
    """
    if not core.agent_id:
        raise LumiError(
            "agent_id_required",
            "The decision was not sent: this tool does not know which agent is asking.",
            hint="Set the agent id where the tools are configured (LUMI_AGENT_ID for the MCP server).",
        )
    registry = core.registry()
    if DECISIONS_OBJECT not in registry.objects:
        registry = core.registry(refresh=True)
    obj = registry.objects.get(DECISIONS_OBJECT)
    if obj is None:
        raise LumiError(
            "decisions_unavailable",
            f"This workspace has no '{DECISIONS_OBJECT}' object, so the decision was not sent. Nothing was created.",
            hint="The workspace owner adds that object (spec-decision-object-v0). Ask in chat instead.",
        )
    title = question.strip()
    if not title or "\n" in title:
        raise LumiError("invalid_value", "`question` is one line.")
    why = recommendation.strip()
    if not why or "\n" in why:
        raise LumiError("invalid_value", "`recommendation` is one line.")
    values: dict[str, Any] = {
        "question": title,
        "recommendation": why,
        "status": "open",
        "asked_by": core.agent_id,
    }
    if choices:
        cleaned = [choice.strip() for choice in choices]
        if any(not choice or "\n" in choice for choice in cleaned):
            raise LumiError("invalid_value", "Each choice is one non-empty line.")
        values["choices"] = "\n".join(cleaned)
    if owner is not None and owner.strip():
        values["owner"] = owner.strip()
    if deadline is not None and deadline.strip():
        values["deadline"] = deadline.strip()
    if detail is not None and detail.strip():
        values["detail"] = detail
    if about is not None:
        _load(core, about)
        values["about"] = about
    row = _create(core, obj, values)
    return {
        "id": row["id"],
        "status": "open",
        "question": title,
        "recommendation": why,
        "asked_by": core.agent_id,
        "next": "record_get with this id: when status is 'answered', the reply is in values.answer.",
    }
