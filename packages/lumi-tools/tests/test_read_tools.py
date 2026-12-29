from __future__ import annotations

import uuid

import pytest

from conftest import AGENT_ID, World
from lumi_tools import LumiCore, LumiError, call_tool
from lumi_tools.testing import BOOTSTRAP_OBJECTS


def _deal(core: LumiCore, name: str, **values: object) -> str:
    return call_tool(core, "record_create", {"object": "deals", "values": {"name": name, **values}})["id"]


def _titles(result: dict) -> list[str]:
    return [record["title"] for record in result["records"]]


def test_workspace_info(world: World, core: LumiCore) -> None:
    info = call_tool(core, "workspace_info")
    assert info["workspace"]["slug"] == world.slug
    assert info["workspace"]["name"] == "Acme"
    assert info["objects"] == ["agents", "contracts", "deals", "decisions", "docs", "journal", "projects", "requests", "tasks"]
    assert info["needs_you"] is True
    assert info["has_decisions"] is True
    assert info["acting"] == {
        "agent_id": AGENT_ID,
        "token_subject": world.owner,
        "recorded_as": f"human:{world.owner}",
        "source_header": "api",
    }


def test_workspace_by_id_and_unknown_workspace(world: World, core: LumiCore) -> None:
    workspace_id = call_tool(core, "workspace_info")["workspace"]["id"]
    with LumiCore(world.base_url, world.token(), workspace_id) as by_id:
        assert call_tool(by_id, "workspace_info")["workspace"]["slug"] == world.slug
    with LumiCore(world.base_url, world.token(), "no-such-workspace") as missing:
        with pytest.raises(LumiError) as refused:
            call_tool(missing, "workspace_info")
    assert refused.value.code == "workspace_not_found"


def test_a_stranger_does_not_see_the_workspace(world: World) -> None:
    with world.core(subject=str(uuid.uuid4())) as stranger:
        with pytest.raises(LumiError) as refused:
            call_tool(stranger, "objects_list")
    assert refused.value.code == "workspace_not_found"


def test_first_run_objects_match_the_onboarding_script(bare_world: World) -> None:
    """On the real backend the objects come from deploy/selfhost/onboarding/registry.mjs."""
    with bare_world.core() as core:
        listed = call_tool(core, "objects_list")["objects"]
    expected = [
        {
            "slug": spec["slug"],
            "name": spec["name"],
            "title_property": spec["primary"],
            "records": 0,
            "properties": {prop["slug"]: prop["type"] for prop in spec["properties"]},
        }
        for spec in sorted(BOOTSTRAP_OBJECTS, key=lambda spec: spec["slug"])
    ]
    assert listed == expected
    assert [list(entry["properties"]) for entry in listed] == [
        [prop["slug"] for prop in spec["properties"]] for spec in sorted(BOOTSTRAP_OBJECTS, key=lambda spec: spec["slug"])
    ]


def test_objects_list_counts_live_records_and_details_one_object(core: LumiCore) -> None:
    kept = _deal(core, "Kept")
    gone = _deal(core, "Gone")
    call_tool(core, "record_archive", {"id": gone})

    counts = {entry["slug"]: entry["records"] for entry in call_tool(core, "objects_list")["objects"]}
    assert counts["deals"] == 1 and counts["tasks"] == 0

    detail = call_tool(core, "objects_list", {"object": "deals"})["objects"]
    assert len(detail) == 1 and detail[0]["records"] == 1
    properties = {prop["slug"]: prop for prop in detail[0]["properties"]}
    assert properties["stage"] == {"slug": "stage", "name": "Stage", "type": "select", "options": ["lead", "won", "lost"]}
    assert properties["owner"] == {"slug": "owner", "name": "Owner", "type": "relation", "relation_to": "agents"}
    assert properties["amount"] == {"slug": "amount", "name": "Amount", "type": "number"}
    assert kept


def test_objects_list_unknown_object(core: LumiCore) -> None:
    with pytest.raises(LumiError) as refused:
        call_tool(core, "objects_list", {"object": "invoices"})
    assert refused.value.code == "unknown_object"
    assert "agents, contracts, deals, decisions, docs, journal, projects, requests, tasks" in refused.value.message


