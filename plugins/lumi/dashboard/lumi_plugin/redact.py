"""Last line of defence for the token: take it out of any text the plugin hands back.

The core does not echo the credential, and the plugin never formats it into a message. This
exists for the case nobody planned: a proxy in front of the core that prints request headers
in its error page, or a core URL that points at something else entirely.
"""

from __future__ import annotations

REDACTED = "[redacted]"

#: Shorter than this, a "token" is a typo, and replacing it would shred ordinary text.
_MIN_SECRET_CHARS = 8


def scrub(text: str, secret: str | None) -> str:
    """``text`` without ``secret``. A real token has no character JSON escapes, so a plain replace finds it."""
    if not secret or len(secret) < _MIN_SECRET_CHARS or secret not in text:
        return text
    return text.replace(secret, REDACTED)
