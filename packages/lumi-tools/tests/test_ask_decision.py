# Modified for the standalone source preview; see CHANGES.md.
"""ask_decision writes a first-class decision: a record of the `decisions` object, spec-decision-object-v0."""

from __future__ import annotations

import uuid

import pytest

from conftest import AGENT_ID, World
from lumi_tools import LumiCore, LumiError, call_tool


def test_ask_decision_writes_the_question_the_recommendation_and_the_choices(world: World, core: LumiCore) -> None:
    task = call_tool(core, "task_create", {"title": "Renew Northwind"})["id"]
    decided = call_tool(
        core,
        "ask_decision",
        {
            "question": "  Offer Northwind the annual discount?  ",
            "recommendation": "Yes, 15% — they asked twice and the renewal is at risk",
            "choices": ["Yes, 10%", "Yes, 15%", "No"],
            "owner": "demo",
            "deadline": "2026-12-12",
            "detail": "Last year they paid **full price**.",
            "about": task,
        },
    )
    assert decided["status"] == "open" and decided["asked_by"] == AGENT_ID
    assert decided["question"] == "Offer Northwind the annual discount?"
    assert decided["recommendation"].startswith("Yes, 15%")
    assert set(decided) == {"id", "status", "question", "recommendation", "asked_by", "next"}

    stored = world.record(decided["id"])
    assert stored["values"] == {
        "question": "Offer Northwind the annual discount?",
        "recommendation": "Yes, 15% — they asked twice and the renewal is at risk",
        "status": "open",
        "asked_by": AGENT_ID,
        "choices": "Yes, 10%\nYes, 15%\nNo",
        "owner": "demo",
        "deadline": "2026-12-12",
        "detail": "Last year they paid **full price**.",
        "about": task,
    }
    assert [e["entity_type"] for e in world.activity(decided["id"])] == ["decisions"]


def test_ask_decision_minimal(world: World, core: LumiCore) -> None:
    decided = call_tool(core, "ask_decision", {"question": "Which region first?", "recommendation": "EU — the traffic is there"})
    assert world.record(decided["id"])["values"] == {
        "question": "Which region first?",
        "recommendation": "EU — the traffic is there",
        "status": "open",
        "asked_by": AGENT_ID,
    }


def test_the_answer_and_the_reason_come_back_through_record_get(world: World, core: LumiCore) -> None:
    decided = call_tool(
        core,
        "ask_decision",
        {"question": "Which region first?", "recommendation": "EU", "choices": ["EU", "US"]},
    )
    # The human answers in the app: same record, answer, reason and status set.
    with world.core(agent_id=None) as human:
        call_tool(
            human,
            "record_update",
            {
                "id": decided["id"],
                "values": {
                    "status": "answered",
                    "answer": "EU",
                    "reason": "cheaper latency",
                    "decided_at": "2026-12-06",
                    "decided_by": "demo",
                },
            },
        )
    read = call_tool(core, "record_get", {"id": decided["id"], "fields": ["status", "answer", "reason"]})
    assert read["values"] == {"status": "answered", "answer": "EU", "reason": "cheaper latency"}
    open_items = call_tool(core, "records_search", {"object": "decisions", "filters": {"status": "open"}})
    assert open_items["records"] == []


def test_ask_decision_needs_to_know_the_agent(world: World) -> None:
    with world.core(agent_id=None) as anonymous:
        with pytest.raises(LumiError) as refused:
            call_tool(anonymous, "ask_decision", {"question": "Who am I?", "recommendation": "Someone"})
    assert refused.value.code == "agent_id_required"
    assert world.record_count() == 0


def test_ask_decision_without_a_decisions_object_changes_nothing(bare_world: World) -> None:
    bare_world.drop_object("decisions")
    with bare_world.core() as core:
        with pytest.raises(LumiError) as refused:
            call_tool(core, "ask_decision", {"question": "Anyone there?", "recommendation": "Knock twice"})
        assert refused.value.code == "decisions_unavailable"
        assert "no 'decisions' object" in refused.value.message
        info = call_tool(core, "workspace_info")
    assert info["has_decisions"] is False
    assert bare_world.record_count() == 0


@pytest.mark.parametrize(
    ("arguments", "code"),
    [
        ({"question": "", "recommendation": "x"}, "invalid_arguments"),
        ({"question": "x"}, "invalid_arguments"),
        ({"question": "x", "recommendation": ""}, "invalid_arguments"),
        ({"question": "two\nlines", "recommendation": "x"}, "invalid_value"),
        ({"question": "x", "recommendation": "two\nlines"}, "invalid_value"),
        ({"question": "x", "recommendation": "y", "choices": "yes or no"}, "invalid_arguments"),
        ({"question": "x", "recommendation": "y", "choices": ["yes", ""]}, "invalid_arguments"),
        ({"question": "x", "recommendation": "y", "choices": ["yes\nno"]}, "invalid_value"),
        ({"question": "x", "recommendation": "y", "deadline": "next week"}, "invalid_value"),
        ({"question": "x", "recommendation": "y", "about": "the task"}, "invalid_arguments"),
        ({"question": "x", "recommendation": "y", "about": str(uuid.uuid4())}, "not_found"),
    ],
)
def test_ask_decision_refusals_write_nothing(world: World, core: LumiCore, arguments: dict, code: str) -> None:
    with pytest.raises(LumiError) as refused:
        call_tool(core, "ask_decision", arguments)
    assert refused.value.code == code
    assert world.record_count() == 0
