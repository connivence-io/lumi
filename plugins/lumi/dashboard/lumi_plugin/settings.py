# Modified for the standalone source preview; see CHANGES.md.
"""The plugin's settings: five names, where they are read, and what is wrong with them.

The names are the ones every harness uses (``the original interface specification`` section 11,
``packages/lumi-mcp/src/lumi_mcp/config.py``). Each is looked up in two places, in order:

1. the environment of the Hermes process, then the profile's ``.env`` file
   (``hermes_cli.config.get_env_value``);
2. ``plugins.entries.lumi.settings.<NAME>`` in the profile's ``config.yaml``.

``LUMI_TOKEN`` is read from the first place only: a secret does not belong in ``config.yaml``.

Nothing here keeps a token. ``Settings`` remembers where the token comes from, and
``Settings.token()`` reads it again at each use, so a token file that is rewritten needs no
restart. A problem is always told by the setting's name and a reason, never by a value.
"""

from __future__ import annotations

import os
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from . import PLUGIN_ID

try:
    from hermes_cli.config import get_env_value, load_config_readonly
except ImportError:  # not inside Hermes: the process environment is the only source
    get_env_value = None
    load_config_readonly = None

CORE_URL = "LUMI_CORE_URL"
WORKSPACE = "LUMI_WORKSPACE"
TOKEN_FILE = "LUMI_TOKEN_FILE"
TOKEN = "LUMI_TOKEN"
AGENT_ID = "LUMI_AGENT_ID"

#: How the pair is named when neither, or both, are set (the wording of ``lumi-mcp``).
TOKEN_EITHER = f"{TOKEN} or {TOKEN_FILE}"

#: Settings that may live in ``config.yaml``. ``LUMI_TOKEN`` is not one of them.
CONFIG_NAMES = (CORE_URL, WORKSPACE, TOKEN_FILE, AGENT_ID)

#: The order problems are listed in.
_REPORT_ORDER = (CORE_URL, WORKSPACE, TOKEN_EITHER, TOKEN_FILE, TOKEN, AGENT_ID)

MAX_TOKEN_BYTES = 16 * 1024
MAX_AGENT_ID_CHARS = 256

EnvReader = Callable[[str], Any]
ConfigReader = Callable[[], Any]


class SettingsError(Exception):
    """A setting is missing or unusable. The text names settings and reasons, never values."""

    def __init__(self, problems: Mapping[str, str]):
        self.problems = dict(problems)
        super().__init__(describe(self.problems))


def describe(problems: Mapping[str, str]) -> str:
    """One sentence a person can act on: each setting with what is wrong with it."""
    if not problems:
        return "Lumi is configured."
    listed = "; ".join(f"{name} {reason}" for name, reason in problems.items())
    return f"Lumi is not configured: {listed}."


def _hermes_plugin_settings() -> Any:
    config = load_config_readonly() or {}
    plugins = config.get("plugins")
    entries = plugins.get("entries") if isinstance(plugins, Mapping) else None
    entry = entries.get(PLUGIN_ID) if isinstance(entries, Mapping) else None
    return entry.get("settings") if isinstance(entry, Mapping) else None


def default_readers() -> tuple[EnvReader, ConfigReader]:
    """Hermes's own readers inside Hermes; the process environment alone outside it."""
    if get_env_value is None or load_config_readonly is None:
        return os.environ.get, lambda: None
    return get_env_value, _hermes_plugin_settings


def _text(value: Any) -> str | None:
    """A setting as text, or None when it is not set."""
    if isinstance(value, bool) or not isinstance(value, (str, int, float)):
        return None
    return str(value).strip() or None


@dataclass(frozen=True)
class Settings:
    """What the plugin was given. Holds no token: only where the token is read from."""

    core_url: str | None = None
    workspace: str | None = None
    agent_id: str | None = None
    token_file: Path | None = None
    token_in_env: bool = False
    #: Setting name to reason, for every setting that is missing or unusable.
    problems: dict[str, str] = field(default_factory=dict)
    _env: EnvReader = field(default=os.environ.get, repr=False, compare=False)

    @property
    def configured(self) -> bool:
        return not self.problems

    @property
    def missing(self) -> list[str]:
        return list(self.problems)

    def identity(self) -> tuple[str | None, str | None, str | None, str]:
        """What a client built from these settings depends on. The token is not part of it."""
        return (self.core_url, self.workspace, self.agent_id, str(self.token_file) if self.token_file else "env")

    def require(self) -> None:
        if self.problems:
            raise SettingsError(self.problems)

    def token(self) -> str:
        """The token as it is now. Raises ``SettingsError`` naming the setting, never the value."""
        token, problem = _read_token(self.token_file, self.token_in_env, self._env)
        if problem is not None:
            raise SettingsError({problem[0]: problem[1]})
        assert token is not None
        return token


