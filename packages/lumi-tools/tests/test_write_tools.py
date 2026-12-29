# Modified for the standalone source preview; see CHANGES.md.
from __future__ import annotations

import uuid
from datetime import datetime

import pytest

from conftest import EXTRA_OBJECTS, World, new_world
from lumi_tools import LumiCore, LumiError, call_tool, tools
from lumi_tools.testing import FakePostgrest


def _create(core: LumiCore, obj: str, **values: object) -> str:
    return call_tool(core, "record_create", {"object": obj, "values": values})["id"]


def _when(stamp: str) -> datetime:
    return datetime.fromisoformat(stamp.replace("Z", "+00:00"))


# -- record_create ------------------------------------------------------------------------------


def test_record_create(world: World, core: LumiCore) -> None:
    agent = _create(core, "agents", name="Scout")
    values = {
        "name": "Northwind renewal",
        "stage": "lead",
        "amount": 1200.5,
        "tags": ["vip", "eu"],
        "closed": False,
        "due": "2026-12-01",
        "contact_email": "buyer@northwind.example",
        "owner": agent,
        "notes": "first call went well",
    }
    receipt = call_tool(core, "record_create", {"object": "deals", "values": values})
    assert set(receipt) == {"id", "object", "title", "updated_at"}
    assert receipt["object"] == "deals" and receipt["title"] == "Northwind renewal"

    stored = world.record(receipt["id"])
    assert stored["values"] == values
    assert stored["archived_at"] is None
    assert [(e["action"], e["entity_type"]) for e in world.activity(receipt["id"])] == [("create", "deals")]


def test_record_create_drops_nulls(world: World, core: LumiCore) -> None:
    record_id = _create(core, "deals", name="Alpha", stage=None)
    assert world.record(record_id)["values"] == {"name": "Alpha"}


@pytest.mark.parametrize(
    ("arguments", "code", "says"),
    [
        ({"object": "invoices", "values": {"name": "x"}}, "unknown_object", "no object 'invoices'"),
        ({"object": "deals", "values": {"name": "x", "colour": "red"}}, "unknown_property", "Properties: name, stage"),
        ({"object": "deals", "values": {"name": "x", "Stage": "lead"}}, "unknown_property", "'Stage'"),
        ({"object": "deals", "values": {"name": "x", "amount": "12"}}, "invalid_value", "'amount' expects a number"),
        ({"object": "deals", "values": {"name": "x", "amount": True}}, "invalid_value", "'amount' expects a number"),
        ({"object": "deals", "values": {"name": "x", "stage": "maybe"}}, "invalid_value", "must be one of: lead, won, lost"),
        ({"object": "deals", "values": {"name": "x", "tags": "vip"}}, "invalid_value", "'tags' expects a list"),
        ({"object": "deals", "values": {"name": "x", "tags": ["vip", "asia"]}}, "invalid_value", "unknown options ['asia']"),
        ({"object": "deals", "values": {"name": "x", "closed": "yes"}}, "invalid_value", "'closed' expects true or false"),
        ({"object": "deals", "values": {"name": "x", "due": "next week"}}, "invalid_value", "'due' expects an ISO date"),
        ({"object": "deals", "values": {"name": "x", "owner": "scout"}}, "invalid_value", "'owner' expects a record id"),
        ({"object": "deals", "values": {"name": "x", "owner_name": "Scout"}}, "invalid_value", "is a lookup"),
        ({"object": "deals", "values": {"name": 7}}, "invalid_value", "'name' expects text"),
        ({"object": "deals", "values": {"stage": "lead"}}, "invalid_value", "needs its title property 'name'"),
        ({"object": "deals", "values": {"name": "   "}}, "invalid_value", "needs its title property 'name'"),
        ({"object": "deals", "values": {}}, "invalid_arguments", "values is empty"),
    ],
)
def test_record_create_refusals_write_nothing(world: World, core: LumiCore, arguments: dict, code: str, says: str) -> None:
    with pytest.raises(LumiError) as refused:
        call_tool(core, "record_create", arguments)
    assert refused.value.code == code
    assert says in refused.value.message
    assert world.record_count() == 0


def test_validation_reports_every_bad_property_at_once(core: LumiCore) -> None:
    with pytest.raises(LumiError) as refused:
        call_tool(core, "record_create", {"object": "deals", "values": {"name": "x", "amount": "1", "closed": 1}})
    assert set(refused.value.details["properties"]) == {"amount", "closed"}


