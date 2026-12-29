# Modified for the standalone source preview; see CHANGES.md.
"""Lumi, backend half. Hermes mounts ``router`` at ``/api/plugins/lumi/``.

Routes (the original interface specification section 11):
    GET  /health               is the plugin configured, and does the core show the workspace to
                               the stored credential
    POST /core                 one request of the typed client, checked against the allowed list,
                               sent to the core with the member's credential; after a write the
                               core accepted, ``plugin.lumi.changed`` goes to the open pages

The code behind the routes is the package ``lumi_plugin`` beside this file. ``docs/backend.md``
describes it.
"""

from __future__ import annotations

import asyncio
import importlib
import json
import sys
import types
from pathlib import Path
from types import ModuleType
from typing import Any

from fastapi import APIRouter, HTTPException, Request

# Hermes imports this one file by path, as a module with no parent package
# (``hermes_cli/web_server_dashboard.py``: ``import_user_code``; ``hermes_cli/plugin_host_child.py``:
# ``op_asgi``), and puts nothing of the plugin on ``sys.path``. The library is a package with
# relative imports, so it gets a root package whose path is the plugin directory. Nothing is added
# to ``sys.path`` and no top-level name is taken that another plugin could also want.
_PLUGIN_DIR = Path(__file__).resolve().parents[1]
_LIBRARY_ROOT = f"{__name__}_root"


def _load_library() -> ModuleType:
    """Make the root package and return the library package under it.

    A second import of this file (a re-mount) takes the library as it is on disk then.
    """
    for stale in [name for name in sys.modules if name == _LIBRARY_ROOT or name.startswith(_LIBRARY_ROOT + ".")]:
        del sys.modules[stale]
    root = types.ModuleType(_LIBRARY_ROOT)
    root.__path__ = [str(_PLUGIN_DIR)]
    sys.modules[_LIBRARY_ROOT] = root
    return importlib.import_module(f"{_LIBRARY_ROOT}.dashboard.lumi_plugin")


_library = _load_library()
allowed: ModuleType = importlib.import_module(".allowed", _library.__name__)
events: ModuleType = importlib.import_module(".events", _library.__name__)
forward: ModuleType = importlib.import_module(".forward", _library.__name__)
redact: ModuleType = importlib.import_module(".redact", _library.__name__)
settings: ModuleType = importlib.import_module(".settings", _library.__name__)

router = APIRouter()

PLUGIN_ID: str = _library.PLUGIN_ID
PLUGIN_VERSION: str = _library.PLUGIN_VERSION


@router.get("/health")
async def health() -> dict[str, Any]:
    """Section 11: names of the settings that are missing, never a value; one read of the workspace row."""
    # Reading the settings reads config.yaml and the profile's .env: off the gateway's event loop.
    current = await asyncio.to_thread(settings.read_settings)
    return {
        "ok": True,
        "plugin": PLUGIN_ID,
        "version": PLUGIN_VERSION,
        "configured": current.configured,
        "missing": current.missing,
        "workspace": current.workspace,
        "core": await forward.probe_workspace(current),
    }


def _refusal(status: int, text: str) -> HTTPException:
    """What this route itself refuses: not 2xx, with a ``detail`` in words (section 11).

    Never 401: the app reads a 401 from a plugin route as its own session having ended.
    """
    return HTTPException(status_code=status, detail=text)


def _not_json(_literal: str) -> Any:
    raise ValueError("NaN and Infinity are not JSON")


async def _read_body(request: Request) -> bytes:
    """The posted bytes, read up to the size cap."""
    limit = forward.MAX_REQUEST_BYTES
    too_large = _refusal(413, f"Refused: the request is larger than {limit // (1024 * 1024)} MiB.")
    declared = request.headers.get("content-length", "")
    if declared.isdigit() and int(declared) > limit:
        raise too_large
    chunks: list[bytes] = []
    size = 0
    async for chunk in request.stream():
        size += len(chunk)
        if size > limit:
            raise too_large
        chunks.append(chunk)
    return b"".join(chunks)


def _stored_token(current: Any) -> str:
    try:
        return current.token()
    except settings.SettingsError:
        return ""


@router.post("/core")
async def core(request: Request) -> dict[str, Any]:
    """Send one request of the typed client to the core and hand its answer back as a document.

    HTTP 200 with ``{"status", "data", "headers"}`` whatever the core's status. Anything else is
    this route's own answer: 400 not a request, 403 outside the allowed list, 413 too large,
    503 not configured, 502 core unreachable, 504 core too slow.
    """
    raw = await _read_body(request)
    current = await asyncio.to_thread(settings.read_settings)
    try:
        # A refusal quotes what the caller sent. The desktop half never holds the token, but if a
        # caller sent it anyway it is taken out here, so no sentence of this route can carry it.
        text = redact.scrub(raw.decode("utf-8"), await asyncio.to_thread(_stored_token, current))
        envelope = json.loads(text, parse_constant=_not_json)
    except ValueError:
        raise _refusal(400, "Refused: the body is not a JSON document.") from None
    try:
        checked = allowed.check_envelope(envelope)
    except allowed.Malformed as exc:
        raise _refusal(400, str(exc)) from None
    except allowed.Refused as exc:
        raise _refusal(403, str(exc)) from None
    if not current.configured:
        raise _refusal(503, settings.describe(current.problems))
    try:
        answer = await forward.send(current, checked)
    except settings.SettingsError as exc:  # the token file went away since the settings were read
        raise _refusal(503, str(exc)) from None
    except forward.Unsendable as exc:
        raise _refusal(400, str(exc)) from None
    except forward.CoreUnreachable as exc:
        raise _refusal(exc.status_code, str(exc)) from None
    if checked.write_table is not None:
        # After a write the core accepted: tell the open pages. Never fails the write.
        for payload in events.payloads_for_write(answer.status, answer.data):
            events.broadcast_changed(payload)
    return answer.as_envelope()