def test_records_search_is_compact_and_ordered(core: LumiCore) -> None:
    first = _deal(core, "Alpha", notes="n" * 500, amount=10)
    second = _deal(core, "Beta", amount=20)

    plain = call_tool(core, "records_search", {"object": "deals"})
    assert plain == {
        "object": "deals",
        "records": [{"id": second, "title": "Beta"}, {"id": first, "title": "Alpha"}],
        "more": False,
    }

    with_fields = call_tool(core, "records_search", {"object": "deals", "fields": ["amount", "notes"]})
    alpha = with_fields["records"][1]
    assert set(alpha) == {"id", "title", "amount", "notes"}
    assert alpha["amount"] == 10
    assert alpha["notes"] == "n" * 200 + "…"


def test_records_search_limit_and_more(core: LumiCore) -> None:
    for index in range(3):
        _deal(core, f"Deal {index}")
    page = call_tool(core, "records_search", {"object": "deals", "limit": 2})
    assert _titles(page) == ["Deal 2", "Deal 1"] and page["more"] is True
    everything = call_tool(core, "records_search", {"object": "deals", "limit": 3})
    assert len(everything["records"]) == 3 and everything["more"] is False


def test_records_search_text(core: LumiCore) -> None:
    _deal(core, "Renewal for Northwind", notes="call back in May")
    _deal(core, 'Odd 100% "quoted", (paren) a_b')
    _deal(core, "Unrelated", contact_email="buyer@northwind.example")

    def search(text: str) -> list[str]:
        return sorted(_titles(call_tool(core, "records_search", {"object": "deals", "text": text})))

    assert search("northwind") == ["Renewal for Northwind", "Unrelated"]
    assert search("CALL BACK") == ["Renewal for Northwind"]
    assert search("100%") == ['Odd 100% "quoted", (paren) a_b']
    assert search('"quoted", (paren)') == ['Odd 100% "quoted", (paren) a_b']
    assert search("a_b") == ['Odd 100% "quoted", (paren) a_b']
    # `_` and `%` are literal characters, not wildcards.
    assert search("axb") == []
    assert search("%") == ['Odd 100% "quoted", (paren) a_b']
    assert search("nothing like this") == []


def test_records_search_filters(core: LumiCore) -> None:
    agent = call_tool(core, "record_create", {"object": "agents", "values": {"name": "Scout"}})["id"]
    _deal(core, "A", stage="lead", amount=5, tags=["vip", "eu"], closed=False, owner=agent)
    _deal(core, "B", stage="won", amount=7, tags=["us"], closed=True, owner=[agent])
    _deal(core, "C", stage="lost")

    def search(filters: dict) -> list[str]:
        return sorted(_titles(call_tool(core, "records_search", {"object": "deals", "filters": filters})))

    assert search({"stage": "won"}) == ["B"]
    assert search({"stage": ["lead", "lost"]}) == ["A", "C"]
    assert search({"amount": 5}) == ["A"]
    assert search({"closed": True}) == ["B"]
    assert search({"amount": None}) == ["C"]
    assert search({"tags": "vip"}) == ["A"]
    assert search({"tags": ["vip", "eu"]}) == ["A"]
    assert search({"tags": ["vip", "us"]}) == []
    assert search({"owner": agent}) == ["A", "B"]
    assert search({"stage": "lead", "closed": False}) == ["A"]
    assert sorted(_titles(call_tool(core, "records_search", {"object": "deals", "text": "a", "filters": {"stage": "lead"}}))) == ["A"]


def test_records_search_refuses_unknown_names(core: LumiCore) -> None:
    for arguments, code in (
        ({"object": "invoices"}, "unknown_object"),
        ({"object": "deals", "filters": {"colour": "red"}}, "unknown_property"),
        ({"object": "deals", "fields": ["colour"]}, "unknown_property"),
        ({"object": "deals", "filters": {"owner_name": "x"}}, "invalid_arguments"),
        ({"object": "deals", "filters": {"stage": {"eq": "won"}}}, "invalid_arguments"),
    ):
        with pytest.raises(LumiError) as refused:
            call_tool(core, "records_search", arguments)
        assert refused.value.code == code, arguments


