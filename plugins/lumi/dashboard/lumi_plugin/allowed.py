"""The allowed list of ``POST /core``: what ``contracts/core-api.md`` documents and nothing else.

The contract file is not on the gateway host (the installer copies ``plugins/lumi`` only), so
its content is written down here as data: methods, tables with their columns, RPC functions
with their arguments, request headers with their values. ``tests/test_allowed_contract.py``
reads the contract file and fails when this data and the file disagree.

``check_envelope`` is pure: it takes the JSON document the desktop half posted and returns the
request to send, or raises ``Refused`` with a sentence that says what was refused. Nothing is
sent before it returns.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

#: Where the allowed list comes from. Named in every refusal so a reader knows where to look.
CONTRACT = "contracts/core-api.md"

READ = "GET"
INSERT = "POST"
UPDATE = "PATCH"
CALL = "POST"


@dataclass(frozen=True)
class Table:
    """One table of the contract: the methods it documents and its exact column list."""

    methods: tuple[str, ...]
    columns: tuple[str, ...]
    #: Columns a POST body may set, and columns a PATCH body may set.
    insert: tuple[str, ...] = ()
    update: tuple[str, ...] = ()
    #: True when filters and sorts may reach into the json column: ``values->>key``.
    values_paths: bool = False


#: "Tables" in the contract: the heading says read or write, the first line is the column list.
TABLES: dict[str, Table] = {
    "workspaces": Table((READ,), ("id", "owner_id", "name", "slug", "created_at")),
    "workspace_objects": Table(
        (READ,),
        ("id", "workspace_id", "slug", "name", "primary_property", "created_at", "proposal_gate", "archived_at"),
    ),
    "workspace_properties": Table(
        (READ,),
        ("id", "object_id", "slug", "name", "type", "options", "relation_object_id", "position", "archived_at"),
    ),
    "workspace_records": Table(
        (READ, INSERT, UPDATE),
        ("id", "object_id", "values", "created_at", "updated_at", "archived_at"),
        insert=("object_id", "values"),
        update=("values", "archived_at", "updated_at"),
        values_paths=True,
    ),
    "activity_events": Table(
        (READ,),
        (
            "id", "user_id", "workspace_id", "actor_kind", "actor_id", "action", "entity_type", "entity_slug",
            "payload", "created_at", "record_id", "source", "origin", "session_kind",
        ),
    ),
}

#: "RPC functions" in the contract: called by POST with a JSON object of these arguments.
RPC_FUNCTIONS: dict[str, tuple[str, ...]] = {
    "lumi_workspace_role": ("p_workspace_id",),
    "lumi_can_manage": ("p_workspace_id",),
}
RPC_PREFIX = "rpc/"

#: "Headers the client sends" in the contract: (header, where, value), row for row.
#: ``authorization`` is in that table too: the backend adds its own and drops the envelope's.
EVERY_REQUEST = "every request"
WITH_A_BODY = "requests with a body"
WRITES = "writes"
EVERY_WRITE = "every write"
LIST_QUERIES = "list queries"
REQUEST_HEADERS: tuple[tuple[str, str, str], ...] = (
    ("accept", EVERY_REQUEST, "application/json"),
    ("content-type", WITH_A_BODY, "application/json"),
    ("prefer", WRITES, "return=representation"),
    ("prefer", LIST_QUERIES, "count=exact"),
    ("range", LIST_QUERIES, "<from>-<to>"),
    ("x-lumi-source", EVERY_WRITE, "ui"),
)
DROPPED_HEADERS = ("authorization",)
HEADER_NAMES = tuple(sorted({name for name, _where, _value in REQUEST_HEADERS}))
_RANGE_VALUE = "<from>-<to>"

#: "Query grammar used" in the contract.
FILTER_OPERATORS = ("eq", "is", "in", "ilike", "gte", "lt")
QUERY_KEYWORDS = ("select", "order", "limit", "or")
#: The one operator the record search uses inside ``or=(…)``.
SEARCH_OPERATOR = "ilike"

METHODS = tuple(sorted({method for table in TABLES.values() for method in table.methods} | {CALL}))

ENVELOPE_FIELDS = ("method", "path", "query", "body", "headers")

_RANGE_RE = re.compile(r"^\d{1,12}-\d{1,12}$")
_LIMIT_RE = re.compile(r"^\d{1,6}$")
_VALUES_PATH_RE = re.compile(r"^values->>[A-Za-z0-9_]+$")
_ORDER_DIRECTIONS = ("asc", "desc")
_ORDER_NULLS = ("nullsfirst", "nullslast")
_UUID = r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}"
_UUID_RE = re.compile(f"^{_UUID}$")
_UUID_FILTER_RE = re.compile(f"^eq\\.{_UUID}$")
_SEARCH_TERM_RE = re.compile(r'^values->>[A-Za-z0-9_]+\.ilike\."[^"\\]*"$')


class Refused(Exception):
    """The request is outside the allowed list. ``str()`` is the sentence shown to the person."""


class Malformed(Refused):
    """The posted document is not a request envelope at all."""


@dataclass(frozen=True)
class CoreRequest:
    """A request that passed the allowed list, ready to be sent to the core."""

    method: str
    path: str
    query: tuple[tuple[str, str], ...] = ()
    body: Any = None
    has_body: bool = False
    headers: dict[str, str] = field(default_factory=dict)
    #: The table a write goes to, when this request is one.
    write_table: str | None = None


def _refuse(what: str) -> Refused:
    return Refused(f"Refused: {what}. Only the requests documented in {CONTRACT} are forwarded.")


def _plain_name(text: str) -> str:
    """A short, printable rendering of something the caller sent, for the refusal sentence."""
    shown = "".join(ch if ch.isprintable() else "?" for ch in text[:80])
    return f"'{shown}{'…' if len(text) > 80 else ''}'"


def _check_path(path: Any) -> tuple[Table | None, str | None]:
    """The table or the RPC function a path names. Only an exact, documented name passes."""
    if not isinstance(path, str) or not path:
        raise Malformed("Refused: the request has no path.")
    if "://" in path or path.startswith("//"):
        raise _refuse(
            f"the path {_plain_name(path)} is a full URL, and this route only takes a table or "
            "rpc name under the API root"
        )
    if ".." in path.split("/") or path.startswith("/") or "\\" in path:
        raise _refuse(
            f"the path {_plain_name(path)} leaves the API root: a path is a table or rpc name, with "
            "no leading slash and no '..'"
        )
    if any(ch in path for ch in "?#%") or any(ch.isspace() or not ch.isprintable() for ch in path):
        raise _refuse(f"the path {_plain_name(path)} is not a plain table or rpc name")
    if path.startswith(RPC_PREFIX):
        function = path[len(RPC_PREFIX):]
        if function not in RPC_FUNCTIONS:
            raise _refuse(f"the function {_plain_name(function)} is not one the contract documents")
        return None, function
    table = TABLES.get(path)
    if table is None:
        raise _refuse(f"the table {_plain_name(path)} is not one the contract documents")
    return table, None


def _header_places(method: str, is_table: bool) -> tuple[str, ...]:
    """The 'where' cells of the contract's header table that apply to this kind of request."""
    if not is_table:
        return (EVERY_REQUEST, WITH_A_BODY)
    if method == READ:
        return (EVERY_REQUEST, WITH_A_BODY, LIST_QUERIES)
    return (EVERY_REQUEST, WITH_A_BODY, WRITES, EVERY_WRITE)


