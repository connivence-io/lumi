"""Send one checked request to the Lumi core with the member's credential.

Only ``allowed.check_envelope`` produces the ``CoreRequest`` this module takes, so the URL is
always ``<LUMI_CORE_URL>/<documented table or rpc name>``. Redirects are not followed. The
answer is read up to a size cap, and the token is taken out of it before it is parsed.
"""

from __future__ import annotations

import asyncio
import json
import re
import weakref
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import quote, urlencode

import httpx

from .allowed import CoreRequest
from .redact import scrub
from .settings import Settings, SettingsError

#: Whole request to the core, connection included. Hermes cuts a hosted plugin answer at 60 s.
CORE_TIMEOUT_SECONDS = 20.0
CONNECT_TIMEOUT_SECONDS = 5.0
#: The one read ``GET /health`` makes: a health check that hangs is worse than one that says no.
HEALTH_TIMEOUT_SECONDS = 5.0

#: The posted envelope. A doc body is at most 200,000 characters (``contracts/agent-tools.json``).
MAX_REQUEST_BYTES = 2 * 1024 * 1024
#: The core's answer. A page of records with long bodies can pass it: ask for a smaller page.
MAX_RESPONSE_BYTES = 8 * 1024 * 1024

#: Answer headers passed back, lower case. The typed client reads this one and no other.
RESPONSE_HEADERS = ("content-range",)


class Unsendable(Exception):
    """The request passed the allowed list and still cannot be written as HTTP (text that is not Unicode)."""


class CoreUnreachable(Exception):
    """The core gave no usable answer. ``str()`` is the sentence for the person."""

    status_code = 502


class CoreTimeout(CoreUnreachable):
    status_code = 504


class CoreAnswerTooLarge(CoreUnreachable):
    status_code = 502


@dataclass(frozen=True)
class CoreAnswer:
    status: int
    data: Any = None
    headers: dict[str, str] = field(default_factory=dict)

    def as_envelope(self) -> dict[str, Any]:
        return {"status": self.status, "data": self.data, "headers": self.headers}


# One client per event loop: an ``AsyncClient`` cannot be used from another loop than the one
# that opened its connections.
_clients: weakref.WeakKeyDictionary[asyncio.AbstractEventLoop, httpx.AsyncClient] = weakref.WeakKeyDictionary()


def _client() -> httpx.AsyncClient:
    loop = asyncio.get_running_loop()
    client = _clients.get(loop)
    if client is None or client.is_closed:
        client = httpx.AsyncClient(follow_redirects=False)
        _clients[loop] = client
    return client


def _not_a_number(_literal: str) -> Any:
    raise ValueError("NaN and Infinity are not JSON")


def _parse(status: int, text: str) -> Any:
    """The parsed body, the text itself when it is not JSON, or None when there is none."""
    if status in (204, 205) or not text:
        return None
    try:
        return json.loads(text, parse_constant=_not_a_number)
    except ValueError:
        return text


def encode_body(body: Any) -> bytes:
    """The JSON the core receives. Raises ``ValueError`` for a value JSON cannot carry."""
    return json.dumps(body, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8")


async def send(settings: Settings, request: CoreRequest, *, timeout: float | None = None) -> CoreAnswer:
    """Send ``request`` to the core. Raises ``SettingsError``, ``Unsendable`` or ``CoreUnreachable``."""
    timeout = CORE_TIMEOUT_SECONDS if timeout is None else timeout
    settings.require()
    token = await asyncio.to_thread(settings.token)
    headers = {**request.headers, "accept": "application/json", "authorization": f"Bearer {token}"}
    content: bytes | None = None
    client = _client()
    try:
        if request.has_body:
            content = encode_body(request.body)
            headers["content-type"] = "application/json"
        else:
            headers.pop("content-type", None)
        # The query is written here, entry by entry and in the caller's order, each value
        # percent-encoded once (contracts/core-api.md, "Query grammar used"). Given as ``params``,
        # httpx would group the entries that share a name.
        query = urlencode(list(request.query), quote_via=quote)
        outgoing = client.build_request(
            request.method,
            f"{settings.core_url}/{request.path}" + (f"?{query}" if query else ""),
            headers=headers,
            content=content,
            timeout=httpx.Timeout(timeout, connect=min(timeout, CONNECT_TIMEOUT_SECONDS)),
        )
    except (ValueError, httpx.InvalidURL):  # UnicodeError is a ValueError: a lone surrogate, for one
        raise Unsendable("Refused: the request holds text that cannot be sent (not valid Unicode).") from None

    try:
        async with asyncio.timeout(timeout):
            response = await client.send(outgoing, stream=True)
            try:
                declared = response.headers.get("content-length", "")
                if declared.isdigit() and int(declared) > MAX_RESPONSE_BYTES:
                    raise CoreAnswerTooLarge(_too_large())
                chunks: list[bytes] = []
                size = 0
                async for chunk in response.aiter_bytes():
                    size += len(chunk)
                    if size > MAX_RESPONSE_BYTES:
                        raise CoreAnswerTooLarge(_too_large())
                    chunks.append(chunk)
            finally:
                await response.aclose()
    except (TimeoutError, httpx.TimeoutException):
        raise CoreTimeout(f"The Lumi core did not answer within {timeout:g} seconds.") from None
    except (httpx.HTTPError, httpx.InvalidURL) as exc:
        # The exception text can hold the URL: say the kind of failure, nothing more.
        raise CoreUnreachable(f"The Lumi core is unreachable ({type(exc).__name__}).") from None

    text = scrub(b"".join(chunks).decode("utf-8", errors="replace"), token)
    passed = {
        name: scrub(response.headers[name], token) for name in RESPONSE_HEADERS if name in response.headers
    }
    return CoreAnswer(response.status_code, _parse(response.status_code, text), passed)


CORE_OK = "ok"
CORE_UNREACHABLE = "unreachable"
CORE_REFUSED = "refused"
CORE_NOT_CONFIGURED = "not_configured"

_UUID_RE = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")


async def probe_workspace(settings: Settings) -> str:
    """The ``core`` field of ``GET /health``: one read of the workspace row, with the stored credential.

    ``ok``: the core returned the row. ``refused``: the core answered and did not show it (the
    token was not accepted, or its member cannot see that workspace). ``unreachable``: no answer,
    or an answer that is not the core's.
    """
    if not settings.configured:
        return CORE_NOT_CONFIGURED
    column = "id" if _UUID_RE.match(settings.workspace or "") else "slug"
    read = CoreRequest("GET", "workspaces", (("select", "id"), (column, f"eq.{settings.workspace}")))
    try:
        answer = await send(settings, read, timeout=HEALTH_TIMEOUT_SECONDS)
    except SettingsError:
        return CORE_NOT_CONFIGURED
    except CoreUnreachable:
        return CORE_UNREACHABLE
    if answer.status in (401, 403):
        return CORE_REFUSED
    if answer.status == 200 and isinstance(answer.data, list):
        return CORE_OK if answer.data else CORE_REFUSED
    return CORE_UNREACHABLE


def _too_large() -> str:
    return (
        f"The Lumi core's answer is larger than {MAX_RESPONSE_BYTES // (1024 * 1024)} MiB, "
        "so it was not passed on. Ask for a smaller page."
    )