def test_record_create_duplicate_slug(world: World, core: LumiCore) -> None:
    _create(core, "tasks", name="First", slug="launch")
    with pytest.raises(LumiError) as refused:
        _create(core, "tasks", name="Second", slug="launch")
    assert refused.value.code == "conflict" and "'launch' already exists" in refused.value.message
    assert world.record_count() == 1


def test_a_new_property_is_picked_up_without_a_restart(world: World, core: LumiCore) -> None:
    """The registry is cached; an unknown name refreshes it once before refusing."""
    _create(core, "deals", name="Warm the cache")
    extra = {"slug": "leads", "name": "Leads", "primary": "name", "properties": [{"slug": "name", "name": "Name", "type": "text"}]}
    if world.fake:
        workspace = next(w for w in world.fake.tables["workspaces"] if w["slug"] == world.slug)
        object_id = str(uuid.uuid4())
        world.fake.tables["workspace_objects"].append(
            {"id": object_id, "workspace_id": workspace["id"], "slug": "leads", "name": "Leads", "primary_property": "name",
             "proposal_gate": False, "archived_at": None}
        )
        world.fake.tables["workspace_properties"].append(
            {"id": str(uuid.uuid4()), "object_id": object_id, "slug": "name", "name": "Name", "type": "text", "options": None,
             "relation_object_id": None, "position": 0, "archived_at": None}
        )
    else:
        world.stack.add_objects(slug=world.slug, objects=[extra])
    assert call_tool(core, "record_create", {"object": "leads", "values": {"name": "Ada"}})["object"] == "leads"


# -- record_update ------------------------------------------------------------------------------


def test_record_update_is_a_patch(world: World, core: LumiCore) -> None:
    record_id = _create(core, "deals", name="Alpha", stage="lead", amount=10, notes="keep me")
    before = world.record(record_id)

    receipt = call_tool(core, "record_update", {"id": record_id, "values": {"stage": "won", "closed": True}})
    assert receipt["changed"] == ["stage", "closed"] and receipt["object"] == "deals" and receipt["title"] == "Alpha"

    after = world.record(record_id)
    assert after["values"] == {"name": "Alpha", "stage": "won", "amount": 10, "notes": "keep me", "closed": True}
    assert _when(after["updated_at"]) > _when(before["updated_at"])
    assert _when(receipt["updated_at"]) == _when(after["updated_at"])
    assert after["created_at"] == before["created_at"]


def test_record_update_null_clears_one_property(world: World, core: LumiCore) -> None:
    record_id = _create(core, "deals", name="Alpha", stage="lead", notes="temp")
    call_tool(core, "record_update", {"id": record_id, "values": {"notes": None}})
    values = world.record(record_id)["values"]
    assert values.get("notes") is None and values["stage"] == "lead" and values["name"] == "Alpha"


def test_record_update_with_the_same_values_writes_nothing(world: World, core: LumiCore) -> None:
    record_id = _create(core, "deals", name="Alpha", stage="lead")
    before = world.record(record_id)
    receipt = call_tool(core, "record_update", {"id": record_id, "values": {"stage": "lead"}})
    assert receipt["changed"] == [] and "already had these values" in receipt["note"]
    assert world.record(record_id) == before
    assert len(world.activity(record_id)) == 1


@pytest.mark.parametrize(
    ("values", "code"),
    [
        ({"colour": "red"}, "unknown_property"),
        ({"stage": "won", "colour": "red"}, "unknown_property"),
        ({"amount": "a lot"}, "invalid_value"),
        ({"stage": "maybe"}, "invalid_value"),
        ({}, "invalid_arguments"),
    ],
)
def test_record_update_refusals_write_nothing(world: World, core: LumiCore, values: dict, code: str) -> None:
    record_id = _create(core, "deals", name="Alpha", stage="lead")
    before = world.record(record_id)
    with pytest.raises(LumiError) as refused:
        call_tool(core, "record_update", {"id": record_id, "values": values})
    assert refused.value.code == code
    assert world.record(record_id) == before


def test_record_update_unknown_ids(core: LumiCore) -> None:
    for record_id, code in (("alpha", "invalid_arguments"), (str(uuid.uuid4()), "not_found")):
        with pytest.raises(LumiError) as refused:
            call_tool(core, "record_update", {"id": record_id, "values": {"name": "x"}})
        assert refused.value.code == code