def _check_headers(headers: Any, places: tuple[str, ...]) -> dict[str, str]:
    if headers is None:
        return {}
    if not isinstance(headers, dict):
        raise Malformed("Refused: 'headers' must be an object of header names and values.")
    checked: dict[str, str] = {}
    for raw_name, value in headers.items():
        name = str(raw_name).strip().lower()
        if name in DROPPED_HEADERS:
            continue  # the backend sends the member's credential itself
        if name not in HEADER_NAMES:
            raise _refuse(f"the header {_plain_name(name)} is not one the contract documents")
        if not isinstance(value, str):
            raise Malformed(f"Refused: the value of the header '{name}' must be text.")
        documented = [known for header, where, known in REQUEST_HEADERS if header == name and where in places]
        if not documented:
            raise _refuse(f"the header '{name}' is not one the contract documents for this kind of request")
        text = value.strip()
        if documented == [_RANGE_VALUE]:
            if not _RANGE_RE.match(text):
                raise _refuse(f"the header '{name}' must be '{_RANGE_VALUE}', two row numbers")
        else:
            text = text.lower()
            if text not in documented:
                raise _refuse(
                    f"the header '{name}' has a value the contract does not document for this kind of "
                    f"request (it documents {' and '.join(documented)})"
                )
        checked[name] = text
    return checked


