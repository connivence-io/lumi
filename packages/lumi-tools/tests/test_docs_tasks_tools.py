from __future__ import annotations

import uuid

import pytest

from conftest import World
from lumi_tools import LumiCore, LumiError, call_tool

# -- docs ---------------------------------------------------------------------------------------


def test_doc_put_creates_then_doc_get_reads(world: World, core: LumiCore) -> None:
    body = "# Launch plan\n\n- [ ] ship\n- [ ] tell people\n" + "line\n" * 400
    created = call_tool(core, "doc_put", {"title": "Launch Plan: Q1!", "body": body, "status": "draft"})
    assert created["created"] is True and created["slug"] == "launch-plan-q1" and created["object"] == "docs"
    assert set(created) == {"id", "object", "title", "updated_at", "slug", "created"}
    assert world.record(created["id"])["values"] == {
        "title": "Launch Plan: Q1!",
        "slug": "launch-plan-q1",
        "status": "draft",
        "body": body,
    }

    by_slug = call_tool(core, "doc_get", {"doc": "launch-plan-q1"})
    assert by_slug["body"] == body and by_slug["title"] == "Launch Plan: Q1!" and by_slug["status"] == "draft"
    assert call_tool(core, "doc_get", {"doc": created["id"]}) == by_slug


def test_doc_put_replaces_the_body_and_keeps_the_rest(world: World, core: LumiCore) -> None:
    created = call_tool(core, "doc_put", {"title": "Plan", "body": "v1", "status": "draft"})

    by_slug = call_tool(core, "doc_put", {"doc": "plan", "body": "v2"})
    assert by_slug["created"] is False and by_slug["id"] == created["id"] and by_slug["changed"] == ["body"]
    assert world.record(created["id"])["values"] == {"title": "Plan", "slug": "plan", "status": "draft", "body": "v2"}

    by_id = call_tool(core, "doc_put", {"doc": created["id"], "body": "v3", "title": "The plan", "status": "published"})
    assert sorted(by_id["changed"]) == ["body", "status", "title"]
    assert world.record(created["id"])["values"] == {"title": "The plan", "slug": "plan", "status": "published", "body": "v3"}
    assert world.record_count() == 1


def test_doc_put_with_a_new_slug_creates_that_doc(world: World, core: LumiCore) -> None:
    created = call_tool(core, "doc_put", {"doc": "runbook", "title": "On-call runbook", "body": "steps"})
    assert created["created"] is True and created["slug"] == "runbook"
    assert call_tool(core, "doc_get", {"doc": "runbook"})["title"] == "On-call runbook"


def test_doc_put_refusals_write_nothing(world: World, core: LumiCore) -> None:
    call_tool(core, "doc_put", {"title": "Plan", "body": "v1"})
    for arguments, code in (
        ({"body": "no title"}, "invalid_arguments"),
        ({"doc": "missing-doc", "body": "no title"}, "invalid_arguments"),
        ({"doc": str(uuid.uuid4()), "body": "x", "title": "x"}, "not_found"),
        ({"doc": "Not A Slug", "title": "x", "body": "x"}, "invalid_value"),
        # Same title, so the same derived slug: refused instead of silently creating a twin.
        ({"title": "Plan", "body": "v2"}, "conflict"),
    ):
        with pytest.raises(LumiError) as refused:
            call_tool(core, "doc_put", arguments)
        assert refused.value.code == code, arguments
    assert world.record_count() == 1
    assert call_tool(core, "doc_get", {"doc": "plan"})["body"] == "v1"


def test_doc_get_missing(core: LumiCore) -> None:
    for ref in ("nope", str(uuid.uuid4())):
        with pytest.raises(LumiError) as refused:
            call_tool(core, "doc_get", {"doc": ref})
        assert refused.value.code == "not_found"


def test_doc_get_does_not_read_other_objects(core: LumiCore) -> None:
    task = call_tool(core, "task_create", {"title": "Not a doc"})["id"]
    with pytest.raises(LumiError) as refused:
        call_tool(core, "doc_get", {"doc": task})
    assert refused.value.code == "not_found"


def test_an_archived_doc_frees_its_slug(world: World, core: LumiCore) -> None:
    first = call_tool(core, "doc_put", {"title": "Plan", "body": "old"})
    call_tool(core, "record_archive", {"id": first["id"]})
    second = call_tool(core, "doc_put", {"title": "Plan", "body": "new"})
    assert second["created"] is True and second["id"] != first["id"]
    assert call_tool(core, "doc_get", {"doc": "plan"})["body"] == "new"
    assert call_tool(core, "doc_get", {"doc": first["id"]})["archived_at"]


# -- tasks --------------------------------------------------------------------------------------


def test_task_create(world: World, core: LumiCore) -> None:
    created = call_tool(core, "task_create", {"title": "Call Northwind", "status": "todo", "body": "ask about renewal", "values": {"slug": "call-northwind"}})
    assert created["object"] == "tasks" and created["title"] == "Call Northwind" and created["status"] == "todo"
    assert world.record(created["id"])["values"] == {
        "name": "Call Northwind",
        "status": "todo",
        "body": "ask about renewal",
        "slug": "call-northwind",
    }
    minimal = call_tool(core, "task_create", {"title": "Just a title"})
    assert world.record(minimal["id"])["values"] == {"name": "Just a title"} and minimal["status"] is None


def test_task_create_refusals(world: World, core: LumiCore) -> None:
    for arguments, code in (
        ({"title": "x", "values": {"priority": "high"}}, "unknown_property"),
        ({"title": "x", "values": {"body": 3}}, "invalid_value"),
        ({"title": ""}, "invalid_arguments"),
        ({"status": "todo"}, "invalid_arguments"),
    ):
        with pytest.raises(LumiError) as refused:
            call_tool(core, "task_create", arguments)
        assert refused.value.code == code, arguments
    assert world.record_count() == 0


def test_task_update_changes_only_what_is_given(world: World, core: LumiCore) -> None:
    task = call_tool(core, "task_create", {"title": "Call Northwind", "status": "todo", "body": "context"})["id"]

    done = call_tool(core, "task_update", {"id": task, "status": "done"})
    assert done["changed"] == ["status"]
    assert world.record(task)["values"] == {"name": "Call Northwind", "status": "done", "body": "context"}

    renamed = call_tool(core, "task_update", {"id": task, "title": "Call Northwind again", "values": {"slug": "call-again"}})
    assert sorted(renamed["changed"]) == ["name", "slug"] and renamed["title"] == "Call Northwind again"
    assert world.record(task)["values"] == {"name": "Call Northwind again", "status": "done", "body": "context", "slug": "call-again"}


def test_task_update_refusals(world: World, core: LumiCore) -> None:
    task = call_tool(core, "task_create", {"title": "Ship", "status": "todo"})["id"]
    doc = call_tool(core, "doc_put", {"title": "Plan", "body": "x"})["id"]
    before = (world.record(task), world.record(doc))
    for arguments, code in (
        ({"id": doc, "status": "done"}, "wrong_object"),
        ({"id": task}, "invalid_arguments"),
        ({"id": task, "values": {"priority": "high"}}, "unknown_property"),
        ({"id": task, "status": "archived"}, "invalid_value"),
        ({"id": str(uuid.uuid4()), "status": "done"}, "not_found"),
    ):
        with pytest.raises(LumiError) as refused:
            call_tool(core, "task_update", arguments)
        assert refused.value.code == code, arguments
    assert (world.record(task), world.record(doc)) == before
