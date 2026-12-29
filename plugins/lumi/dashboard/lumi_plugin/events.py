# Modified for the standalone source preview; see CHANGES.md.
"""Tell the open Desktop pages that a record changed: ``plugin.lumi.changed``.

The payload is ``{"object_id", "record_id", "object"}``, every field optional
(``the original interface specification`` section 11). A push that fails, or that nobody receives, never fails the
write it follows: the desktop half polls as well.
"""

from __future__ import annotations

import logging
from typing import Any

from . import PLUGIN_ID

try:
    from hermes_cli.plugin_events import broadcast_plugin_event
except ImportError:  # outside Hermes there is nobody to tell
    broadcast_plugin_event = None

log = logging.getLogger(__name__)

CHANGED_EVENT = "changed"
PAYLOAD_FIELDS = ("object_id", "record_id", "object")


def broadcast_changed(payload: dict[str, Any] | None = None) -> bool:
    """Push one ``changed`` event. True means the call returned, not that a page received it."""
    if broadcast_plugin_event is None:
        return False
    clean = {
        key: value for key, value in (payload or {}).items() if key in PAYLOAD_FIELDS and isinstance(value, str)
    }
    try:
        broadcast_plugin_event(PLUGIN_ID, CHANGED_EVENT, clean)
    except Exception:  # noqa: BLE001 - the write already succeeded
        log.warning("lumi: the '%s' event could not be sent", CHANGED_EVENT, exc_info=True)
        return False
    return True


def payloads_for_write(status: int, data: Any) -> list[dict[str, str]]:
    """The events owed after the core answered a record write.

    - not 2xx: the core refused the write, no event;
    - 2xx with rows: one payload per row, with the ids the core returned;
    - 2xx with an empty list: the update matched no row, nothing was written, no event;
    - 2xx without rows (the caller did not ask for the representation): one empty payload,
      which makes the desktop half refresh every Lumi query.
    """
    if not 200 <= status < 300:
        return []
    if not isinstance(data, list):
        return [{}]
    payloads = []
    for row in data:
        if not isinstance(row, dict):
            continue
        payload = {}
        if isinstance(row.get("id"), str):
            payload["record_id"] = row["id"]
        if isinstance(row.get("object_id"), str):
            payload["object_id"] = row["object_id"]
        payloads.append(payload)
    return payloads
