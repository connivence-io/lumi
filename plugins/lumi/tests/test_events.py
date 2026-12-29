"""Step 6: ``plugin.lumi.changed`` after a write the core accepted, through ``/core`` or a tool.

    <hermes>/.venv/bin/python -m unittest discover -s plugins/lumi/tests -v
"""

from __future__ import annotations

import json
import unittest

import support
from support import AGENT_ID, OWNER_ID, PREFIX, WORKSPACE_SLUG

try:
    from hermes_cli.plugin_events import broadcast_plugin_event as hermes_broadcast
except ImportError:  # not the Python of a Hermes install
    hermes_broadcast = None

events = support.library("events")

WRITE_HEADERS = {"prefer": "return=representation", "x-lumi-source": "ui"}
RECORD_COLUMNS = "id,object_id,values,created_at,updated_at,archived_at"
NOW = "2026-11-20T10:00:00.000Z"
SOME_ID = "33333333-3333-4333-8333-333333333333"


def record_door(test, module) -> list[tuple]:
    """Replace the event door of one loaded ``events`` module with a list that keeps what is sent."""
    sent: list[tuple] = []
    real = module.broadcast_plugin_event
    module.broadcast_plugin_event = lambda plugin, event, payload=None: sent.append((plugin, event, payload))
    test.addCleanup(setattr, module, "broadcast_plugin_event", real)
    return sent


def break_door(test, module) -> None:
    def boom(*_args, **_kwargs):
        raise RuntimeError("no clients")

    real = module.broadcast_plugin_event
    module.broadcast_plugin_event = boom
    test.addCleanup(setattr, module, "broadcast_plugin_event", real)


class TheDoor(unittest.TestCase):
    def test_inside_hermes_the_door_is_the_one_hermes_exports(self):
        """``events.py`` falls back to no door when the import fails. Inside Hermes that fallback
        must not be what runs: a renamed upstream module would stop every push with no error."""
        if hermes_broadcast is None:
            self.skipTest("needs the Python of a Hermes install (hermes_cli.plugin_events)")
        self.assertIs(events.broadcast_plugin_event, hermes_broadcast)

    def test_the_event_is_lumi_changed_with_the_three_optional_fields(self):
        sent = record_door(self, events)
        self.assertIs(events.broadcast_changed({"object_id": "o", "record_id": "r", "object": "tasks", "action": "create", "updated_at": NOW, "extra": 1}), True)
        self.assertIs(events.broadcast_changed({"record_id": "r", "object": None}), True)
        self.assertIs(events.broadcast_changed(None), True)
        self.assertEqual(sent, [("lumi", "changed", {"object_id": "o", "record_id": "r", "object": "tasks"}), ("lumi", "changed", {"record_id": "r"}), ("lumi", "changed", {})])
        self.assertEqual(events.PAYLOAD_FIELDS, ("object_id", "record_id", "object"))

    def test_a_missing_or_failing_door_is_false_and_never_raises(self):
        real = events.broadcast_plugin_event
        self.addCleanup(setattr, events, "broadcast_plugin_event", real)
        events.broadcast_plugin_event = None
        self.assertIs(events.broadcast_changed({"record_id": "r"}), False)
        break_door(self, events)
        with self.assertLogs(events.log, level="WARNING"):
            self.assertIs(events.broadcast_changed({"record_id": "r"}), False)

    def test_which_answers_of_the_core_are_an_accepted_write(self):
        row = {"id": "r1", "object_id": "o1", "values": {}}
        self.assertEqual(events.payloads_for_write(201, [row]), [{"record_id": "r1", "object_id": "o1"}])
        self.assertEqual(events.payloads_for_write(200, [row, {"id": "r2"}]), [{"record_id": "r1", "object_id": "o1"}, {"record_id": "r2"}])
        self.assertEqual(events.payloads_for_write(200, []), [], "the guard matched no row: nothing was written")
        self.assertEqual(events.payloads_for_write(204, None), [{}], "written, rows not returned: refresh everything")
        for status in (400, 401, 403, 404, 409, 500):
            self.assertEqual(events.payloads_for_write(status, {"code": "x"}), [])