def _check_query(query: Any) -> list[tuple[str, str]]:
    if query is None:
        return []
    if not isinstance(query, list):
        raise Malformed("Refused: 'query' must be a list of [name, value] pairs.")
    pairs: list[tuple[str, str]] = []
    for entry in query:
        if not isinstance(entry, (list, tuple)) or len(entry) != 2 or not all(isinstance(part, str) for part in entry):
            raise Malformed("Refused: every entry of 'query' must be a [name, value] pair of text.")
        pairs.append((entry[0], entry[1]))
    return pairs


def _is_column(table: Table, name: str) -> bool:
    return name in table.columns or (table.values_paths and bool(_VALUES_PATH_RE.match(name)))


def _check_select(table: Table, value: str) -> None:
    columns = value.split(",")
    unknown = [column for column in columns if column not in table.columns]
    if unknown or not value:
        raise _refuse(
            f"'select' names {_plain_name(', '.join(unknown) or value)}, which is not a column the "
            "contract lists for this table (no '*', no embedded table, no cast)"
        )


def _check_order(table: Table, value: str) -> None:
    for term in value.split(","):
        column, _, modifiers = term.partition(".")
        # ``values->>key`` has no dot, so the first dot always ends the column.
        parts = modifiers.split(".") if modifiers else []
        ok = (
            _is_column(table, column)
            and 1 <= len(parts) <= 2
            and parts[0] in _ORDER_DIRECTIONS
            and (len(parts) == 1 or parts[1] in _ORDER_NULLS)
        )
        if not ok:
            raise _refuse(f"'order' holds {_plain_name(term)}, which is not '<column>.asc' or '<column>.desc'")


def _split_outside_quotes(text: str) -> list[str]:
    """Split on the commas that are not inside a double-quoted value."""
    parts, current, quoted = [], [], False
    for ch in text:
        if ch == '"':
            quoted = not quoted
        if ch == "," and not quoted:
            parts.append("".join(current))
            current = []
        else:
            current.append(ch)
    parts.append("".join(current))
    return parts


def _check_search(table: Table, value: str) -> None:
    """``or=(values->>title.ilike."*term*",…)``: one level, the record search and nothing else."""
    terms = _split_outside_quotes(value[1:-1]) if value.startswith("(") and value.endswith(")") else []
    if not table.values_paths or not terms or not all(_SEARCH_TERM_RE.match(term) for term in terms):
        raise _refuse(
            "'or' is documented for the record search only, as a list of "
            f"'values->>key.{SEARCH_OPERATOR}.\"*term*\"' in parentheses"
        )


def _check_filter(table: Table, name: str, value: str) -> None:
    operator, dot, operand = value.partition(".")
    if operator not in FILTER_OPERATORS or not dot:
        raise _refuse(
            f"the filter on {_plain_name(name)} uses {_plain_name(operator)}, and the contract "
            f"documents only {', '.join(FILTER_OPERATORS)}"
        )
    if operator == "is" and operand != "null":
        raise _refuse(f"the filter on {_plain_name(name)} uses 'is' with something else than 'null'")
    if operator == "in" and not (operand.startswith("(") and operand.endswith(")")):
        raise _refuse(f"the filter on {_plain_name(name)} uses 'in' without a list in parentheses")


def _check_read_query(table: Table, query: list[tuple[str, str]]) -> None:
    """Query entries of a read: the documented keywords, or a filter on a documented column."""
    for name, value in query:
        if name == "select":
            _check_select(table, value)
        elif name == "order":
            _check_order(table, value)
        elif name == "limit":
            if not _LIMIT_RE.match(value):
                raise _refuse("'limit' must be a number")
        elif name == "or":
            _check_search(table, value)
        elif _is_column(table, name):
            _check_filter(table, name, value)
        else:
            raise _refuse(f"the query entry {_plain_name(name)} is not a keyword or a column the contract documents")


