"""An in-memory PostgREST for tests: a real HTTP server on loopback, no database.

It speaks the part of PostgREST the tools use (select, insert, update, the filters they send) and
mirrors what the self-host schema does around a write, as observed on Postgres 16 + PostgREST
built from `deploy/selfhost/schema`:

- rows are visible only to a member of their workspace (row-level security); a guest sees the
  records they are a party on, and an update of a row the user may read but not write matches no
  row instead of failing;
- every insert or update of a record adds an `activity_events` row whose actor is the JWT subject,
  kind `human`; without a subject it is `system` / `al1`;
- `source` is `ui` only for a signed-in request with `x-lumi-source: ui`, otherwise `sql`;
- nothing moves `updated_at` on update unless the request sets it (`bump_updated_at=True` plays
  a schema where a trigger owns the column).

DELETE is answered 405 and recorded, so a test can assert that no tool ever sends one.
"""

from __future__ import annotations

import base64
import copy
import json
import re
import threading
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import parse_qsl, urlsplit

Row = dict[str, Any]

TABLES = (
    "workspaces",
    "workspace_members",
    "workspace_objects",
    "workspace_properties",
    "workspace_records",
    "activity_events",
    "record_proposals",
)
_RECORD_WRITABLE = {"object_id", "values", "archived_at", "updated_at", "created_at", "id"}
_RESERVED = {"select", "order", "limit", "offset"}


@dataclass
class RecordedRequest:
    method: str
    table: str
    query: list[tuple[str, str]]
    headers: dict[str, str]
    body: Any = None

    @property
    def is_write(self) -> bool:
        return self.method in ("POST", "PATCH", "PUT", "DELETE")


@dataclass
class _Reply:
    status: int
    body: Any = None
    headers: dict[str, str] = field(default_factory=dict)


class _Refused(Exception):
    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.reply = _Reply(status, {"code": code, "details": None, "hint": None, "message": message})


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _stamp(moment: datetime) -> str:
    return moment.isoformat(timespec="microseconds")


def _instant(value: Any) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def _claims(token: str) -> dict[str, Any] | None:
    parts = token.split(".")
    if len(parts) != 3:
        return None
    try:
        claims = json.loads(base64.urlsafe_b64decode(parts[1] + "=" * (-len(parts[1]) % 4)))
    except (ValueError, UnicodeDecodeError):
        return None
    return claims if isinstance(claims, dict) else None


# -- PostgREST filter grammar (the subset the tools send) ----------------------------------------


def _split_top(text: str) -> list[str]:
    """Split on commas that are outside quotes and parentheses."""
    parts, depth, quoted, current, index = [], 0, False, [], 0
    while index < len(text):
        char = text[index]
        if quoted:
            current.append(char)
            if char == "\\" and index + 1 < len(text):
                current.append(text[index + 1])
                index += 1
            elif char == '"':
                quoted = False
        elif char == '"':
            quoted = True
            current.append(char)
        elif char in "([{":
            depth += 1
            current.append(char)
        elif char in ")]}":
            depth -= 1
            current.append(char)
        elif char == "," and depth == 0:
            parts.append("".join(current))
            current = []
        else:
            current.append(char)
        index += 1
    parts.append("".join(current))
    return parts


def _unquote(text: str) -> str:
    if len(text) >= 2 and text[0] == '"' and text[-1] == '"':
        return re.sub(r"\\(.)", r"\1", text[1:-1])
    return text


def _column_value(row: Row, column: str) -> Any:
    if "->>" in column:
        base, key = column.split("->>", 1)
        value = (row.get(base) or {}).get(key) if isinstance(row.get(base), dict) else None
        if value is None:
            return None
        if isinstance(value, bool):
            return "true" if value else "false"
        return value if isinstance(value, str) else json.dumps(value)
    if "->" in column:
        base, key = column.split("->", 1)
        return (row.get(base) or {}).get(key) if isinstance(row.get(base), dict) else None
    if column not in row:
        raise _Refused(400, "42703", f"column {column} does not exist")
    return row[column]


def _like(pattern: str, value: str, *, ignore_case: bool) -> bool:
    regex, index = [], 0
    pattern = pattern.replace("*", "%")
    while index < len(pattern):
        char = pattern[index]
        if char == "\\" and index + 1 < len(pattern):
            regex.append(re.escape(pattern[index + 1]))
            index += 1
        elif char == "%":
            regex.append(".*")
        elif char == "_":
            regex.append(".")
        else:
            regex.append(re.escape(char))
        index += 1
    flags = re.DOTALL | (re.IGNORECASE if ignore_case else 0)
    return re.fullmatch("".join(regex), value, flags) is not None