def test_records_search_hides_archived_unless_asked(core: LumiCore) -> None:
    live = _deal(core, "Live")
    archived = _deal(core, "Archived")
    call_tool(core, "record_archive", {"id": archived})
    assert [r["id"] for r in call_tool(core, "records_search", {"object": "deals"})["records"]] == [live]
    both = call_tool(core, "records_search", {"object": "deals", "include_archived": True})["records"]
    assert {r["id"]: r.get("archived", False) for r in both} == {live: False, archived: True}


def test_record_get(core: LumiCore) -> None:
    record_id = _deal(core, "Alpha", amount=3, notes="long " * 100)
    full = call_tool(core, "record_get", {"id": record_id})
    assert full["id"] == record_id and full["object"] == "deals" and full["title"] == "Alpha"
    assert full["values"] == {"name": "Alpha", "amount": 3, "notes": "long " * 100}
    assert full["created_at"] and full["updated_at"] and "archived_at" not in full

    some = call_tool(core, "record_get", {"id": record_id, "fields": ["amount", "stage"]})
    assert some["values"] == {"amount": 3, "stage": None} and some["title"] == "Alpha"


def test_record_get_refusals(world: World, core: LumiCore) -> None:
    record_id = _deal(core, "Alpha")
    for arguments, code in (
        ({"id": "alpha"}, "invalid_arguments"),
        ({"id": str(uuid.uuid4())}, "not_found"),
        ({"id": record_id, "fields": ["colour"]}, "unknown_property"),
    ):
        with pytest.raises(LumiError) as refused:
            call_tool(core, "record_get", arguments)
        assert refused.value.code == code, arguments


def test_a_record_of_another_workspace_is_not_reachable(world: World, core: LumiCore) -> None:
    """The token's user belongs to both workspaces; the tools still stay inside the configured one."""
    other = world.sibling()
    with other.core() as other_core:
        foreign = call_tool(other_core, "record_create", {"object": "tasks", "values": {"name": "Theirs"}})["id"]
    before = other.record(foreign)
    for name, arguments in (
        ("record_get", {"id": foreign}),
        ("record_update", {"id": foreign, "values": {"name": "Mine"}}),
        ("record_archive", {"id": foreign}),
        ("task_update", {"id": foreign, "title": "Mine"}),
    ):
        with pytest.raises(LumiError) as refused:
            call_tool(core, name, arguments)
        assert refused.value.code == "not_found", name
    assert other.record(foreign) == before


def test_activity_recent(world: World, core: LumiCore) -> None:
    deal = _deal(core, "Alpha")
    call_tool(core, "record_update", {"id": deal, "values": {"stage": "won", "amount": 9}})
    task = call_tool(core, "task_create", {"title": "Follow up"})["id"]
    call_tool(core, "record_archive", {"id": deal})

    # Older events are the workspace's own setup (objects and properties), which the schema logs too.
    events = call_tool(core, "activity_recent", {"limit": 4})["events"]
    assert [(e["action"], e["object"], e["record_id"]) for e in events] == [
        ("update", "deals", deal),
        ("create", "tasks", task),
        ("update", "deals", deal),
        ("create", "deals", deal),
    ]
    assert all(e["actor"] == f"human:{world.owner}" for e in events)
    assert events[0]["archived"] is True and events[0]["title"] == "Alpha"
    assert sorted(events[2]["changed"]) == ["amount", "stage"]
    assert all(set(e) <= {"at", "actor", "action", "object", "record_id", "title", "changed", "archived", "source"} for e in events)

    assert [e["record_id"] for e in call_tool(core, "activity_recent", {"record_id": task})["events"]] == [task]
    assert len(call_tool(core, "activity_recent", {"object": "deals"})["events"]) == 3
    assert len(call_tool(core, "activity_recent", {"limit": 2})["events"]) == 2
    with pytest.raises(LumiError) as refused:
        call_tool(core, "activity_recent", {"object": "invoices"})
    assert refused.value.code == "unknown_object"