def test_record_update_expected_updated_at(world: World, core: LumiCore) -> None:
    record_id = _create(core, "deals", name="Alpha", notes="v1")
    read = call_tool(core, "record_get", {"id": record_id})["updated_at"]

    call_tool(core, "record_update", {"id": record_id, "values": {"notes": "v2"}, "expected_updated_at": read})
    assert world.record(record_id)["values"]["notes"] == "v2"

    with pytest.raises(LumiError) as refused:
        call_tool(core, "record_update", {"id": record_id, "values": {"notes": "v3"}, "expected_updated_at": read})
    assert refused.value.code == "conflict" and "Nothing was overwritten" in refused.value.message
    assert world.record(record_id)["values"]["notes"] == "v2"
    assert _when(refused.value.details["updated_at"]) == _when(world.record(record_id)["updated_at"])


def _save_in_between(monkeypatch: pytest.MonkeyPatch, world: World, patch: dict) -> None:
    """Make another agent save the record right after this one has read it."""
    real_fetch = tools._fetch
    done: list[str] = []

    def fetch(core: LumiCore, record_id: str) -> dict | None:
        row = real_fetch(core, record_id)
        if not done:
            done.append(record_id)
            with world.core(agent_id="acme.ops.other") as other:
                call_tool(other, "record_update", {"id": record_id, "values": patch})
        return row

    monkeypatch.setattr(tools, "_fetch", fetch)


def test_record_update_does_not_overwrite_a_concurrent_save(world: World, core: LumiCore, monkeypatch: pytest.MonkeyPatch) -> None:
    record_id = _create(core, "deals", name="Alpha", notes="v1", stage="lead")
    _save_in_between(monkeypatch, world, {"notes": "theirs", "amount": 4})

    receipt = call_tool(core, "record_update", {"id": record_id, "values": {"stage": "won"}})
    assert receipt["changed"] == ["stage"]
    assert world.record(record_id)["values"] == {"name": "Alpha", "notes": "theirs", "amount": 4, "stage": "won"}


def test_record_update_pinned_refuses_a_concurrent_save(world: World, core: LumiCore, monkeypatch: pytest.MonkeyPatch) -> None:
    record_id = _create(core, "deals", name="Alpha", notes="v1")
    read = call_tool(core, "record_get", {"id": record_id})["updated_at"]
    _save_in_between(monkeypatch, world, {"notes": "theirs"})

    with pytest.raises(LumiError) as refused:
        call_tool(core, "record_update", {"id": record_id, "values": {"notes": "mine"}, "expected_updated_at": read})
    assert refused.value.code == "conflict"
    assert world.record(record_id)["values"]["notes"] == "theirs"


def test_record_update_refuses_archived_records(world: World, core: LumiCore) -> None:
    record_id = _create(core, "deals", name="Alpha")
    call_tool(core, "record_archive", {"id": record_id})
    before = world.record(record_id)
    with pytest.raises(LumiError) as refused:
        call_tool(core, "record_update", {"id": record_id, "values": {"notes": "late edit"}})
    assert refused.value.code == "archived"
    assert world.record(record_id) == before


def test_record_update_cannot_archive_through_status(world: World, core: LumiCore) -> None:
    task = _create(core, "tasks", name="Ship", status="doing")
    agent = _create(core, "agents", name="Scout", status="active")
    for record_id, token in ((task, "archived"), (agent, "retired")):
        with pytest.raises(LumiError) as refused:
            call_tool(core, "record_update", {"id": record_id, "values": {"status": token}})
        assert refused.value.code == "invalid_value" and "record_archive" in refused.value.hint
    assert world.record(task)["values"]["status"] == "doing"
    assert world.record(agent)["values"]["status"] == "active"


def test_a_guest_cannot_write(world: World, core: LumiCore) -> None:
    """A guest sees the workspace but not its objects, so nothing they name resolves."""
    record_id = _create(core, "deals", name="Alpha")
    guest = world.add_member("guest")
    with world.core(subject=guest) as guest_core:
        assert call_tool(guest_core, "workspace_info")["objects"] == []
        for name, arguments, code in (
            ("record_create", {"object": "deals", "values": {"name": "Sneaky"}}, "unknown_object"),
            ("record_update", {"id": record_id, "values": {"name": "Sneaky"}}, "not_found"),
            ("record_archive", {"id": record_id}, "not_found"),
        ):
            with pytest.raises(LumiError) as refused:
                call_tool(guest_core, name, arguments)
            assert refused.value.code == code, name
    assert world.record_count() == 1 and world.record(record_id)["values"] == {"name": "Alpha"}