def _read_token(
    token_file: Path | None, token_in_env: bool, env: EnvReader
) -> tuple[str | None, tuple[str, str] | None]:
    """The token and no problem, or no token and (setting name, reason)."""
    if token_file is not None:
        name, empty = TOKEN_FILE, "names an empty file"
        try:
            with open(token_file, "rb") as handle:
                raw = handle.read(MAX_TOKEN_BYTES + 1)
        except OSError as exc:
            return None, (name, f"names a file that could not be read ({type(exc).__name__})")
        if len(raw) > MAX_TOKEN_BYTES:
            return None, (name, f"names a file larger than {MAX_TOKEN_BYTES} bytes, which is not a token")
        try:
            token = raw.decode("utf-8").strip()
        except UnicodeDecodeError:
            return None, (name, "names a file that is not text")
    elif token_in_env:
        name, empty = TOKEN, "is not set"
        try:
            token = _text(env(TOKEN)) or ""
        except Exception as exc:  # noqa: BLE001 - a scoped secret read may refuse
            return None, (name, f"could not be read ({type(exc).__name__})")
    else:
        return None, (TOKEN_EITHER, "is not set")
    if not token:
        return None, (name, empty)
    if any(ch.isspace() or not ch.isprintable() for ch in token):
        return None, (name, "holds whitespace or control characters, which a token never does")
    return token, None


def _check_core_url(value: str) -> tuple[str | None, str | None]:
    try:
        parts = urlsplit(value)
        host, _port = parts.hostname, parts.port
    except ValueError:
        return None, "is not a URL"
    if parts.scheme not in ("http", "https") or not host:
        return None, "must start with http:// or https:// and name a host"
    if parts.username is not None or parts.password is not None:
        return None, "must not carry a user name or a password"
    if parts.query or parts.fragment:
        return None, "must not carry a query or a fragment"
    return value.rstrip("/"), None


def read_settings(env: EnvReader | None = None, config: ConfigReader | None = None) -> Settings:
    """Read the five settings now. Never raises: what is wrong is in ``Settings.problems``."""
    default_env, default_config = default_readers()
    env = env or default_env
    config = config or default_config
    found: dict[str, str] = {}

    config_error: str | None = None
    try:
        stored = config()
    except Exception as exc:  # noqa: BLE001 - an unreadable config.yaml must not take a route down
        stored, config_error = None, type(exc).__name__
    stored = stored if isinstance(stored, Mapping) else {}
    not_set = "is not set" + (f" (config.yaml could not be read: {config_error})" if config_error else "")

    def read(name: str) -> str | None:
        try:
            value = _text(env(name))
        except Exception as exc:  # noqa: BLE001
            found[name] = f"could not be read ({type(exc).__name__})"
            return None
        if value is not None or name not in CONFIG_NAMES:
            return value
        raw = stored.get(name)
        if isinstance(raw, (list, tuple, Mapping)):
            found[name] = "must be one value in config.yaml, not a list or a mapping"
            return None
        return _text(raw)

    core_url, workspace = read(CORE_URL), read(WORKSPACE)
    token_file_text, agent_id = read(TOKEN_FILE), read(AGENT_ID)
    token_in_env = read(TOKEN) is not None

    if core_url is None:
        found.setdefault(CORE_URL, not_set)
    else:
        core_url, reason = _check_core_url(core_url)
        if reason:
            found[CORE_URL] = reason
    if workspace is None:
        found.setdefault(WORKSPACE, not_set)
    if agent_id is not None and (len(agent_id) > MAX_AGENT_ID_CHARS or any(ch.isspace() for ch in agent_id)):
        found[AGENT_ID] = f"must be at most {MAX_AGENT_ID_CHARS} characters with no whitespace"
        agent_id = None

    token_file: Path | None = None
    if token_file_text is not None and token_in_env:
        found[TOKEN_EITHER] = "are both set; set one of them"
        token_in_env = False
    elif token_file_text is not None:
        token_file = Path(token_file_text).expanduser()
        if not token_file.is_absolute():
            found[TOKEN_FILE] = "must be an absolute path"
            token_file = None
    if not {TOKEN_EITHER, TOKEN_FILE, TOKEN} & set(found):
        _, problem = _read_token(token_file, token_in_env, env)
        if problem is not None:
            found[problem[0]] = problem[1] if problem[0] != TOKEN_EITHER else not_set

    return Settings(
        core_url=core_url,
        workspace=workspace,
        agent_id=agent_id,
        token_file=token_file,
        token_in_env=token_in_env,
        problems={name: found[name] for name in _REPORT_ORDER if name in found},
        _env=env,
    )