def _check_update_query(table: Table, path: str, query: list[tuple[str, str]]) -> None:
    """An update names one row and carries the guard: ``id=eq.<uuid>`` and ``updated_at=eq.<token>``."""
    seen: list[str] = []
    for name, value in query:
        if name == "select":
            _check_select(table, value)
        elif name == "id" and _UUID_FILTER_RE.match(value):
            seen.append(name)
        elif name == "updated_at" and value.startswith("eq.") and len(value) > 3:
            seen.append(name)
        else:
            raise _refuse(
                f"an update of '{path}' takes 'id=eq.<uuid>', 'updated_at=eq.<token>' and 'select', "
                f"and this one has {_plain_name(name)}"
            )
    if sorted(seen) != ["id", "updated_at"]:
        raise _refuse(
            f"an update of '{path}' must name one row with 'id=eq.<uuid>' and carry the guard "
            "'updated_at=eq.<token>', each once"
        )


def _check_object_body(body: Any, allowed: tuple[str, ...], what: str) -> dict[str, Any]:
    if not isinstance(body, dict):
        raise _refuse(f"{what} takes one JSON object as its body")
    unknown = [key for key in body if key not in allowed]
    if unknown:
        raise _refuse(
            f"{what} may only carry {', '.join(allowed)}, and this body also has "
            f"{_plain_name(', '.join(str(key) for key in unknown))}"
        )
    return body


def _check_record_body(body: dict[str, Any], what: str, *, insert: bool) -> None:
    """The types of the fields the contract writes: a uuid, a JSON object, two instants."""
    if insert and not (isinstance(body.get("object_id"), str) and _UUID_RE.match(body["object_id"])):
        raise _refuse(f"{what} needs 'object_id', a uuid")
    if (insert or "values" in body) and not isinstance(body.get("values"), dict):
        raise _refuse(f"{what} needs 'values' to be a JSON object")
    if not insert:
        if not isinstance(body.get("updated_at"), str):
            raise _refuse(f"{what} stamps 'updated_at', as text")
        if "archived_at" in body and not (body["archived_at"] is None or isinstance(body["archived_at"], str)):
            raise _refuse(f"{what} sets 'archived_at' to text or to null")


def check_envelope(envelope: Any) -> CoreRequest:
    """The request an envelope asks for, or ``Refused`` saying in words why it is not sent."""
    if not isinstance(envelope, dict):
        raise Malformed("Refused: the body must be one JSON object with 'method' and 'path'.")
    unknown = [key for key in envelope if key not in ENVELOPE_FIELDS]
    if unknown:
        raise Malformed(
            f"Refused: unknown field {_plain_name(str(unknown[0]))}. A request has {', '.join(ENVELOPE_FIELDS)}."
        )

    method = envelope.get("method")
    if not isinstance(method, str) or not method:
        raise Malformed("Refused: the request has no method.")
    if method not in METHODS:
        if method.upper() == "DELETE":
            raise _refuse("there is no delete: records are archived, never removed")
        raise _refuse(f"the method {_plain_name(method)} is not one the contract uses ({', '.join(METHODS)})")

    table, function = _check_path(envelope.get("path"))
    path = envelope["path"]
    headers = _check_headers(envelope.get("headers"), _header_places(method, table is not None))
    query = _check_query(envelope.get("query"))
    has_body = envelope.get("body") is not None
    body = envelope.get("body")

    if function is not None:
        if method != CALL:
            raise _refuse(f"the function '{function}' is called with {CALL}, not {method}")
        if query:
            raise _refuse(f"the function '{function}' takes its arguments in the body, not in the query")
        _check_object_body(body, RPC_FUNCTIONS[function], f"a call of '{function}'")
        return CoreRequest(method, path, (), body, True, headers)

    assert table is not None
    if method not in table.methods:
        verb = {INSERT: "inserted into", UPDATE: "updated"}.get(method, "read")
        raise _refuse(f"the table '{path}' is not {verb} through this route: the contract documents it as read-only")

    if method == READ:
        _check_read_query(table, query)
        if has_body:
            raise _refuse("a read carries no body")
        return CoreRequest(method, path, tuple(query), None, False, headers)
    if method == INSERT:
        what = f"an insert into '{path}'"
        if query:
            raise _refuse(f"{what} takes no query entry, and this one has {_plain_name(query[0][0])}")
        _check_record_body(_check_object_body(body, table.insert, what), what, insert=True)
    else:
        what = f"an update of '{path}'"
        _check_update_query(table, path, query)
        _check_record_body(_check_object_body(body, table.update, what), what, insert=False)
    return CoreRequest(method, path, tuple(query), body, True, headers, write_table=path)
