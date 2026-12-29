# Modified for the standalone source preview; see CHANGES.md.
"""ask_human writes a "Needs you" item: a record of the `requests` object, the original interface specification section 10."""

from __future__ import annotations

import uuid

import pytest

from conftest import AGENT_ID, World
from lumi_tools import LumiCore, LumiError, call_tool


def test_ask_human_writes_the_question_the_choices_and_the_asking_agent(world: World, core: LumiCore) -> None:
    task = call_tool(core, "task_create", {"title": "Renew Northwind"})["id"]
    asked = call_tool(
        core,
        "ask_human",
        {
            "question": "  Offer Northwind the annual discount?  ",
            "choices": ["Yes, 10%", "Yes, 15%", "No"],
            "detail": "They asked twice. Last year they paid **full price**.",
            "about": task,
        },
    )
    assert asked["status"] == "open" and asked["asked_by"] == AGENT_ID
    assert asked["title"] == "Offer Northwind the annual discount?"
    assert set(asked) == {"id", "status", "title", "asked_by", "next"}

    stored = world.record(asked["id"])
    assert stored["values"] == {
        "title": "Offer Northwind the annual discount?",
        "kind": "question",
        "status": "open",
        "asked_by": AGENT_ID,
        "choices": "Yes, 10%\nYes, 15%\nNo",
        "detail": "They asked twice. Last year they paid **full price**.",
        "about": task,
    }
    assert [e["entity_type"] for e in world.activity(asked["id"])] == ["requests"]


def test_ask_human_minimal_and_approval(world: World, core: LumiCore) -> None:
    question = call_tool(core, "ask_human", {"question": "Which region first?"})
    assert world.record(question["id"])["values"] == {
        "title": "Which region first?",
        "kind": "question",
        "status": "open",
        "asked_by": AGENT_ID,
    }
    approval = call_tool(core, "ask_human", {"question": "Send the invoice?", "kind": "approval"})
    assert world.record(approval["id"])["values"]["kind"] == "approval"


def test_the_answer_comes_back_through_record_get(world: World, core: LumiCore) -> None:
    asked = call_tool(core, "ask_human", {"question": "Which region first?", "choices": ["EU", "US"]})
    # The human answers in the app: same record, status and answer set.
    with world.core(agent_id=None) as human:
        call_tool(human, "record_update", {"id": asked["id"], "values": {"status": "answered", "answer": "EU"}})
    read = call_tool(core, "record_get", {"id": asked["id"], "fields": ["status", "answer"]})
    assert read["values"] == {"status": "answered", "answer": "EU"}
    open_items = call_tool(core, "records_search", {"object": "requests", "filters": {"status": "open"}})
    assert open_items["records"] == []


def test_ask_human_needs_to_know_the_agent(world: World) -> None:
    with world.core(agent_id=None) as anonymous:
        with pytest.raises(LumiError) as refused:
            call_tool(anonymous, "ask_human", {"question": "Who am I?"})
    assert refused.value.code == "agent_id_required"
    assert world.record_count() == 0


def test_ask_human_without_a_requests_object_changes_nothing(bare_world: World) -> None:
    """Never an implicit schema change: the missing object is reported, not created.

    First-run creates `requests`, so the premise is a workspace it was removed from.
    """
    bare_world.drop_object("requests")
    with bare_world.core() as core:
        with pytest.raises(LumiError) as refused:
            call_tool(core, "ask_human", {"question": "Anyone there?"})
        assert refused.value.code == "needs_you_unavailable"
        assert "no 'requests' object" in refused.value.message
        info = call_tool(core, "workspace_info")
    assert info["needs_you"] is False
    assert info["has_decisions"] is True
    assert info["objects"] == ["agents", "decisions", "docs", "journal", "projects", "tasks"]
    assert bare_world.record_count() == 0


@pytest.mark.parametrize(
    ("arguments", "code"),
    [
        ({"question": ""}, "invalid_arguments"),
        ({}, "invalid_arguments"),
        ({"question": "x", "kind": "poll"}, "invalid_arguments"),
        ({"question": "x", "choices": "yes or no"}, "invalid_arguments"),
        ({"question": "x", "choices": ["yes", ""]}, "invalid_arguments"),
        ({"question": "x", "choices": ["yes\nno"]}, "invalid_value"),
        ({"question": "x", "about": "the task"}, "invalid_arguments"),
        ({"question": "x", "about": str(uuid.uuid4())}, "not_found"),
    ],
)
def test_ask_human_refusals_write_nothing(world: World, core: LumiCore, arguments: dict, code: str) -> None:
    with pytest.raises(LumiError) as refused:
        call_tool(core, "ask_human", arguments)
    assert refused.value.code == code
    assert world.record_count() == 0
