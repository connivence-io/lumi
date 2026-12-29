"""Step 5: the agent half registers the contract tools and runs them against the core.

    <hermes>/.venv/bin/python -m unittest discover -s plugins/lumi/tests -v
"""

from __future__ import annotations

import json
import re
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import support
from support import AGENT_ID, OWNER_ID, PLACEHOLDER_TOKEN, PLUGIN_DIR, REPO_ROOT, STRANGER_ID, WORKSPACE_SLUG

CONTRACT = REPO_ROOT / "contracts" / "agent-tools.json"


class RecordingContext:
    """Stands in for the ``ctx`` Hermes passes to ``register``: keeps what was registered."""

    def __init__(self):
        self.tools: dict[str, dict] = {}
        self.skills: dict[str, dict] = {}

    def register_tool(self, name, toolset, schema, handler, check_fn=None, requires_env=None, is_async=False, description="", emoji="", override=False):
        assert name not in self.tools, f"{name} registered twice"
        self.tools[name] = {"toolset": toolset, "schema": schema, "handler": handler, "description": description, "check_fn": check_fn, "requires_env": requires_env, "is_async": is_async, "override": override}

    def register_skill(self, name, path, description="", frontmatter=None):
        self.skills[name] = {"path": Path(path), "description": description}


class AgentCase(unittest.TestCase):
    def setUp(self):
        half = support.load_agent_half(self)
        self.agent = half.agent
        self.addCleanup(self.agent.reset)
        self.ctx = RecordingContext()
        half.register(self.ctx)

    def configure(self, env: dict, config: dict | None = None) -> None:
        support.use_settings(self, self.agent.settings, env, config)

    def call(self, name: str, args: dict | None = None, **kwargs) -> dict:
        text = self.ctx.tools[name]["handler"](args or {}, **kwargs)
        self.assertIsInstance(text, str)
        return json.loads(text)


class Registration(AgentCase):
    def test_registration_is_the_contract(self):
        if not CONTRACT.exists():
            self.skipTest("needs the repository checkout (contracts/agent-tools.json)")
        contract = json.loads(CONTRACT.read_text(encoding="utf-8"))["tools"]
        self.assertEqual(len(contract), 14)
        self.assertEqual(list(self.ctx.tools), [tool["name"] for tool in contract])
        for tool in contract:
            with self.subTest(tool=tool["name"]):
                registered = self.ctx.tools[tool["name"]]
                self.assertEqual(registered["toolset"], "lumi")
                self.assertEqual(registered["schema"], {"name": tool["name"], "description": tool["description"], "parameters": tool["input_schema"]})
                self.assertEqual(registered["description"], tool["description"])
                self.assertEqual(registered["schema"]["parameters"]["additionalProperties"], False)
                # Loaded without settings and without a gate: an unconfigured tool answers, it does not hide.
                self.assertEqual((registered["check_fn"], registered["requires_env"], registered["is_async"], registered["override"]), (None, None, False, False))

    def test_plugin_yaml_declares_the_same_names(self):
        declared = re.findall(r"^  - (\w+)$", (PLUGIN_DIR / "plugin.yaml").read_text(encoding="utf-8").split("provides_tools:", 1)[1].split("\n#", 1)[0], re.MULTILINE)
        self.assertEqual(declared, list(self.ctx.tools))
        self.assertNotIn("lumi_ping", self.ctx.tools)

    def test_a_schema_handed_to_hermes_is_not_the_registrys_own_object(self):
        self.ctx.tools["record_create"]["schema"]["parameters"]["properties"].clear()
        self.assertIn("object", self.agent.tool_specs()[4]["parameters"]["properties"])


