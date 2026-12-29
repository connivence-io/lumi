from __future__ import annotations

import socket
from pathlib import Path

import httpx
import pytest

from conftest import World
from lumi_tools import LumiCore, LumiError, call_tool, invoke_tool
from lumi_tools.core import token_claims


def test_a_bad_token_is_unauthorized(world: World) -> None:
    for token in ("not-a-jwt", world.token(ttl=-600)):
        with LumiCore(world.base_url, token, world.slug) as core:
            ok, payload = invoke_tool(core, "workspace_info")
        assert ok is False and payload["error"]["code"] == "unauthorized"
        assert token not in str(payload)


def test_the_token_is_read_for_every_request(fake_world: World, tmp_path: Path) -> None:
    """A token file that is rewritten (the gateway's sessions last an hour) needs no restart."""
    token_file = tmp_path / "token"
    token_file.write_text(fake_world.token(ttl=-600))
    with LumiCore(fake_world.base_url, lambda: token_file.read_text(), fake_world.slug) as core:
        with pytest.raises(LumiError) as expired:
            call_tool(core, "workspace_info")
        assert expired.value.code == "unauthorized"
        token_file.write_text(fake_world.token() + "\n")
        assert call_tool(core, "workspace_info")["workspace"]["slug"] == fake_world.slug


def test_token_provider_failures_do_not_leak(fake_world: World, tmp_path: Path) -> None:
    missing = tmp_path / "secret-path-name"
    with LumiCore(fake_world.base_url, lambda: missing.read_text(), fake_world.slug) as core:
        ok, payload = invoke_tool(core, "workspace_info")
    assert ok is False and payload["error"]["code"] == "not_configured"
    assert "secret-path-name" not in str(payload)

    with LumiCore(fake_world.base_url, "   ", fake_world.slug) as core:
        ok, payload = invoke_tool(core, "workspace_info")
    assert payload["error"] == {"code": "not_configured", "message": "The token is empty."}


def test_constructor_refuses_bad_configuration() -> None:
    for arguments in (
        {"base_url": "localhost:3000", "workspace": "acme"},
        {"base_url": "", "workspace": "acme"},
        {"base_url": "http://127.0.0.1:3000", "workspace": "  "},
        {"base_url": "http://127.0.0.1:3000", "workspace": "acme", "agent_id": "two words"},
        {"base_url": "http://127.0.0.1:3000", "workspace": "acme", "agent_id": "x" * 300},
    ):
        with pytest.raises(LumiError) as refused:
            LumiCore(token_provider="t", **arguments)
        assert refused.value.code == "not_configured"


def test_core_unreachable() -> None:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    with LumiCore(f"http://127.0.0.1:{port}", "token", "acme", timeout=2) as core:
        ok, payload = invoke_tool(core, "workspace_info")
    assert ok is False and payload["error"]["code"] == "unreachable"


@pytest.mark.parametrize(
    ("status", "body", "code"),
    [
        (401, {"code": "PGRST301", "message": "JWSError JWSInvalidSignature"}, "unauthorized"),
        (403, {"code": "42501", "message": "permission denied for table workspace_records"}, "forbidden"),
        (409, {"code": "23505", "message": "duplicate key value"}, "conflict"),
        (400, {"code": "PGRST100", "message": "failed to parse filter"}, "core_error"),
        (503, "upstream down", "core_error"),
    ],
)
def test_core_errors_are_mapped(status: int, body: object, code: str) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(status, json=body) if isinstance(body, dict) else httpx.Response(status, text=body)

    with LumiCore("http://core.test", "token", "acme", transport=httpx.MockTransport(handler)) as core:
        with pytest.raises(LumiError) as refused:
            core.select("workspaces", [("select", "id")])
    assert refused.value.code == code
    assert str(status) in refused.value.message or code != "core_error"


@pytest.mark.parametrize(
    "answer",
    [
        {"status_code": 200, "text": "<!doctype html><html><body>Lumi admin</body></html>"},
        {"status_code": 200, "json": {"status": "ok"}},
        {"status_code": 204},
    ],
    ids=["html", "json-object", "empty"],
)
def test_a_url_that_is_not_postgrest_is_a_clear_error(answer: dict) -> None:
    """A core URL that points at the admin app answers 200 with a page: say so, do not crash or guess."""

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(**answer)

    with LumiCore("http://core.test", "token", "acme", transport=httpx.MockTransport(handler)) as core:
        ok, payload = invoke_tool(core, "workspace_info")
        assert ok is False and payload["error"]["code"] == "core_error"
        assert "not the way PostgREST answers" in payload["error"]["message"] and "/rest/v1" in payload["error"]["hint"]
        for call in (
            lambda: core.count("workspace_records", [("object_id", "eq.x")]),
            lambda: core.insert("workspace_records", {"values": {}}, select="id"),
            lambda: core.update("workspace_records", [("id", "eq.x")], {"values": {}}, select="id"),
        ):
            with pytest.raises(LumiError) as refused:
                call()
            assert refused.value.code == "core_error"


def test_a_base_url_with_a_path_is_kept() -> None:
    """The self-host gateway serves PostgREST under /rest/v1."""
    seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request.url.path)
        return httpx.Response(200, json=[{"id": "w", "slug": "acme", "name": "Acme"}])

    with LumiCore("http://core.test/rest/v1/", "token", "acme", transport=httpx.MockTransport(handler)) as core:
        assert core.workspace()["slug"] == "acme"
    assert seen == ["/rest/v1/workspaces"]


def test_update_without_a_filter_is_refused() -> None:
    def handler(request: httpx.Request) -> httpx.Response:  # pragma: no cover - must not be reached
        raise AssertionError("no request expected")

    with LumiCore("http://core.test", "token", "acme", transport=httpx.MockTransport(handler)) as core:
        with pytest.raises(LumiError):
            core.update("workspace_records", [], {"values": {}}, select="id")


def test_on_write_hears_each_change_and_cannot_break_one(fake_world: World) -> None:
    heard: list[dict] = []

    def listener(event: dict) -> None:
        heard.append(event)
        raise RuntimeError("listener bug")

    with fake_world.core(on_write=listener) as core:
        task = call_tool(core, "task_create", {"title": "Ship"})["id"]
        call_tool(core, "task_update", {"id": task, "status": "done"})
        call_tool(core, "task_update", {"id": task, "status": "done"})
        call_tool(core, "record_get", {"id": task})
        call_tool(core, "record_archive", {"id": task})
    assert heard == [
        {"action": "create", "object": "tasks", "record_id": task},
        {"action": "update", "object": "tasks", "record_id": task},
        {"action": "archive", "object": "tasks", "record_id": task},
    ]


def test_token_claims_reads_without_verifying(fake_world: World) -> None:
    assert token_claims(fake_world.token())["sub"] == fake_world.owner
    assert token_claims("opaque") == {} and token_claims("a.b.c") == {}
