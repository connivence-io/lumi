"""A small PostgREST client for one Lumi workspace.

It reads, inserts and updates. It has no delete: workspace records are archived, never removed.
"""

from __future__ import annotations

import base64
import json
import logging
import re
import time
from collections.abc import Callable, Mapping, Sequence
from typing import Any

import httpx

from .errors import LumiError
from .schema import Registry, build_registry

logger = logging.getLogger(__name__)

UUID_RE = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$", re.IGNORECASE)

#: Channel names this library may announce. `activity_events.source` also allows `ui`, `sql` and
#: `system`; those belong to the web app, direct SQL and cron.
SOURCES = ("api", "mcp", "agent")
SOURCE_HEADER = "x-lumi-source"

Params = Sequence[tuple[str, str]]
TokenProvider = Callable[[], str]

_OBJECT_COLUMNS = "id,slug,name,primary_property,proposal_gate"
_PROPERTY_COLUMNS = "id,object_id,slug,name,type,options,relation_object_id,position"


def is_uuid(value: object) -> bool:
    return isinstance(value, str) and bool(UUID_RE.match(value))


def token_claims(token: str) -> dict[str, Any]:
    """The JWT payload, unverified. PostgREST verifies the signature; this is only for reporting."""
    parts = token.split(".")
    if len(parts) != 3:
        return {}
    try:
        padded = parts[1] + "=" * (-len(parts[1]) % 4)
        claims = json.loads(base64.urlsafe_b64decode(padded))
    except (ValueError, UnicodeDecodeError):
        return {}
    return claims if isinstance(claims, dict) else {}