class NotConfigured(AgentCase):
    def test_every_tool_answers_what_is_missing_and_sends_nothing(self):
        fake, _testing, _ids = support.fake_core(self)
        self.configure({"LUMI_CORE_URL": fake.base_url})
        for name in self.ctx.tools:
            with self.subTest(tool=name):
                answer = self.call(name, {})
                self.assertEqual(answer["error"]["code"], "not_configured")
                self.assertEqual(answer["error"]["message"], "Lumi is not configured: LUMI_WORKSPACE is not set; LUMI_TOKEN or LUMI_TOKEN_FILE is not set.")
                self.assertIn("No restart is needed", answer["error"]["hint"])
        self.assertEqual(fake.requests, [])

    def test_a_token_file_that_cannot_be_read_is_named_and_its_path_is_not(self):
        fake, _testing, _ids = support.fake_core(self)
        path = "/nonexistent/lumi/member-token-file"
        self.configure({"LUMI_CORE_URL": fake.base_url, "LUMI_WORKSPACE": WORKSPACE_SLUG, "LUMI_TOKEN_FILE": path})
        text = self.ctx.tools["workspace_info"]["handler"]({})
        self.assertEqual(json.loads(text)["error"]["message"], "Lumi is not configured: LUMI_TOKEN_FILE names a file that could not be read (FileNotFoundError).")
        self.assertNotIn(path, text)
        self.assertEqual(fake.requests, [])

    def test_it_works_as_soon_as_the_settings_are_there(self):
        fake, testing, _ids = support.fake_core(self)
        self.configure({})
        self.assertEqual(self.call("workspace_info")["error"]["code"], "not_configured")
        self.configure({"LUMI_CORE_URL": fake.base_url, "LUMI_WORKSPACE": WORKSPACE_SLUG, "LUMI_TOKEN": testing.mint_token(OWNER_ID)})
        self.assertEqual(self.call("workspace_info")["workspace"]["slug"], WORKSPACE_SLUG)


