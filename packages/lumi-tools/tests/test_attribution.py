"""Who a write is recorded as.

The schema decides the actor in `private.activity_log_mutation`: the JWT subject, as a human. These
tests pin that the tools add nothing of their own on top, and that `workspace_info` tells the
agent the same thing the database then records. The README section "Attribution" has the gap.
"""

from __future__ import annotations

import pytest

from conftest import AGENT_ID, World
from lumi_tools import LumiCore, LumiError, call_tool
from lumi_tools.core import SOURCE_HEADER


def _write_with_every_tool(core: LumiCore) -> dict[str, str]:
    """One record per write tool. Returns tool name to record id."""
    record = call_tool(core, "record_create", {"object": "deals", "values": {"name": "Alpha"}})["id"]
    updated = call_tool(core, "record_create", {"object": "deals", "values": {"name": "Beta"}})["id"]
    call_tool(core, "record_update", {"id": updated, "values": {"stage": "won"}})
    archived = call_tool(core, "record_create", {"object": "deals", "values": {"name": "Gamma"}})["id"]
    call_tool(core, "record_archive", {"id": archived})
    doc = call_tool(core, "doc_put", {"title": "Plan", "body": "v1"})["id"]
    call_tool(core, "doc_put", {"doc": "plan", "body": "v2"})
    task = call_tool(core, "task_create", {"title": "Ship"})["id"]
    call_tool(core, "task_update", {"id": task, "status": "done"})
    request = call_tool(core, "ask_human", {"question": "Ship it?"})["id"]
    return {
        "record_create": record,
        "record_update": updated,
        "record_archive": archived,
        "doc_put": doc,
        "task_update": task,
        "ask_human": request,
    }


def test_every_write_is_recorded_under_the_token_user(world: World, core: LumiCore) -> None:
    acting = call_tool(core, "workspace_info")["acting"]
    assert acting["recorded_as"] == f"human:{world.owner}"

    written = _write_with_every_tool(core)
    expected_events = {"record_create": 1, "record_update": 2, "record_archive": 2, "doc_put": 2, "task_update": 2, "ask_human": 1}
    for tool, record_id in written.items():
        events = world.activity(record_id)
        assert len(events) == expected_events[tool], tool
        for event in events:
            assert f"{event['actor_kind']}:{event['actor_id']}" == acting["recorded_as"], tool
            assert event["origin"] == "human", tool


def test_the_actor_follows_the_token_not_the_agent_id(world: World) -> None:
    """Two harnesses with the same agent id but different members' tokens are two different actors."""
    member = world.add_member("member")
    with world.core() as as_owner, world.core(subject=member) as as_member:
        first = call_tool(as_owner, "task_create", {"title": "By the owner's token"})["id"]
        second = call_tool(as_member, "task_create", {"title": "By the member's token"})["id"]
        call_tool(as_member, "task_update", {"id": first, "status": "done"})
        assert call_tool(as_member, "workspace_info")["acting"]["recorded_as"] == f"human:{member}"
    assert [(e["actor_kind"], e["actor_id"]) for e in world.activity(first)] == [("human", world.owner), ("human", member)]
    assert [(e["actor_kind"], e["actor_id"]) for e in world.activity(second)] == [("human", member)]


def test_the_agent_id_is_stored_only_where_the_schema_has_a_field_for_it(world: World, core: LumiCore) -> None:
    written = _write_with_every_tool(core)
    for tool, record_id in written.items():
        stored = world.record(record_id)
        events = world.activity(record_id)
        mentions = AGENT_ID in str(stored) or AGENT_ID in str(events)
        assert mentions == (tool == "ask_human"), tool
    assert world.record(written["ask_human"])["values"]["asked_by"] == AGENT_ID


def test_the_channel_header_is_not_recorded_today(world: World) -> None:
    """`x-lumi-source: mcp` is sent, and the schema stores `sql`: its pre-request hook keeps only `ui`.

    If this fails, the schema started recording the channel. Update the README section "Attribution".
    """
    with world.core(source="mcp") as core:
        record_id = call_tool(core, "task_create", {"title": "From an MCP client"})["id"]
        listed = call_tool(core, "activity_recent", {"record_id": record_id})["events"]
    assert [e["source"] for e in world.activity(record_id)] == ["sql"]
    assert listed[0]["source"] == "sql" and listed[0]["actor"] == f"human:{world.owner}"


def test_a_token_without_a_user_is_reported_and_sees_nothing(world: World) -> None:
    with world.core(subject=None) as core:
        assert core.acting()["recorded_as"] == "system:al1" and core.acting()["token_subject"] is None
        with pytest.raises(LumiError) as refused:
            call_tool(core, "workspace_info")
    assert refused.value.code == "workspace_not_found"


def test_a_token_needs_the_authenticated_role(world: World) -> None:
    """The member's user id alone is not enough: without `role: authenticated` no policy applies."""
    with LumiCore(world.base_url, world.token(role="anon"), world.slug, agent_id=AGENT_ID) as core:
        with pytest.raises(LumiError) as refused:
            call_tool(core, "workspace_info")
    assert refused.value.code == "workspace_not_found"


# -- what goes over the wire (fake only) --------------------------------------------------------


@pytest.mark.parametrize("source", ["api", "mcp", "agent"])
def test_writes_carry_the_token_and_the_existing_source_header(fake_world: World, source: str) -> None:
    token = fake_world.token()
    with LumiCore(fake_world.base_url, token, fake_world.slug, agent_id=AGENT_ID, source=source) as core:
        _write_with_every_tool(core)
    requests = fake_world.fake.requests
    writes = fake_world.fake.writes()
    assert len(writes) == 10
    for request in requests:
        assert request.headers["authorization"] == f"Bearer {token}"
        assert request.headers.get(SOURCE_HEADER) == (source if request.is_write else None)


def test_no_second_identity_mechanism_is_invented(fake_world: World) -> None:
    """Only headers the schema already knows: no agent header, no actor header, no claim rewriting."""
    with fake_world.core(source="mcp") as core:
        _write_with_every_tool(core)
    transport_headers = {"host", "accept", "accept-encoding", "connection", "user-agent", "content-length", "content-type"}
    for request in fake_world.fake.requests:
        assert set(request.headers) - transport_headers <= {"authorization", "prefer", SOURCE_HEADER}
        assert AGENT_ID not in str(request.headers)


def test_the_source_must_be_a_channel_this_library_may_claim(fake_world: World) -> None:
    for source in ("ui", "sql", "system", "cli"):
        with pytest.raises(LumiError) as refused:
            LumiCore(fake_world.base_url, fake_world.token(), fake_world.slug, source=source)
        assert refused.value.code == "not_configured"
