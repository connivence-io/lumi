# Modified for the standalone source preview; see CHANGES.md.
"""Test support shipped with the library, so every consumer tests against the same fake core."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
from typing import Any

from .fake_postgrest import FakePostgrest, RecordedRequest

__all__ = [
    "BOOTSTRAP_OBJECTS",
    "DECISIONS_OBJECT",
    "REQUESTS_OBJECT",
    "FakePostgrest",
    "RecordedRequest",
    "mint_token",
]

#: Stands in for the HS256 secret PostgREST verifies with. The fake does not check signatures.
_FAKE_SECRET = "lumi-tools-fake-signing-key-not-a-secret"


def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def mint_token(subject: str | None, *, secret: str = _FAKE_SECRET, ttl: int = 3600, **claims: Any) -> str:
    """An HS256 JWT shaped like the one the self-host gateway issues to a signed-in member."""
    payload: dict[str, Any] = {"role": "authenticated", "aud": "authenticated", "exp": int(time.time()) + ttl}
    if subject is not None:
        payload["sub"] = subject
    payload.update(claims)
    head = _b64(json.dumps({"alg": "HS256", "typ": "JWT"}).encode())
    body = _b64(json.dumps(payload).encode())
    signature = hmac.new(secret.encode(), f"{head}.{body}".encode(), hashlib.sha256).digest()
    return f"{head}.{body}.{_b64(signature)}"


def _props(*specs: tuple[str, str, str]) -> list[dict[str, Any]]:
    return [{"slug": slug, "name": name, "type": kind} for slug, name, kind in specs]


#: "Needs you" items, exactly the fields of the original interface specification section 10. The first-run registry
#: creates this object too (the R1 seed added it), so it is the last entry of `BOOTSTRAP_OBJECTS`.
REQUESTS_OBJECT: dict[str, Any] = {
    "slug": "requests",
    "name": "Requests",
    "primary": "title",
    "properties": [
        {"slug": "title", "name": "Title", "type": "text"},
        {"slug": "kind", "name": "Kind", "type": "select", "options": ["question", "approval"]},
        {"slug": "status", "name": "Status", "type": "select", "options": ["open", "answered", "dismissed"]},
        {"slug": "detail", "name": "Detail", "type": "text"},
        {"slug": "choices", "name": "Choices", "type": "text"},
        {"slug": "answer", "name": "Answer", "type": "text"},
        {"slug": "asked_by", "name": "Asked by", "type": "text"},
        {"slug": "about", "name": "About", "type": "relation"},
        {"slug": "answered_at", "name": "Answered at", "type": "date"},
    ],
}

#: First-class decisions, spec `spec-decision-object-v0`. A question with a recommendation.
DECISIONS_OBJECT: dict[str, Any] = {
    "slug": "decisions",
    "name": "Decisions",
    "primary": "question",
    "properties": [
        {"slug": "question", "name": "Question", "type": "text"},
        {"slug": "choices", "name": "Choices", "type": "text"},
        {"slug": "recommendation", "name": "Recommendation", "type": "text"},
        {"slug": "owner", "name": "Owner", "type": "text"},
        {"slug": "deadline", "name": "Deadline", "type": "date"},
        {"slug": "status", "name": "Status", "type": "select", "options": ["open", "answered", "dismissed", "expired"]},
        {"slug": "answer", "name": "Answer", "type": "text"},
        {"slug": "reason", "name": "Reason", "type": "text"},
        {"slug": "detail", "name": "Detail", "type": "text"},
        {"slug": "about", "name": "About", "type": "relation"},
        {"slug": "asked_by", "name": "Asked by", "type": "text"},
        {"slug": "source", "name": "Source", "type": "text"},
        {"slug": "decided_at", "name": "Decided at", "type": "date"},
        {"slug": "decided_by", "name": "Decided by", "type": "text"},
    ],
}

#: The objects first-run creates, copied from `deploy/selfhost/onboarding/registry.mjs`. Seven of
#: them since the decisions seed added `decisions`; the integration run compares this list with what
#: that script really inserts.
BOOTSTRAP_OBJECTS: list[dict[str, Any]] = [
    {
        "slug": "docs",
        "name": "Docs",
        "primary": "title",
        "properties": _props(("title", "Title", "text"), ("slug", "Slug", "text"), ("status", "Status", "select"), ("body", "Body", "text")),
    },
    {
        "slug": "projects",
        "name": "Projects",
        "primary": "name",
        "properties": _props(("name", "Name", "text"), ("slug", "Slug", "text"), ("status", "Status", "select"), ("body", "Body", "text")),
    },
    {
        "slug": "tasks",
        "name": "Tasks",
        "primary": "name",
        "properties": _props(("name", "Name", "text"), ("slug", "Slug", "text"), ("status", "Status", "select"), ("body", "Body", "text")),
    },
    {
        "slug": "journal",
        "name": "Journal",
        "primary": "title",
        "properties": _props(("title", "Title", "text"), ("slug", "Slug", "text"), ("body", "Body", "text")),
    },
    {
        "slug": "agents",
        "name": "Agents",
        "primary": "name",
        "properties": _props(("name", "Name", "text"), ("slug", "Slug", "text"), ("status", "Status", "select"), ("agent_id", "Agent id", "text")),
    },
    REQUESTS_OBJECT,
    DECISIONS_OBJECT,
]