class AgainstTheCore(AgentCase):
    def setUp(self):
        super().setUp()
        self.fake, self.testing, self.ids = support.fake_core(self)
        self.token = self.testing.mint_token(OWNER_ID)
        self.env = {"LUMI_CORE_URL": self.fake.base_url, "LUMI_WORKSPACE": WORKSPACE_SLUG, "LUMI_TOKEN": self.token, "LUMI_AGENT_ID": AGENT_ID}
        self.configure(self.env)

    def call(self, name: str, args: dict | None = None, **kwargs) -> dict:
        text = self.ctx.tools[name]["handler"](args or {}, **kwargs)
        self.assertNotIn(self.token, text)
        return json.loads(text)

    def test_workspace_info_says_who_writes_are_recorded_as(self):
        info = self.call("workspace_info")
        self.assertEqual(info["workspace"], {"id": self.ids["workspace_id"], "slug": WORKSPACE_SLUG, "name": "Acme"})
        self.assertEqual(info["objects"], ["agents", "decisions", "docs", "journal", "projects", "requests", "tasks"])
        self.assertIs(info["needs_you"], True)
        self.assertIs(info["has_decisions"], True)
        self.assertEqual(info["acting"], {"agent_id": AGENT_ID, "token_subject": OWNER_ID, "recorded_as": f"human:{OWNER_ID}", "source_header": "agent"})

    def test_record_create_writes_through_the_core_with_source_agent(self):
        created = self.call("record_create", {"object": "tasks", "values": {"name": "Write the backend"}})
        self.assertEqual((created["object"], created["title"]), ("tasks", "Write the backend"))
        row = self.fake.record(created["id"])
        self.assertEqual((row["object_id"], row["values"]), (self.ids["objects"]["tasks"], {"name": "Write the backend"}))
        write = self.fake.writes()[-1]
        self.assertEqual((write.method, write.table), ("POST", "workspace_records"))
        self.assertEqual(write.headers["x-lumi-source"], "agent")
        self.assertEqual(write.headers["authorization"], f"Bearer {self.token}")
        # SPEC section 10: a write with a member's token is recorded as that member.
        self.assertEqual([(event["action"], event["actor_kind"], event["actor_id"]) for event in self.fake.activity(created["id"])], [("create", "human", OWNER_ID)])

    def test_ask_human_leaves_a_needs_you_item_signed_with_the_agent_id(self):
        about = self.call("record_create", {"object": "projects", "values": {"name": "Launch"}})["id"]
        asked = self.call("ask_human", {"question": "Ship on Friday?", "kind": "approval", "choices": ["yes", "no"], "detail": "The build is green.", "about": about})
        self.assertEqual((asked["status"], asked["asked_by"]), ("open", AGENT_ID))
        row = self.fake.record(asked["id"])
        self.assertEqual(row["object_id"], self.ids["objects"]["requests"])
        self.assertEqual(row["values"], {"title": "Ship on Friday?", "kind": "approval", "status": "open", "asked_by": AGENT_ID, "detail": "The build is green.", "choices": "yes\nno", "about": about})
        self.assertEqual(self.call("record_get", {"id": asked["id"]})["values"]["status"], "open")

    def test_ask_human_without_an_agent_id_writes_nothing(self):
        self.configure({name: value for name, value in self.env.items() if name != "LUMI_AGENT_ID"})
        answer = self.call("ask_human", {"question": "Ship on Friday?"})
        self.assertEqual(answer["error"]["code"], "agent_id_required")
        self.assertIn("LUMI_AGENT_ID", answer["error"]["hint"])
        self.assertEqual(self.fake.writes(), [])
        self.assertIsNone(self.call("workspace_info")["acting"]["agent_id"])

    def test_an_expected_failure_is_an_error_payload_not_an_exception(self):
        cases = [
            ("record_create", {"object": "nope", "values": {"name": "x"}}, "unknown_object"),
            ("record_create", {"object": "tasks", "values": {"colour": "red"}}, "unknown_property"),
            ("record_create", {"object": "tasks"}, "invalid_arguments"),
            ("record_create", {"object": "tasks", "values": {"name": "x"}, "extra": 1}, "invalid_arguments"),
            ("record_get", {"id": "not-a-uuid"}, "invalid_arguments"),
            ("record_get", {"id": "33333333-3333-4333-8333-333333333333"}, "not_found"),
            ("record_update", {"id": "33333333-3333-4333-8333-333333333333", "values": {"name": "y"}}, "not_found"),
        ]
        for name, args, code in cases:
            with self.subTest(tool=name, args=args):
                answer = self.call(name, args)
                self.assertEqual(list(answer), ["error"])
                self.assertEqual(answer["error"]["code"], code)
                self.assertIsInstance(answer["error"]["message"], str)
        self.assertEqual(json.loads(self.agent.run_tool("lumi_ping", {}))["error"]["code"], "unknown_tool")
        self.assertEqual(json.loads(self.agent.run_tool("workspace_info", ["not", "an", "object"]))["error"]["code"], "invalid_arguments")

    def test_what_the_core_refuses_is_an_error_payload(self):
        self.configure({**self.env, "LUMI_TOKEN": self.testing.mint_token(STRANGER_ID)})
        self.assertEqual(self.call("workspace_info")["error"]["code"], "workspace_not_found")
        self.configure({**self.env, "LUMI_TOKEN": PLACEHOLDER_TOKEN})
        text = self.ctx.tools["workspace_info"]["handler"]({})
        self.assertEqual(json.loads(text)["error"]["code"], "unauthorized")
        self.assertNotIn(PLACEHOLDER_TOKEN, text)
        self.configure({**self.env, "LUMI_CORE_URL": support.closed_port()})
        self.assertEqual(self.call("workspace_info")["error"]["code"], "unreachable")

    def test_hermes_passes_keyword_arguments_the_handler_ignores(self):
        info = self.call("workspace_info", {}, task_id="t-1", session_id="s-1", user_task="hello")
        self.assertEqual(info["workspace"]["slug"], WORKSPACE_SLUG)
        self.assertEqual(json.loads(self.ctx.tools["workspace_info"]["handler"](None))["workspace"]["slug"], WORKSPACE_SLUG)

    def test_a_renewed_token_file_is_used_by_the_next_call(self):
        directory = tempfile.TemporaryDirectory(prefix="lumi-agent-")
        self.addCleanup(directory.cleanup)
        token_file = Path(directory.name) / "token"
        token_file.write_text(self.testing.mint_token(OWNER_ID, ttl=-60) + "\n", encoding="utf-8")
        self.configure({"LUMI_CORE_URL": self.fake.base_url, "LUMI_WORKSPACE": WORKSPACE_SLUG, "LUMI_TOKEN_FILE": str(token_file)})
        self.assertEqual(self.call("workspace_info")["error"]["code"], "unauthorized")
        fresh = self.testing.mint_token(OWNER_ID)
        token_file.write_text(fresh + "\n", encoding="utf-8")
        self.assertEqual(self.call("workspace_info")["workspace"]["slug"], WORKSPACE_SLUG)
        self.assertEqual(self.fake.requests[-1].headers["authorization"], f"Bearer {fresh}")
        token_file.unlink()
        gone = self.call("workspace_info")
        self.assertEqual((gone["error"]["code"], gone["error"]["message"]), ("not_configured", "Lumi is not configured: LUMI_TOKEN_FILE names a file that could not be read (FileNotFoundError)."))

    def test_the_client_is_kept_between_calls_and_rebuilt_when_a_setting_changes(self):
        self.call("workspace_info")
        first = self.agent._core
        self.call("objects_list")
        self.assertIs(self.agent._core, first)
        self.configure({**self.env, "LUMI_AGENT_ID": "acme.ops.other"})
        self.assertEqual(self.call("workspace_info")["acting"]["agent_id"], "acme.ops.other")
        self.assertIsNot(self.agent._core, first)

    def test_a_failure_nobody_planned_is_an_error_payload_without_the_token(self):
        def boom(*_args, **_kwargs):
            raise RuntimeError(f"surprise near Bearer {self.token}")

        with mock.patch.object(self.agent.lumi_tools, "invoke_tool", boom), self.assertLogs(self.agent.log, level="WARNING") as logs:
            answer = self.call("workspace_info")
        self.assertEqual(answer, {"error": {"code": "internal_error", "message": "workspace_info failed inside the Lumi plugin (RuntimeError)."}})
        logged = "\n".join(logs.output)
        self.assertIn("surprise near Bearer [redacted]", logged)
        self.assertNotIn(self.token, logged)

    def test_a_core_that_echoes_the_token_does_not_get_it_into_the_answer(self):
        url, _seen = support.canned_server(self, 400, json.dumps({"code": "X", "message": f"bad header Bearer {self.token}"}).encode())
        self.configure({**self.env, "LUMI_CORE_URL": url})
        text = self.ctx.tools["workspace_info"]["handler"]({})
        self.assertNotIn(self.token, text)
        self.assertIn("[redacted]", json.loads(text)["error"]["message"])

    def test_the_other_tools_answer_against_the_core(self):
        doc = self.call("doc_put", {"title": "Runbook", "body": "# Steps\n\n1. Read."})
        self.assertEqual(self.call("doc_get", {"doc": doc["id"]})["body"], "# Steps\n\n1. Read.")
        task = self.call("task_create", {"title": "Check the runbook"})
        self.assertEqual(self.call("task_update", {"id": task["id"], "status": "done"})["id"], task["id"])
        self.assertEqual(self.call("record_update", {"id": task["id"], "values": {"name": "Checked"}})["title"], "Checked")
        self.assertIn(task["id"], json.dumps(self.call("records_search", {"object": "tasks", "text": "Checked"})))
        self.assertEqual({entry["slug"] for entry in self.call("objects_list")["objects"]}, {"agents", "decisions", "docs", "journal", "projects", "requests", "tasks"})
        self.assertIn("archived_at", self.call("record_archive", {"id": task["id"]}))
        recent = self.call("activity_recent", {"limit": 5})
        self.assertEqual({event["actor"] for event in recent["events"]}, {f"human:{OWNER_ID}"})
        self.assertEqual({request.method for request in self.fake.requests}, {"GET", "HEAD", "POST", "PATCH"})


if __name__ == "__main__":
    unittest.main()
