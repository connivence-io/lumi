"""Shared by the Python tests of the plugin. Standard library only.

The plugin's library (``dashboard/lumi_plugin``) and the copied ``lumi_tools`` (``vendor/``)
are imported the way the backend imports them: under a root package whose path is the plugin
directory, so their relative imports resolve inside ``plugins/lumi`` and nowhere else.
"""

from __future__ import annotations

import contextlib
import importlib
import importlib.util
import socket
import sys
import threading
import time
import types
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import ModuleType
from unittest import mock

try:
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
except ImportError:  # not the Python of a Hermes install
    FastAPI = TestClient = None

try:
    import httpx
except ImportError:  # not the Python of a Hermes install
    httpx = None

PLUGIN_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = PLUGIN_DIR.parents[1]
PREFIX = "/api/plugins/lumi"

#: The name Hermes gives the mounted backend module (``hermes_cli/web_server_dashboard.py``).
BACKEND_MODULE = "hermes_dashboard_plugin_lumi"

#: A value shaped like nothing real. Every test that handles a token uses it and then looks for it.
PLACEHOLDER_TOKEN = "placeholder-token-do-not-leak-0123456789"

_ROOT = "lumi_plugin_under_test"


def library(name: str) -> ModuleType:
    """One module of ``dashboard/lumi_plugin``, for the tests of pure code."""
    if _ROOT not in sys.modules:
        root = types.ModuleType(_ROOT)
        root.__path__ = [str(PLUGIN_DIR)]
        sys.modules[_ROOT] = root
    return importlib.import_module(f"{_ROOT}.dashboard.lumi_plugin.{name}")


@contextlib.contextmanager
def library_root(directory: Path, name: str):
    """A root package named ``name`` over another copy of the plugin directory, removed afterwards."""
    root = types.ModuleType(name)
    root.__path__ = [str(directory)]
    sys.modules[name] = root
    try:
        yield name
    finally:
        unload(name)


def needs_httpx(test) -> None:
    """``lumi_tools`` and the forwarder send with httpx, which Hermes pins and plain Python lacks."""
    if httpx is None:
        test.skipTest("needs the Python of a Hermes install (httpx)")


def load_agent_half(test) -> ModuleType:
    """Import the plugin's ``__init__.py`` the way Hermes does (``hermes_cli/plugins_loader.py``,
    ``_load_directory_module``): a package whose path is the plugin directory. Unloaded with the test."""
    needs_httpx(test)
    name = "lumi_agent_half_under_test"
    unload(name)
    spec = importlib.util.spec_from_file_location(
        name, PLUGIN_DIR / "__init__.py", submodule_search_locations=[str(PLUGIN_DIR)]
    )
    module = importlib.util.module_from_spec(spec)
    module.__package__ = name
    module.__path__ = [str(PLUGIN_DIR)]
    sys.modules[name] = module
    test.addCleanup(unload, name)
    spec.loader.exec_module(module)
    return module


def unload(prefix: str) -> None:
    for name in [name for name in sys.modules if name == prefix or name.startswith(prefix + ".")]:
        del sys.modules[name]


def load_backend() -> ModuleType:
    """Import ``dashboard/plugin_api.py`` the way Hermes does: by path, under its module name."""
    unload(BACKEND_MODULE)
    spec = importlib.util.spec_from_file_location(BACKEND_MODULE, PLUGIN_DIR / "dashboard" / "plugin_api.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[BACKEND_MODULE] = module
    spec.loader.exec_module(module)
    return module


OWNER_ID = "11111111-1111-4111-8111-111111111111"
STRANGER_ID = "22222222-2222-4222-8222-222222222222"
WORKSPACE_SLUG = "acme"
AGENT_ID = "acme.ops.scout"


def fake_core(test):
    """A started fake PostgREST with one workspace, stopped with the test.

    It is the fake ``packages/lumi-tools`` ships (``lumi_tools.testing``), read from the repository:
    the copy under ``vendor/`` leaves the test support out. Returns ``(fake, testing module, ids)``.
    """
    source = REPO_ROOT / "packages" / "lumi-tools" / "src"
    if not (source / "lumi_tools" / "testing").is_dir():
        test.skipTest("needs the repository checkout (packages/lumi-tools)")
    if str(source) not in sys.path:
        sys.path.insert(0, str(source))
    testing = importlib.import_module("lumi_tools.testing")
    fake = testing.FakePostgrest()
    fake.start()
    test.addCleanup(fake.stop)
    ids = fake.seed_workspace(slug=WORKSPACE_SLUG, name="Acme", owner_id=OWNER_ID, objects=testing.BOOTSTRAP_OBJECTS)
    return fake, testing, ids


def mounted(test, api: ModuleType):
    """A test client on an app that mounts the backend where Hermes mounts it."""
    app = FastAPI()
    app.include_router(api.router, prefix=PREFIX)
    client = TestClient(app)
    test.addCleanup(client.close)
    return client


def canned_server(test, status: int = 200, body: bytes = b"[]", *, delay: float = 0.0, headers: dict | None = None):
    """A loopback server that gives every request the same answer. Returns ``(base url, requests seen)``.

    For what the fake core does not do: an answer that is not the core's, a slow one, a huge one,
    a redirect.
    """
    seen: list[tuple[str, str, dict[str, str]]] = []

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *args) -> None:
            return

        def _serve(self) -> None:
            length = int(self.headers.get("content-length") or 0)
            if length:
                self.rfile.read(length)
            seen.append((self.command, self.path, {k.lower(): v for k, v in self.headers.items()}))
            if delay:
                time.sleep(delay)
            try:
                self.send_response(status)
                self.send_header("content-type", "application/json")
                self.send_header("content-length", str(len(body)))
                for name, value in (headers or {}).items():
                    self.send_header(name, value)
                self.end_headers()
                self.wfile.write(body)
            except OSError:  # the caller gave up first: that is what a timeout test is for
                self.close_connection = True

        do_GET = do_POST = do_PATCH = do_DELETE = do_PUT = _serve

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    server.daemon_threads = True
    thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True)
    thread.start()
    test.addCleanup(server.server_close)
    test.addCleanup(server.shutdown)
    return f"http://127.0.0.1:{server.server_address[1]}", seen


def closed_port() -> str:
    """The URL of a loopback port nothing listens on."""
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return f"http://127.0.0.1:{probe.getsockname()[1]}"


def use_settings(test, settings_module: ModuleType, env: dict[str, str], config: dict | None = None) -> None:
    """Make ``read_settings()`` of this module read exactly ``env`` and ``config`` until the test ends."""
    real = getattr(settings_module.read_settings, "real", settings_module.read_settings)

    def read_settings():
        return real(env_reader(env), config_reader(config))

    read_settings.real = real
    patcher = mock.patch.object(settings_module, "read_settings", read_settings)
    patcher.start()
    test.addCleanup(patcher.stop)


def env_reader(values: dict[str, str]):
    """An environment for ``read_settings`` that is exactly ``values``."""
    return values.get


def config_reader(values: dict | None):
    """A ``plugins.entries.lumi.settings`` for ``read_settings`` that is exactly ``values``."""
    return lambda: values