class ThroughTheRoute(unittest.TestCase):
    def setUp(self):
        if support.TestClient is None:
            self.skipTest("needs the Python of a Hermes install (fastapi)")
        self.api = support.load_backend()
        self.addCleanup(support.unload, support.BACKEND_MODULE)
        self.client = support.mounted(self, self.api)
        self.fake, self.testing, self.ids = support.fake_core(self)
        support.use_settings(self, self.api.settings, {"LUMI_CORE_URL": self.fake.base_url, "LUMI_WORKSPACE": WORKSPACE_SLUG, "LUMI_TOKEN": self.testing.mint_token(OWNER_ID)})
        self.sent = record_door(self, self.api.events)
        self.tasks = self.ids["objects"]["tasks"]

    def core(self, envelope: dict, status: int = 200) -> dict:
        response = self.client.post(PREFIX + "/core", json=envelope)
        self.assertEqual(response.status_code, status, response.text)
        return response.json()

    def insert(self, values: dict) -> dict:
        return self.core({"method": "POST", "path": "workspace_records", "body": {"object_id": self.tasks, "values": values}, "headers": WRITE_HEADERS})

    def test_an_insert_the_core_accepted(self):
        row = self.insert({"name": "One"})["data"][0]
        self.assertEqual(self.sent, [("lumi", "changed", {"record_id": row["id"], "object_id": self.tasks})])

    def test_an_update_the_core_accepted(self):
        row = self.insert({"name": "One"})["data"][0]
        self.sent.clear()
        patch = {"method": "PATCH", "path": "workspace_records", "query": [["id", f"eq.{row['id']}"], ["updated_at", f"eq.{row['updated_at']}"], ["select", RECORD_COLUMNS]], "body": {"values": {"name": "Two"}, "updated_at": NOW}, "headers": WRITE_HEADERS}
        self.assertEqual(self.core(patch)["data"][0]["values"], {"name": "Two"})
        self.assertEqual(self.sent, [("lumi", "changed", {"record_id": row["id"], "object_id": self.tasks})])

    def test_an_update_whose_guard_matched_nothing_wrote_nothing(self):
        row = self.insert({"name": "One"})["data"][0]
        self.sent.clear()
        stale = {"method": "PATCH", "path": "workspace_records", "query": [["id", f"eq.{row['id']}"], ["updated_at", "eq.2020-01-01T00:00:00+00:00"], ["select", RECORD_COLUMNS]], "body": {"values": {"name": "Two"}, "updated_at": NOW}, "headers": WRITE_HEADERS}
        self.assertEqual(self.core(stale), {"status": 200, "data": [], "headers": {}})
        self.assertEqual(self.sent, [])

    def test_a_write_the_core_refused(self):
        self.insert({"name": "One", "slug": "same"})
        self.sent.clear()
        self.assertEqual(self.insert({"name": "Again", "slug": "same"})["status"], 409)
        self.assertEqual(self.core({"method": "POST", "path": "workspace_records", "body": {"object_id": SOME_ID, "values": {}}, "headers": WRITE_HEADERS})["status"], 403)
        self.assertEqual(self.sent, [])

    def test_a_write_without_the_representation_refreshes_everything(self):
        url, _seen = support.canned_server(self, 201, b"")
        support.use_settings(self, self.api.settings, {"LUMI_CORE_URL": url, "LUMI_WORKSPACE": WORKSPACE_SLUG, "LUMI_TOKEN": self.testing.mint_token(OWNER_ID)})
        self.assertEqual(self.core({"method": "POST", "path": "workspace_records", "body": {"object_id": self.tasks, "values": {"name": "One"}}}), {"status": 201, "data": None, "headers": {}})
        self.assertEqual(self.sent, [("lumi", "changed", {})])

    def test_reads_function_calls_and_refusals_send_nothing(self):
        self.core({"method": "GET", "path": "workspace_records", "query": [["select", "id"]]})
        self.core({"method": "POST", "path": "rpc/lumi_can_manage", "body": {"p_workspace_id": self.ids["workspace_id"]}})
        self.core({"method": "DELETE", "path": "workspace_records"}, 403)
        self.core({"method": "POST", "path": "workspace_members", "body": {}}, 403)
        self.assertEqual(self.sent, [])

    def test_a_failing_broadcast_does_not_fail_the_write(self):
        break_door(self, self.api.events)
        with self.assertLogs(self.api.events.log, level="WARNING"):
            answer = self.insert({"name": "One"})
        self.assertEqual(answer["status"], 201)
        self.assertEqual(self.fake.record(answer["data"][0]["id"])["values"], {"name": "One"})

    def test_no_door_at_all_does_not_fail_the_write(self):
        self.api.events.broadcast_plugin_event = None
        self.assertEqual(self.insert({"name": "One"})["status"], 201)


