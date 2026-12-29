"""The agent tools: the registry of ``lumi_tools``, run against the core the settings name.

``lumi_tools`` is the copy under ``vendor/`` (``scripts/vendor_lumi_tools.py``). Names,
descriptions and argument schemas are its ``TOOLS``, which ``contracts/agent-tools.json`` is
generated from; nothing here restates them.

A tool call never raises: an expected failure is the error payload of ``invoke_tool``, a plugin
that is not configured answers which setting is missing, and anything else is ``internal_error``.
"""

from __future__ import annotations

import copy
import json
import logging
import threading
import traceback
from collections.abc import Callable
from typing import Any

from ...vendor import lumi_tools
from ...vendor.lumi_tools import TOOLS, LumiCore, LumiError
from . import events, settings
from .card import attach_card
from .forward import CORE_TIMEOUT_SECONDS
from .redact import scrub
from .settings import Settings, SettingsError

log = logging.getLogger(__name__)

TOOLSET = "lumi"
#: What ``activity_events`` would call the channel, and what ``workspace_info`` reports.
SOURCE = "agent"

NOT_CONFIGURED_HINT = (
    "A person sets the missing settings for the Lumi plugin (plugins/lumi/docs/backend.md, Settings). "
    "No restart is needed: call the tool again afterwards."
)

_lock = threading.Lock()
_core: LumiCore | None = None
_core_identity: tuple | None = None
#: The settings of the latest call. The kept client reads its token through them.
_settings: Settings | None = None


def tool_specs() -> list[dict[str, Any]]:
    """One Hermes tool schema per contract tool: ``{"name", "description", "parameters"}``."""
    return [
        {"name": tool.name, "description": tool.description, "parameters": copy.deepcopy(tool.input_schema)}
        for tool in TOOLS
    ]


def _token() -> str:
    """The token as the latest settings give it, read at each request of the kept client."""
    current = _settings
    try:
        if current is None:
            raise SettingsError({settings.TOKEN_EITHER: "is not set"})
        return current.token()
    except SettingsError as exc:
        raise LumiError("not_configured", str(exc), hint=NOT_CONFIGURED_HINT) from None


class _Announcer:
    """After a write the core accepted: ``plugin.lumi.changed`` with what is known about it."""

    def __init__(self) -> None:
        self.core: LumiCore | None = None

    def __call__(self, event: dict[str, Any]) -> None:
        payload = {key: event[key] for key in ("object", "record_id") if isinstance(event.get(key), str)}
        try:
            # The write just went through this registry, so this is its cached copy.
            definition = self.core.registry().objects.get(payload.get("object", "")) if self.core else None
            if definition is not None:
                payload["object_id"] = definition.id
        except LumiError:
            pass
        events.broadcast_changed(payload)


def _core_for(current: Settings) -> LumiCore:
    """The client for these settings. Kept between calls, rebuilt when a setting changes."""
    global _core, _core_identity, _settings
    identity = current.identity()
    with _lock:
        _settings = current
        if _core is None or _core_identity != identity:
            if _core is not None:
                _core.close()
            announcer = _Announcer()
            announcer.core = LumiCore(
                current.core_url or "",
                _token,
                current.workspace or "",
                agent_id=current.agent_id,
                source=SOURCE,
                timeout=CORE_TIMEOUT_SECONDS,
                on_write=announcer,
            )
            _core, _core_identity = announcer.core, identity
        return _core


def reset() -> None:
    """Drop the kept client. For tests, and harmless anywhere else."""
    global _core, _core_identity, _settings
    with _lock:
        if _core is not None:
            _core.close()
        _core, _core_identity, _settings = None, None, None


def _error(code: str, message: str, hint: str | None = None) -> dict[str, Any]:
    return LumiError(code, message, hint=hint).to_payload()


def run_tool(name: str, arguments: dict[str, Any] | None = None) -> str:
    """Run one contract tool and return its JSON answer. Never raises."""
    token = ""
    try:
        current = settings.read_settings()
        if not current.configured:
            payload = _error("not_configured", settings.describe(current.problems), NOT_CONFIGURED_HINT)
        else:
            try:
                token = current.token()
            except SettingsError as exc:
                payload = _error("not_configured", str(exc), NOT_CONFIGURED_HINT)
            else:
                ok, payload = lumi_tools.invoke_tool(_core_for(current), name, arguments)
                # Hermes only. Other harnesses call ``invoke_tool`` and never see ``card``.
                if ok:
                    payload = attach_card(name, payload)
        text = json.dumps(payload, ensure_ascii=False)
    except Exception as exc:  # noqa: BLE001 - a tool reports its failure, it never raises into the turn
        log.warning("lumi: tool %s failed unexpectedly\n%s", name, scrub(traceback.format_exc(), token))
        text = json.dumps(_error("internal_error", f"{name} failed inside the Lumi plugin ({type(exc).__name__})."))
    return scrub(text, token)


def handler_for(name: str) -> Callable[..., str]:
    """The function Hermes calls for one tool: ``handler(args, **kwargs) -> str``."""

    def handler(args: dict[str, Any] | None = None, **_kwargs: Any) -> str:
        return run_tool(name, args)

    handler.__name__ = f"lumi_{name}"
    return handler