def test_a_reader_who_may_not_write_is_refused_not_told_to_retry(world: World, core: LumiCore) -> None:
    """A guest reads the records they are a party on. Their update matches no row (row-level
    security does not fail it), which must not be reported as a concurrent save."""
    record_id = _create(core, "tasks", name="Shared", status="doing")
    guest = world.add_member("guest")
    world.add_party("tasks", record_id, guest)
    before = world.record(record_id)
    with world.core(subject=guest) as guest_core:
        assert call_tool(guest_core, "workspace_info")["objects"] == ["tasks"]
        assert call_tool(guest_core, "record_get", {"id": record_id, "fields": ["name"]})["values"] == {"name": "Shared"}
        for name, arguments in (
            ("record_update", {"id": record_id, "values": {"body": "sneaky"}}),
            ("record_update", {"id": record_id, "values": {"body": "sneaky"}, "expected_updated_at": before["updated_at"]}),
            ("task_update", {"id": record_id, "status": "done"}),
            ("record_archive", {"id": record_id}),
        ):
            with pytest.raises(LumiError) as refused:
                call_tool(guest_core, name, arguments)
            assert refused.value.code == "forbidden" and "Nothing was written" in refused.value.message, name
    assert world.record(record_id) == before
    assert len(world.activity(record_id)) == 1


def test_row_level_security_refusal_is_reported_as_forbidden(world: World, core: LumiCore) -> None:
    """A token without a user id passes PostgREST but no policy lets it write."""
    object_id = core.registry().objects["deals"].id
    with world.core(subject=None) as nobody:
        with pytest.raises(LumiError) as refused:
            nobody.insert("workspace_records", {"object_id": object_id, "values": {"name": "x"}}, select="id")
    assert refused.value.code == "forbidden" and "row-level security" in refused.value.message
    assert world.record_count() == 0


# -- record_archive -----------------------------------------------------------------------------


def test_record_archive_pairs_status_and_date(world: World, core: LumiCore) -> None:
    record_id = _create(core, "tasks", name="Ship", status="doing", body="notes")
    receipt = call_tool(core, "record_archive", {"id": record_id})
    stored = world.record(record_id)
    assert stored["archived_at"] is not None
    assert _when(receipt["archived_at"]) == _when(stored["archived_at"])
    assert stored["values"] == {"name": "Ship", "status": "archived", "status_before_archive": "doing", "body": "notes"}
    assert world.record_count() == 1


def test_record_archive_without_a_status_sets_only_the_date(world: World, core: LumiCore) -> None:
    task = _create(core, "tasks", name="No status")
    entry = _create(core, "journal", title="Monday")
    for record_id, values in ((task, {"name": "No status"}), (entry, {"title": "Monday"})):
        call_tool(core, "record_archive", {"id": record_id})
        stored = world.record(record_id)
        assert stored["archived_at"] is not None and stored["values"] == values


def test_record_archive_retires_an_agent(world: World, core: LumiCore) -> None:
    active = _create(core, "agents", name="Scout", status="active")
    blank = _create(core, "agents", name="Blank")
    call_tool(core, "record_archive", {"id": active})
    call_tool(core, "record_archive", {"id": blank})
    assert world.record(active)["values"] == {"name": "Scout", "status": "retired", "status_before_archive": "active"}
    assert world.record(blank)["values"] == {"name": "Blank", "status": "retired"}
    assert world.record(blank)["archived_at"] is not None


def test_record_archive_refuses_a_status_list_without_archived(world: World, core: LumiCore) -> None:
    with_status = _create(core, "deals", name="Open deal", status="open")
    before = world.record(with_status)
    with pytest.raises(LumiError) as refused:
        call_tool(core, "record_archive", {"id": with_status})
    assert refused.value.code == "invalid_value" and '"archived" is not one of its status options' in refused.value.message
    assert world.record(with_status) == before

    without_status = _create(core, "deals", name="No status")
    call_tool(core, "record_archive", {"id": without_status})
    assert world.record(without_status)["archived_at"] is not None


def test_record_archive_twice(world: World, core: LumiCore) -> None:
    record_id = _create(core, "tasks", name="Ship", status="doing")
    call_tool(core, "record_archive", {"id": record_id})
    before = world.record(record_id)
    again = call_tool(core, "record_archive", {"id": record_id})
    assert "already archived" in again["note"]
    assert world.record(record_id) == before
    assert len(world.activity(record_id)) == 2


def test_record_archive_unknown_ids(core: LumiCore) -> None:
    for record_id, code in (("alpha", "invalid_arguments"), (str(uuid.uuid4()), "not_found")):
        with pytest.raises(LumiError) as refused:
            call_tool(core, "record_archive", {"id": record_id})
        assert refused.value.code == code


# -- what goes over the wire (fake only) --------------------------------------------------------