def _text(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    return value if isinstance(value, str) else json.dumps(value)


def _equal(actual: Any, wanted: str) -> bool:
    if actual is None:
        return False
    a, b = _instant(actual), _instant(wanted)
    if a is not None and b is not None and a.tzinfo and b.tzinfo:
        return a == b
    return _text(actual) == wanted


def _contains(actual: Any, wanted: Any) -> bool:
    """jsonb `@>` for the shapes the tools use: array in array, scalar in array."""
    if isinstance(wanted, list):
        return isinstance(actual, list) and all(item in actual for item in wanted)
    if isinstance(actual, list):
        return wanted in actual
    return actual == wanted


def _matches(row: Row, column: str, expression: str) -> bool:
    operator, _, operand = expression.partition(".")
    actual = _column_value(row, column)
    if operator == "eq":
        return _equal(actual, _unquote(operand))
    if operator == "neq":
        return actual is not None and not _equal(actual, _unquote(operand))
    if operator == "is":
        if operand == "null":
            return actual is None
        return actual is (operand == "true")
    if operator == "in":
        return any(_equal(actual, _unquote(item)) for item in _split_top(operand[1:-1]))
    if operator in ("ilike", "like"):
        return actual is not None and _like(_unquote(operand), _text(actual), ignore_case=operator == "ilike")
    if operator == "cs":
        return _contains(actual, json.loads(_unquote(operand)))
    raise _Refused(400, "PGRST100", f"fake postgrest does not implement operator '{operator}'")


def _matches_or(row: Row, clause: str) -> bool:
    if not (clause.startswith("(") and clause.endswith(")")):
        raise _Refused(400, "PGRST100", "or expects a parenthesised list")
    for term in _split_top(clause[1:-1]):
        column, _, expression = term.partition(".")
        if _matches(row, column, expression):
            return True
    return False


def _apply_filters(rows: list[Row], query: list[tuple[str, str]]) -> list[Row]:
    kept = rows
    for key, value in query:
        if key in _RESERVED:
            continue
        if key == "or":
            kept = [row for row in kept if _matches_or(row, value)]
        else:
            kept = [row for row in kept if _matches(row, key, value)]
    return kept


def _apply_order(rows: list[Row], order: str | None) -> list[Row]:
    if not order:
        return rows
    ordered = list(rows)
    for term in reversed(order.split(",")):
        column, *modifiers = term.split(".")
        descending = "desc" in modifiers
        nulls_last = "nullslast" in modifiers or (not descending and "nullsfirst" not in modifiers)

        def key(row: Row, column: str = column) -> Any:
            return _instant(row[column]) or row[column]

        present = sorted((row for row in ordered if row.get(column) is not None), key=key, reverse=descending)
        missing = [row for row in ordered if row.get(column) is None]
        ordered = present + missing if nulls_last else missing + present
    return ordered


def _project(row: Row, select: str | None) -> Row:
    if not select or select == "*":
        return copy.deepcopy(row)
    return {column: copy.deepcopy(row.get(column)) for column in select.split(",")}


# -- the server ---------------------------------------------------------------------------------


class FakePostgrest:
    def __init__(self, *, bump_updated_at: bool = False) -> None:
        self.tables: dict[str, list[Row]] = {name: [] for name in TABLES}
        self.requests: list[RecordedRequest] = []
        self.bump_updated_at = bump_updated_at
        #: When set, writes are treated as Postgres treats an agent session (`lumi.actor_kind=agent`,
        #: this actor id, no JWT subject) while row visibility still follows the token. PostgREST
        #: cannot produce that today; it exists to test how a gated write is reported.
        self.agent_session: str | None = None
        #: (record id, user id): a guest reads the records they are a party on, with their object.
        self.parties: set[tuple[str, str]] = set()
        self._lock = threading.RLock()
        self._server: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None

    # lifecycle

    def start(self) -> str:
        fake = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"
            # Headers and body go out as two writes; without this each reply waits ~40 ms on Nagle.
            disable_nagle_algorithm = True

            def log_message(self, *args: Any) -> None:
                return

            def _serve(self) -> None:
                length = int(self.headers.get("content-length") or 0)
                raw = self.rfile.read(length) if length else b""
                reply = fake._handle(self.command, self.path, dict(self.headers.items()), raw)
                payload = b"" if reply.body is None else json.dumps(reply.body).encode()
                self.send_response(reply.status)
                self.send_header("content-type", "application/json; charset=utf-8")
                self.send_header("content-length", str(len(payload)))
                for name, value in reply.headers.items():
                    self.send_header(name, value)
                self.end_headers()
                if self.command != "HEAD":
                    self.wfile.write(payload)

            do_GET = do_HEAD = do_POST = do_PATCH = do_DELETE = do_PUT = _serve

        self._server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        # A short poll keeps stop() fast: shutdown() waits for the next poll.
        self._thread = threading.Thread(target=self._server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True)
        self._thread.start()
        return self.base_url

    @property
    def base_url(self) -> str:
        assert self._server is not None, "start() the fake first"
        return f"http://127.0.0.1:{self._server.server_address[1]}"

    def stop(self) -> None:
        if self._server is not None:
            self._server.shutdown()
            self._server.server_close()
            self._server = None

    def __enter__(self) -> FakePostgrest:
        self.start()
        return self

    def __exit__(self, *exc: object) -> None:
        self.stop()

    # seeding and inspection

    def seed_workspace(self, *, slug: str, name: str, owner_id: str, objects: list[dict[str, Any]]) -> dict[str, Any]:
        """Create a workspace with its objects and properties. Returns their ids."""
        with self._lock:
            workspace_id = str(uuid.uuid4())
            self.tables["workspaces"].append(
                {"id": workspace_id, "owner_id": owner_id, "name": name, "slug": slug, "created_at": _stamp(_now())}
            )
            self.tables["workspace_members"].append(
                {"id": str(uuid.uuid4()), "workspace_id": workspace_id, "user_id": owner_id, "role": "owner"}
            )
            object_ids: dict[str, str] = {}
            for spec in objects:
                object_ids[spec["slug"]] = str(uuid.uuid4())
            for spec in objects:
                self.tables["workspace_objects"].append(
                    {
                        "id": object_ids[spec["slug"]],
                        "workspace_id": workspace_id,
                        "slug": spec["slug"],
                        "name": spec["name"],
                        "primary_property": spec.get("primary"),
                        "proposal_gate": bool(spec.get("proposal_gate")),
                        "archived_at": None,
                        "created_at": _stamp(_now()),
                    }
                )
                for position, prop in enumerate(spec["properties"]):
                    self.tables["workspace_properties"].append(
                        {
                            "id": str(uuid.uuid4()),
                            "object_id": object_ids[spec["slug"]],
                            "slug": prop["slug"],
                            "name": prop["name"],
                            "type": prop["type"],
                            "options": prop.get("options"),
                            "relation_object_id": object_ids.get(prop.get("relation", "")),
                            "position": position,
                            "archived_at": None,
                        }
                    )
            return {"workspace_id": workspace_id, "objects": object_ids}

    def add_member(self, workspace_id: str, user_id: str, role: str = "member") -> None:
        with self._lock:
            self.tables["workspace_members"].append(
                {"id": str(uuid.uuid4()), "workspace_id": workspace_id, "user_id": user_id, "role": role}
            )

    def add_party(self, record_id: str, user_id: str) -> None:
        with self._lock:
            self.parties.add((record_id, user_id))

    def record(self, record_id: str) -> Row | None:
        with self._lock:
            return next((copy.deepcopy(r) for r in self.tables["workspace_records"] if r["id"] == record_id), None)

    def activity(self, record_id: str) -> list[Row]:
        with self._lock:
            return [copy.deepcopy(e) for e in self.tables["activity_events"] if e["record_id"] == record_id]

    def writes(self) -> list[RecordedRequest]:
        return [request for request in self.requests if request.is_write]

    # request handling

    def _handle(self, method: str, target: str, headers: dict[str, str], raw: bytes) -> _Reply:
        url = urlsplit(target)
        table = url.path.strip("/")
        query = parse_qsl(url.query, keep_blank_values=True)
        lowered = {name.lower(): value for name, value in headers.items()}
        body = json.loads(raw) if raw else None
        with self._lock:
            self.requests.append(RecordedRequest(method, table, query, lowered, body))
            try:
                return self._dispatch(method, table, query, lowered, body)
            except _Refused as refused:
                return refused.reply

    def _subject(self, headers: dict[str, str]) -> str | None:
        authorization = headers.get("authorization", "")
        if not authorization:
            return None
        claims = _claims(authorization.removeprefix("Bearer ").strip())
        if claims is None:
            raise _Refused(401, "PGRST301", "JWSError (CompactDecodeError Invalid number of parts)")
        if isinstance(claims.get("exp"), (int, float)) and claims["exp"] < time.time():
            raise _Refused(401, "PGRST303", "JWT expired")
        return claims.get("sub") if claims.get("role") == "authenticated" else None

    def _visible_workspaces(self, subject: str | None, *, guests: bool = False) -> set[str]:
        """Workspaces the subject works in. A guest sees the workspace row and, inside it, only the
        records they are a party on, with those records' objects and properties (`add_party`)."""
        if subject is None:
            return set()
        roles = ("owner", "admin", "member", "guest") if guests else ("owner", "admin", "member")
        return {
            m["workspace_id"] for m in self.tables["workspace_members"] if m["user_id"] == subject and m["role"] in roles
        }

    def _visible(self, table: str, subject: str | None) -> list[Row]:
        workspaces = self._visible_workspaces(subject)
        objects = {o["id"] for o in self.tables["workspace_objects"] if o["workspace_id"] in workspaces}
        party_records = {record_id for record_id, user_id in self.parties if user_id == subject}
        party_objects = {r["object_id"] for r in self.tables["workspace_records"] if r["id"] in party_records}
        rows = self.tables[table]
        if table == "workspaces":
            return [r for r in rows if r["id"] in self._visible_workspaces(subject, guests=True)]
        if table == "workspace_objects":
            return [r for r in rows if r["workspace_id"] in workspaces or r["id"] in party_objects]
        if table in ("workspace_members", "activity_events", "record_proposals"):
            return [r for r in rows if r["workspace_id"] in workspaces]
        if table == "workspace_records":
            return [r for r in rows if r["object_id"] in objects or r["id"] in party_records]
        return [r for r in rows if r["object_id"] in objects or r["object_id"] in party_objects]

    def _dispatch(self, method: str, table: str, query: list[tuple[str, str]], headers: dict[str, str], body: Any) -> _Reply:
        if table not in self.tables:
            raise _Refused(404, "PGRST205", f"Could not find the table 'public.{table}' in the schema cache")
        subject = self._subject(headers)
        params = dict(query)
        prefer = headers.get("prefer", "")
        if method in ("GET", "HEAD"):
            return self._read(table, subject, query, params, prefer)
        if method == "POST":
            return self._insert(table, subject, params, headers, body)
        if method == "PATCH":
            return self._update(table, subject, query, params, headers, body)
        return _Reply(405, {"code": "FAKE405", "message": f"{method} is not allowed: records are archived, never deleted"})

    def _read(self, table: str, subject: str | None, query: list[tuple[str, str]], params: dict[str, str], prefer: str) -> _Reply:
        rows = _apply_order(_apply_filters(self._visible(table, subject), query), params.get("order"))
        total = len(rows)
        offset = int(params.get("offset", 0))
        limit = int(params["limit"]) if "limit" in params else None
        page = rows[offset : offset + limit if limit is not None else None]
        headers = {}
        span = f"{offset}-{offset + len(page) - 1}" if page else "*"
        headers["content-range"] = f"{span}/{total if 'count=exact' in prefer else '*'}"
        return _Reply(200, [_project(row, params.get("select")) for row in page], headers)

    def _object_for_write(self, object_id: Any, subject: str | None) -> Row:
        workspaces = self._visible_workspaces(subject)
        for obj in self.tables["workspace_objects"]:
            if obj["id"] == object_id and obj["workspace_id"] in workspaces:
                return obj
        raise _Refused(403, "42501", 'new row violates row-level security policy for table "workspace_records"')

    def _check_slug(self, row: Row) -> None:
        slug = (row.get("values") or {}).get("slug")
        if not slug or row.get("archived_at"):
            return
        for other in self.tables["workspace_records"]:
            if (
                other["id"] != row["id"]
                and other["object_id"] == row["object_id"]
                and not other.get("archived_at")
                and (other.get("values") or {}).get("slug") == slug
            ):
                raise _Refused(
                    409,
                    "23505",
                    'duplicate key value violates unique constraint "workspace_records_object_id_slug_active_uidx"',
                )

    def _insert(self, table: str, subject: str | None, params: dict[str, str], headers: dict[str, str], body: Any) -> _Reply:
        if table != "workspace_records" or not isinstance(body, dict):
            raise _Refused(403, "42501", f"fake postgrest only accepts inserts into workspace_records, not {table}")
        obj = self._object_for_write(body.get("object_id"), subject)
        now = _stamp(_now())
        row: Row = {
            "id": str(uuid.uuid4()),
            "object_id": obj["id"],
            "values": copy.deepcopy(body.get("values") or {}),
            "created_at": now,
            "updated_at": now,
            "archived_at": None,
        }
        self._check_slug(row)
        self.tables["workspace_records"].append(row)
        self._log(obj, row, "create", {"keys": ["id", "values", "object_id", "archived_at"]}, subject, headers)
        return _Reply(201, [_project(row, params.get("select"))])

    def _update(
        self, table: str, subject: str | None, query: list[tuple[str, str]], params: dict[str, str], headers: dict[str, str], body: Any
    ) -> _Reply:
        if table != "workspace_records" or not isinstance(body, dict):
            raise _Refused(403, "42501", f"fake postgrest only accepts updates of workspace_records, not {table}")
        unknown = set(body) - _RECORD_WRITABLE
        if unknown:
            raise _Refused(400, "PGRST204", f"Could not find the '{sorted(unknown)[0]}' column of 'workspace_records'")
        touched = []
        writable = self._visible_workspaces(subject)
        for row in _apply_filters(self._visible(table, subject), query):
            obj = next(o for o in self.tables["workspace_objects"] if o["id"] == row["object_id"])
            if obj["workspace_id"] not in writable:
                # The update policy's USING clause: a row this user may read but not change is not
                # matched, and the request answers 200 with no row.
                continue
            values_change = "values" in body and body["values"] != row["values"]
            if values_change and self.agent_session and obj["proposal_gate"]:
                # private.gate_agent_record_write: keep the patch as a proposal, return the old row.
                self.tables["record_proposals"].append(
                    {
                        "id": str(uuid.uuid4()),
                        "record_id": row["id"],
                        "object_slug": obj["slug"],
                        "workspace_id": obj["workspace_id"],
                        "status": "proposed",
                        "patch": copy.deepcopy(body["values"]),
                        "origin": "agent",
                        "actor_id": self.agent_session,
                    }
                )
                touched.append(row)
                continue
            before = copy.deepcopy(row)
            candidate = {**row, **copy.deepcopy(body)}
            self._check_slug(candidate)
            row.update(copy.deepcopy(body))
            if self.bump_updated_at:
                previous = _instant(before["updated_at"]) or _now()
                row["updated_at"] = _stamp(max(_now(), previous + timedelta(microseconds=1)))
            changed = [c for c in ("values", "archived_at", "object_id") if row.get(c) != before.get(c)]
            if changed:
                old, new = before.get("values") or {}, row.get("values") or {}
                keys = sorted(k for k in {*old, *new} if old.get(k) != new.get(k))
                payload: Row = {"changed": changed}
                if keys:
                    payload["values_keys"] = keys
                    payload["values_diff"] = {k: {"from": _text(old.get(k, "")), "to": _text(new.get(k, ""))} for k in keys}
                if row.get("archived_at") and not before.get("archived_at"):
                    payload["archive"] = True
                self._log(obj, row, "update", payload, subject, headers)
            touched.append(row)
        return _Reply(200, [_project(row, params.get("select")) for row in touched])

    def _log(self, obj: Row, row: Row, action: str, payload: Row, subject: str | None, headers: dict[str, str]) -> None:
        if self.agent_session:
            subject = None
            actor_kind, actor_id = "agent", self.agent_session
        elif subject is not None:
            actor_kind, actor_id = "human", subject
        else:
            actor_kind, actor_id = "system", "al1"
        title = (row.get("values") or {}).get(obj.get("primary_property") or "")
        if isinstance(title, str) and title.strip():
            payload = {**payload, "record_title": title.strip()[:500]}
        workspace = next(w for w in self.tables["workspaces"] if w["id"] == obj["workspace_id"])
        self.tables["activity_events"].append(
            {
                "id": str(uuid.uuid4()),
                "user_id": workspace["owner_id"],
                "workspace_id": obj["workspace_id"],
                "actor_kind": actor_kind,
                "actor_id": actor_id,
                "action": action,
                "entity_type": obj["slug"],
                "entity_slug": (row.get("values") or {}).get("slug"),
                "payload": payload,
                "created_at": _stamp(_now()),
                "record_id": row["id"],
                # public.lumi_stamp_activity_source honours only `ui`, and only for a signed-in request.
                "source": "ui" if subject is not None and headers.get("x-lumi-source", "").lower() == "ui" else "sql",
                "origin": actor_kind,
                "session_kind": None,
            }
        )
