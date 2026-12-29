# Modified for the standalone source preview; see CHANGES.md.
"""The ``card`` field of a tool result, in Hermes and only here.

Section 12.4 of ``the original interface specification``: a successful result of a tool that returns one record, or of
``ask_human``, carries the directive of section 12.1, ready to be copied on a line of its own.
``lumi_tools``, the MCP server and ``contracts/agent-tools.json`` do not know this field. An error
payload gets none. An id that is not a UUID, or an object slug that is not a plain slug, gets none.
"""

from __future__ import annotations

import re
from typing import Any

#: The tools whose ``card`` is the record directive, built from the result's ``object`` and ``id``.
RECORD_TOOLS = frozenset({
    "record_get",
    "record_create",
    "record_update",
    "record_archive",
    "task_create",
    "task_update",
})
#: The same directive, with the object fixed to ``docs``: ``doc_get`` does not return an ``object``.
DOC_TOOLS = frozenset({"doc_get", "doc_put"})
#: The question directive, from the result's ``id`` only.
QUESTION_TOOLS = frozenset({"ask_human"})
#: The record directive with the object fixed to ``decisions``: ``ask_decision`` does not return one.
DECISION_TOOLS = frozenset({"ask_decision"})

DOCS_OBJECT = "docs"
DECISIONS_OBJECT = "decisions"

# Same shape as ``lumi_tools.core.is_uuid``. A result whose id fails it gets no card.
_UUID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$", re.IGNORECASE)
# A plain object slug: a letter or digit, then letters, digits, hyphens and underscores, at most
# 64 characters. That is Admin's object-slug shape (``src/lib/search.ts``,
# ``ACTIVITY_OBJECT_SLUG_PATTERN``) capped at the length the desktop half accepts
# (``plugins/lumi/desktop-src/host/surfaces.tsx``, ``OBJECT_SLUG``). A leading hyphen or
# underscore is not a plain slug, so it gets no card.
_PLAIN_SLUG = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}$")


def is_uuid(value: object) -> bool:
    return isinstance(value, str) and bool(_UUID.fullmatch(value))


def is_plain_slug(value: object) -> bool:
    return isinstance(value, str) and bool(_PLAIN_SLUG.fullmatch(value))


def record_directive(object_slug: str, record_id: str) -> str:
    """``::lumi-record{object="…" id="…"}``, the text of section 12.1."""
    return f'::lumi-record{{object="{object_slug}" id="{record_id}"}}'


def request_directive(item_id: str) -> str:
    """``::lumi-request{id="…"}``, the text of section 12.1."""
    return f'::lumi-request{{id="{item_id}"}}'


def directive_for(name: str, payload: object) -> str | None:
    """The directive for this successful result, or None when it must not carry a ``card``."""
    if not isinstance(payload, dict) or "error" in payload:
        return None
    record_id = payload.get("id")
    if not is_uuid(record_id):
        return None
    if name in QUESTION_TOOLS:
        return request_directive(record_id)
    if name in DECISION_TOOLS:
        object_slug = DECISIONS_OBJECT
    elif name in DOC_TOOLS:
        object_slug = DOCS_OBJECT
    elif name in RECORD_TOOLS:
        object_slug = payload.get("object")
    else:
        return None
    if not isinstance(object_slug, str) or not is_plain_slug(object_slug):
        return None
    return record_directive(object_slug, record_id)


def attach_card(name: str, payload: dict[str, Any]) -> dict[str, Any]:
    """The result plus ``card`` when section 12.4 gives this tool one. The original dict is kept."""
    directive = directive_for(name, payload)
    if directive is None:
        return payload
    return {**payload, "card": directive}