def test_no_tool_ever_deletes(fake_world: World) -> None:
    assert not hasattr(LumiCore, "delete")
    with fake_world.core() as core:
        task = call_tool(core, "task_create", {"title": "Ship", "status": "doing"})["id"]
        call_tool(core, "task_update", {"id": task, "status": "done"})
        call_tool(core, "record_update", {"id": task, "values": {"body": "x"}})
        call_tool(core, "doc_put", {"title": "Plan", "body": "# Plan"})
        call_tool(core, "doc_put", {"doc": "plan", "body": "# Plan v2"})
        call_tool(core, "ask_human", {"question": "Ship it?"})
        call_tool(core, "record_archive", {"id": task})
    methods = {request.method for request in fake_world.fake.requests}
    assert methods <= {"GET", "HEAD", "POST", "PATCH"} and {"POST", "PATCH"} <= methods
    assert fake_world.fake.record(task) is not None
    assert {request.table for request in fake_world.fake.writes()} == {"workspace_records"}


def test_a_refused_write_sends_no_write_request(fake_world: World) -> None:
    with fake_world.core() as core:
        record_id = _create(core, "deals", name="Alpha")
        sent = len(fake_world.fake.writes())
        for name, arguments in (
            ("record_create", {"object": "deals", "values": {"name": "x", "colour": "red"}}),
            ("record_update", {"id": record_id, "values": {"colour": "red"}}),
            ("record_update", {"id": record_id, "values": {"amount": "1"}}),
            ("task_create", {"title": "x", "values": {"colour": "red"}}),
            ("doc_put", {"body": "no title"}),
        ):
            with pytest.raises(LumiError):
                call_tool(core, name, arguments)
        assert len(fake_world.fake.writes()) == sent


def test_every_update_is_guarded_by_the_version_that_was_read(fake_world: World) -> None:
    with fake_world.core() as core:
        record_id = _create(core, "deals", name="Alpha")
        read = fake_world.fake.record(record_id)["updated_at"]
        call_tool(core, "record_update", {"id": record_id, "values": {"notes": "x"}})
        call_tool(core, "record_archive", {"id": record_id})
    patches = [request for request in fake_world.fake.writes() if request.method == "PATCH"]
    assert len(patches) == 2
    for request in patches:
        filters = dict(request.query)
        assert filters["id"] == f"eq.{record_id}" and filters["updated_at"].startswith("eq.")
    assert dict(patches[0].query)["updated_at"] == f"eq.{read}"


def test_where_a_trigger_owns_updated_at_the_guard_still_works(monkeypatch: pytest.MonkeyPatch) -> None:
    """A schema with the `workspace_records_updated_at` trigger moves `updated_at` itself."""
    with FakePostgrest(bump_updated_at=True) as server:
        world = new_world("fake", server, None, owner=str(uuid.uuid4()), extras=EXTRA_OBJECTS)
        with world.core() as core:
            record_id = _create(core, "deals", name="Alpha", notes="v1")
            _save_in_between(monkeypatch, world, {"notes": "theirs"})
            receipt = call_tool(core, "record_update", {"id": record_id, "values": {"stage": "won"}})
            stored = world.record(record_id)
            assert stored["values"] == {"name": "Alpha", "notes": "theirs", "stage": "won"}
            assert receipt["updated_at"] == stored["updated_at"]
            call_tool(core, "record_update", {"id": record_id, "values": {"amount": 1}, "expected_updated_at": receipt["updated_at"]})


def test_a_gated_agent_write_is_reported_as_a_proposal(fake_world: World) -> None:
    """`private.gate_agent_record_write` keeps the patch and returns the old row.

    PostgREST cannot open an agent session today (see the README), so this only runs on the fake.
    """
    with fake_world.core() as core:
        record_id = _create(core, "contracts", name="MSA", terms="net 30")
        fake_world.fake.agent_session = "demo.example.scout"
        update = call_tool(core, "record_update", {"id": record_id, "values": {"terms": "net 60"}})
        assert update["applied"] is False and "proposal" in update["note"] and "changed" not in update
        assert fake_world.fake.record(record_id)["values"] == {"name": "MSA", "terms": "net 30"}
        assert [p["patch"]["terms"] for p in fake_world.fake.tables["record_proposals"]] == ["net 60"]


def test_a_human_token_writes_straight_through_a_gated_object(world: World, core: LumiCore) -> None:
    record_id = _create(core, "contracts", name="MSA", terms="net 30")
    receipt = call_tool(core, "record_update", {"id": record_id, "values": {"terms": "net 60"}})
    assert receipt["changed"] == ["terms"]
    assert world.record(record_id)["values"]["terms"] == "net 60"