class LumiCore:
    """PostgREST access to one workspace, as the principal the token names.

    `token_provider` is called for every request, so a token that is refreshed on disk is picked up
    without a restart. `agent_id` is the acting agent; see the README for where it is recorded.
    """

    def __init__(
        self,
        base_url: str,
        token_provider: TokenProvider | str,
        workspace: str,
        *,
        agent_id: str | None = None,
        source: str = "api",
        timeout: float = 15.0,
        headers: Mapping[str, str] | None = None,
        transport: httpx.BaseTransport | None = None,
        on_write: Callable[[dict[str, Any]], None] | None = None,
        registry_ttl: float = 30.0,
    ) -> None:
        base = (base_url or "").strip().rstrip("/")
        if not base.startswith(("http://", "https://")):
            raise LumiError("not_configured", "The Lumi core URL must start with http:// or https://.")
        if not (workspace or "").strip():
            raise LumiError("not_configured", "A workspace slug or id is required.")
        if source not in SOURCES:
            raise LumiError("not_configured", f"source must be one of {', '.join(SOURCES)}.")
        agent = (agent_id or "").strip() or None
        if agent is not None and (len(agent) > 256 or re.search(r"\s", agent)):
            raise LumiError("not_configured", "agent_id must be at most 256 characters with no whitespace.")

        self.base_url = base
        self.workspace_ref = workspace.strip()
        self.agent_id = agent
        self.source = source
        self._token_provider: TokenProvider = (
            token_provider if callable(token_provider) else (lambda value=token_provider: value)
        )
        self._extra_headers = dict(headers or {})
        self._http = httpx.Client(base_url=base, timeout=timeout, transport=transport)
        self._on_write = on_write
        self._registry_ttl = registry_ttl
        self._workspace: dict[str, Any] | None = None
        self._registry: Registry | None = None
        self._registry_at = 0.0

    def close(self) -> None:
        self._http.close()

    def __enter__(self) -> LumiCore:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    # -- identity ---------------------------------------------------------------------------

    def token(self) -> str:
        try:
            token = (self._token_provider() or "").strip()
        except LumiError:
            raise
        except Exception as exc:
            raise LumiError("not_configured", f"The token could not be read ({type(exc).__name__}).") from None
        if not token:
            raise LumiError("not_configured", "The token is empty.")
        return token

    def acting(self) -> dict[str, Any]:
        """Who a write made now is recorded as, read from the same inputs the activity trigger uses."""
        claims = token_claims(self.token())
        subject = claims.get("sub") if is_uuid(claims.get("sub")) else None
        return {
            "agent_id": self.agent_id,
            "token_subject": subject,
            # `private.activity_log_mutation`: a JWT subject is recorded as that human. Without one
            # the actor comes from session settings a PostgREST request cannot set, so it is `system`.
            "recorded_as": f"human:{subject}" if subject else "system:al1",
            "source_header": self.source,
        }

    # -- http -------------------------------------------------------------------------------

    def _request(
        self,
        method: str,
        table: str,
        *,
        params: Params = (),
        body: Any = None,
        prefer: Sequence[str] = (),
        write: bool = False,
    ) -> httpx.Response:
        headers = {**self._extra_headers, "Authorization": f"Bearer {self.token()}", "Accept": "application/json"}
        if write:
            headers[SOURCE_HEADER] = self.source
        if prefer:
            headers["Prefer"] = ",".join(prefer)
        try:
            response = self._http.request(method, f"/{table}", params=list(params), json=body, headers=headers)
        except httpx.HTTPError as exc:
            raise LumiError(
                "unreachable",
                f"Lumi core did not answer at {self.base_url} ({type(exc).__name__}).",
                hint="Check the core URL and that PostgREST is running.",
            ) from None
        if response.status_code >= 400:
            raise _core_error(response, table)
        return response

    def _rows(self, response: httpx.Response, table: str) -> list[dict[str, Any]]:
        """The rows of a 2xx answer. PostgREST always answers a table request with a JSON array."""
        try:
            rows = response.json()
        except ValueError:
            rows = None
        if not isinstance(rows, list):
            raise _not_postgrest(response, table)
        return rows

    def select(self, table: str, params: Params) -> list[dict[str, Any]]:
        return self._rows(self._request("GET", table, params=params), table)

    def count(self, table: str, params: Params) -> int:
        response = self._request("HEAD", table, params=[*params, ("limit", "1")], prefer=["count=exact"])
        total = response.headers.get("content-range", "").rpartition("/")[2]
        if not total.isdigit():
            raise _not_postgrest(response, table)
        return int(total)

    def insert(self, table: str, row: dict[str, Any], *, select: str) -> dict[str, Any]:
        rows = self._rows(
            self._request(
                "POST", table, params=[("select", select)], body=row, prefer=["return=representation"], write=True
            ),
            table,
        )
        if not rows:
            raise LumiError("core_error", f"Lumi core accepted the insert into {table} but returned no row.")
        return rows[0]

    def update(self, table: str, filters: Params, patch: dict[str, Any], *, select: str) -> list[dict[str, Any]]:
        if not filters:
            raise LumiError("core_error", "Refusing an update without a row filter.")
        return self._rows(
            self._request(
                "PATCH",
                table,
                params=[*filters, ("select", select)],
                body=patch,
                prefer=["return=representation"],
                write=True,
            ),
            table,
        )

    # -- workspace and registry -------------------------------------------------------------

    def workspace(self) -> dict[str, Any]:
        if self._workspace is None:
            column = "id" if is_uuid(self.workspace_ref) else "slug"
            rows = self.select("workspaces", [(column, f"eq.{self.workspace_ref}"), ("select", "id,slug,name")])
            if not rows:
                raise LumiError(
                    "workspace_not_found",
                    f"Workspace '{self.workspace_ref}' does not exist or this token cannot see it.",
                    hint="Check the workspace slug and that the token belongs to a member of it.",
                )
            self._workspace = rows[0]
        return self._workspace

    def registry(self, *, refresh: bool = False) -> Registry:
        """Objects and their properties. Cached briefly; a failed name lookup refreshes it once."""
        fresh = self._registry is not None and (time.monotonic() - self._registry_at) < self._registry_ttl
        if self._registry is None or refresh or not fresh:
            workspace_id = self.workspace()["id"]
            objects = self.select(
                "workspace_objects",
                [
                    ("workspace_id", f"eq.{workspace_id}"),
                    ("archived_at", "is.null"),
                    ("select", _OBJECT_COLUMNS),
                    ("order", "slug.asc"),
                ],
            )
            properties: list[dict[str, Any]] = []
            if objects:
                ids = ",".join(str(row["id"]) for row in objects)
                properties = self.select(
                    "workspace_properties",
                    [
                        ("object_id", f"in.({ids})"),
                        ("archived_at", "is.null"),
                        ("select", _PROPERTY_COLUMNS),
                        ("order", "position.asc.nullslast,slug.asc"),
                    ],
                )
            self._registry = build_registry(objects, properties)
            self._registry_at = time.monotonic()
        return self._registry

    def notify_write(self, event: dict[str, Any]) -> None:
        """Tell the host a record changed (the Hermes plugin broadcasts it). Never fails the write."""
        if self._on_write is None:
            return
        try:
            self._on_write(event)
        except Exception:  # noqa: BLE001 - the write already succeeded
            logger.warning("on_write callback failed", exc_info=True)


def _not_postgrest(response: httpx.Response, table: str) -> LumiError:
    return LumiError(
        "core_error",
        f"Lumi core answered {response.status_code} on {table}, but not the way PostgREST answers.",
        hint="Check the core URL: it is PostgREST's root, or the self-host gateway's address ending in /rest/v1.",
    )


def _core_error(response: httpx.Response, table: str) -> LumiError:
    try:
        payload = response.json()
    except ValueError:
        payload = {}
    payload = payload if isinstance(payload, dict) else {}
    code = str(payload.get("code") or "")
    message = str(payload.get("message") or "").strip() or f"HTTP {response.status_code}"
    status = response.status_code

    if status == 401:
        return LumiError(
            "unauthorized",
            f"Lumi core refused the token: {message}.",
            hint="The token is missing, expired or signed with another secret. Provide a fresh one.",
        )
    if status == 403 or code == "42501":
        return LumiError(
            "forbidden",
            f"This token may not do that on {table}: {message}.",
            hint="The token's user needs a writing role (owner, admin or member) in this workspace.",
        )
    if status == 409 or code == "23505":
        return LumiError("conflict", f"Lumi core rejected the write as a duplicate: {message}.")
    return LumiError("core_error", f"Lumi core returned {status} on {table}: {message}.")