class ThroughATool(unittest.TestCase):
    def setUp(self):
        half = support.load_agent_half(self)
        self.agent = half.agent
        self.addCleanup(self.agent.reset)
        self.fake, self.testing, self.ids = support.fake_core(self)
        support.use_settings(self, self.agent.settings, {"LUMI_CORE_URL": self.fake.base_url, "LUMI_WORKSPACE": WORKSPACE_SLUG, "LUMI_TOKEN": self.testing.mint_token(OWNER_ID), "LUMI_AGENT_ID": AGENT_ID})
        self.sent = record_door(self, self.agent.events)

    def call(self, name: str, args: dict) -> dict:
        return json.loads(self.agent.run_tool(name, args))

    def changed(self, object_slug: str, record_id: str) -> tuple:
        return ("lumi", "changed", {"object": object_slug, "record_id": record_id, "object_id": self.ids["objects"][object_slug]})

    def test_every_writing_tool_announces_the_record_it_wrote(self):
        created = self.call("record_create", {"object": "tasks", "values": {"name": "One"}})
        self.assertEqual(self.sent, [self.changed("tasks", created["id"])])
        self.call("record_update", {"id": created["id"], "values": {"name": "Two"}})
        self.call("task_update", {"id": created["id"], "status": "done"})
        self.call("record_archive", {"id": created["id"]})
        self.assertEqual(self.sent, [self.changed("tasks", created["id"])] * 4)
        self.sent.clear()
        task = self.call("task_create", {"title": "Three"})
        doc = self.call("doc_put", {"title": "Runbook", "body": "text"})
        asked = self.call("ask_human", {"question": "Ship?"})
        self.assertEqual(self.sent, [self.changed("tasks", task["id"]), self.changed("docs", doc["id"]), self.changed("requests", asked["id"])])

    def test_reads_and_failed_writes_announce_nothing(self):
        self.call("workspace_info", {})
        self.call("objects_list", {})
        self.call("records_search", {"object": "tasks"})
        self.call("activity_recent", {})
        self.assertEqual(self.call("record_create", {"object": "nope", "values": {"name": "x"}})["error"]["code"], "unknown_object")
        self.assertEqual(self.call("record_update", {"id": SOME_ID, "values": {"name": "x"}})["error"]["code"], "not_found")
        self.assertEqual(self.sent, [])

    def test_a_failing_broadcast_does_not_fail_the_tool(self):
        break_door(self, self.agent.events)
        with self.assertLogs(self.agent.events.log, level="WARNING"):
            created = self.call("record_create", {"object": "tasks", "values": {"name": "One"}})
        self.assertEqual(self.fake.record(created["id"])["values"], {"name": "One"})


if __name__ == "__main__":
    unittest.main()
