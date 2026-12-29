"""The ``card`` field section 12.4 adds to a successful tool result, in the Hermes agent half only.

    python3 -W ignore -m unittest plugins.lumi.tests.test_card -v
    <hermes>/.venv/bin/python -W ignore -m unittest discover -s plugins/lumi/tests -v
"""

from __future__ import annotations

import json
import unittest
from unittest import mock

import support
from support import AGENT_ID, OWNER_ID, WORKSPACE_SLUG

card = support.library("card")

GOOD_ID = "33333333-3333-4333-8333-333333333333"

#: Which directive a successful result of each contract tool carries. None means no ``card`` key.
EXPECTATION = {
    "record_get": "record",
    "record_create": "record",
    "record_update": "record",
    "record_archive": "record",
    "task_create": "record",
    "task_update": "record",
    "doc_get": "docs",
    "doc_put": "docs",
    "ask_human": "request",
    "ask_decision": "decisions",
    "workspace_info": None,
    "objects_list": None,
    "records_search": None,
    "activity_recent": None,
}


def record_card(object_slug: str, record_id: str) -> str:
    return f'::lumi-record{{object="{object_slug}" id="{record_id}"}}'


def request_card(item_id: str) -> str:
    return f'::lumi-request{{id="{item_id}"}}'


class TheDirective(unittest.TestCase):
    """Pure checks: the wrapper decides from the tool name and the result, and does not call the core."""

    def test_the_fourteen_tools_are_the_contract(self):
        self.assertEqual(len(EXPECTATION), 14)
        self.assertEqual(
            card.RECORD_TOOLS | card.DOC_TOOLS | card.QUESTION_TOOLS | card.DECISION_TOOLS,
            {name for name, kind in EXPECTATION.items() if kind is not None},
        )

    def test_a_record_tool_copies_object_and_id(self):
        payload = {"id": GOOD_ID, "object": "tasks", "title": "Write the backend"}
        for name in sorted(card.RECORD_TOOLS):
            with self.subTest(tool=name):
                attached = card.attach_card(name, payload)
                self.assertEqual(attached["card"], record_card("tasks", GOOD_ID))
                self.assertNotIn("card", payload)

    def test_a_doc_tool_uses_the_object_docs_even_when_the_result_has_none(self):
        payload = {"id": GOOD_ID, "slug": "runbook", "title": "Runbook", "body": "# Steps"}
        for name in sorted(card.DOC_TOOLS):
            with self.subTest(tool=name):
                self.assertEqual(card.attach_card(name, payload)["card"], record_card("docs", GOOD_ID))
        # A doc slug in the result is not the object of the directive.
        self.assertEqual(
            card.attach_card("doc_put", {**payload, "object": "notes"})["card"],
            record_card("docs", GOOD_ID),
        )

    def test_ask_human_is_the_question_directive(self):
        payload = {"id": GOOD_ID, "status": "open", "title": "Ship on Friday?"}
        self.assertEqual(card.attach_card("ask_human", payload)["card"], request_card(GOOD_ID))

    def test_ask_decision_is_a_record_card_on_the_decisions_object(self):
        payload = {"id": GOOD_ID, "status": "open", "question": "Ship on Friday?", "recommendation": "Yes"}
        self.assertEqual(card.attach_card("ask_decision", payload)["card"], record_card("decisions", GOOD_ID))

    def test_a_tool_with_no_card_keeps_none_even_when_the_result_has_an_id(self):
        payload = {"id": GOOD_ID, "object": "tasks", "records": [{"id": GOOD_ID}]}
        for name in ("workspace_info", "objects_list", "records_search", "activity_recent", "lumi_ping"):
            with self.subTest(tool=name):
                self.assertIs(card.attach_card(name, payload), payload)
                self.assertNotIn("card", payload)

    def test_a_bad_id_gets_no_card(self):
        bad_ids = (
            "not-a-uuid",
            "33333333-3333-4333-8333-33333333333",  # one hex short
            "33333333-3333-4333-8333-3333333333333",  # one hex long
            "33333333333343338333333333333333",  # no hyphens
            "{33333333-3333-4333-8333-333333333333}",
            "33333333-3333-4333-8333-333333333333 ",
            "",
            None,
            12,
            ["33333333-3333-4333-8333-333333333333"],
        )
        for record_id in bad_ids:
            with self.subTest(record_id=record_id):
                payload = {"id": record_id, "object": "tasks", "title": "x"}
                for name in ("record_get", "record_create", "doc_get", "ask_human", "ask_decision"):
                    attached = card.attach_card(name, payload)
                    self.assertNotIn("card", attached)
                    self.assertIs(attached, payload)

    def test_a_bad_slug_gets_no_card(self):
        bad_slugs = ("Tasks", "bad slug", "../tasks", "tasks.extra", "", None, "a" * 65, "-tasks", "tasks ")
        for slug in bad_slugs:
            with self.subTest(slug=slug):
                payload = {"id": GOOD_ID, "object": slug}
                attached = card.attach_card("record_create", payload)
                self.assertNotIn("card", attached)
                self.assertIs(attached, payload)
        for slug in ("tasks", "content_item", "cursor-jev-review", "a", "docs"):
            with self.subTest(slug=slug):
                self.assertEqual(
                    card.attach_card("record_get", {"id": GOOD_ID, "object": slug})["card"],
                    record_card(slug, GOOD_ID),
                )

    def test_an_error_payload_gets_no_card(self):
        payload = {
            "error": {"code": "not_found", "message": "No such record."},
            "id": GOOD_ID,
            "object": "tasks",
        }
        for name in EXPECTATION:
            with self.subTest(tool=name):
                attached = card.attach_card(name, payload)
                self.assertIs(attached, payload)
                self.assertNotIn("card", attached)
        self.assertIsNone(card.directive_for("record_get", "not a dict"))
        self.assertIsNone(card.directive_for("record_get", None))

    def test_an_uppercase_uuid_is_kept_as_the_result_wrote_it(self):
        record_id = GOOD_ID.upper()
        self.assertEqual(
            card.attach_card("ask_human", {"id": record_id})["card"],
            request_card(record_id),
        )


class AgainstTheCore(unittest.TestCase):
    """Each of the 14 tools, run through the handler the way Hermes calls it."""

    def setUp(self):
        half = support.load_agent_half(self)
        self.agent = half.agent
        self.addCleanup(self.agent.reset)
        self.handler = {spec["name"]: half.agent.handler_for(spec["name"]) for spec in half.agent.tool_specs()}
        self.fake, testing, _ids = support.fake_core(self)
        self.token = testing.mint_token(OWNER_ID)
        support.use_settings(
            self,
            self.agent.settings,
            {
                "LUMI_CORE_URL": self.fake.base_url,
                "LUMI_WORKSPACE": WORKSPACE_SLUG,
                "LUMI_TOKEN": self.token,
                "LUMI_AGENT_ID": AGENT_ID,
            },
        )

    def call(self, name: str, args: dict | None = None) -> dict:
        text = self.handler[name](args or {})
        self.assertNotIn(self.token, text)
        return json.loads(text)

    def test_each_tool_gets_the_card_section_12_names_and_nothing_else_does(self):
        created = self.call("record_create", {"object": "tasks", "values": {"name": "Write the backend"}})
        record_id = created["id"]
        task = self.call("task_create", {"title": "Check the runbook"})
        doc = self.call("doc_put", {"title": "Runbook", "body": "# Steps"})
        asked = self.call("ask_human", {"question": "Ship on Friday?", "kind": "approval", "choices": ["yes", "no"]})
        decided = self.call("ask_decision", {"question": "Ship on Friday?", "recommendation": "Yes, the build is green", "choices": ["yes", "no"]})

        answers = {
            "record_create": created,
            "record_get": self.call("record_get", {"id": record_id}),
            "record_update": self.call("record_update", {"id": record_id, "values": {"name": "Write the backend again"}}),
            "record_archive": self.call("record_archive", {"id": record_id}),
            "task_create": task,
            "task_update": self.call("task_update", {"id": task["id"], "status": "done"}),
            "doc_put": doc,
            "doc_get": self.call("doc_get", {"doc": doc["id"]}),
            "ask_human": asked,
            "ask_decision": decided,
            "workspace_info": self.call("workspace_info"),
            "objects_list": self.call("objects_list"),
            "records_search": self.call("records_search", {"object": "tasks", "text": "backend"}),
            "activity_recent": self.call("activity_recent", {"limit": 5}),
        }
        self.assertEqual(set(answers), set(EXPECTATION))
        for name, kind in EXPECTATION.items():
            with self.subTest(tool=name):
                answer = answers[name]
                self.assertNotIn("error", answer)
                if kind is None:
                    self.assertNotIn("card", answer)
                elif kind == "request":
                    self.assertEqual(answer["card"], request_card(answer["id"]))
                elif kind == "decisions":
                    self.assertEqual(answer["card"], record_card("decisions", answer["id"]))
                elif kind == "docs":
                    self.assertEqual(answer["card"], record_card("docs", answer["id"]))
                else:
                    self.assertEqual(answer["card"], record_card(answer["object"], answer["id"]))
                    self.assertNotEqual(answer["object"], "docs")

    def test_an_error_from_the_core_has_no_card(self):
        cases = [
            ("record_get", {"id": "not-a-uuid"}),
            ("record_get", {"id": "44444444-4444-4444-8444-444444444444"}),
            ("record_create", {"object": "nope", "values": {"name": "x"}}),
            ("ask_human", {"question": ""}),
        ]
        for name, args in cases:
            with self.subTest(tool=name, args=args):
                answer = self.call(name, args)
                self.assertIn("error", answer)
                self.assertNotIn("card", answer)
                self.assertNotIn("card", json.dumps(answer))

    def test_the_handler_adds_no_card_when_the_tool_returns_a_bad_id(self):
        """The tools refuse a bad id themselves. The wrapper still drops one if a result carries it."""
        bad = {"id": "not-a-uuid", "object": "tasks", "title": "x"}
        with mock.patch.object(self.agent.lumi_tools, "invoke_tool", return_value=(True, dict(bad))):
            answer = self.call("record_create", {"object": "tasks", "values": {"name": "x"}})
        self.assertEqual(answer, bad)
        self.assertNotIn("card", answer)

    def test_the_handler_does_not_mutate_the_tool_result_and_skips_an_error_flagged_success(self):
        payload = {"id": GOOD_ID, "object": "projects", "title": "Launch"}
        with mock.patch.object(self.agent.lumi_tools, "invoke_tool", return_value=(True, payload)):
            answer = self.call("record_get", {"id": GOOD_ID})
        self.assertEqual(answer["card"], record_card("projects", GOOD_ID))
        self.assertNotIn("card", payload)
        errored = {"error": {"code": "not_found", "message": "gone"}, "id": GOOD_ID, "object": "projects"}
        with mock.patch.object(self.agent.lumi_tools, "invoke_tool", return_value=(True, errored)):
            answer = self.call("record_get", {"id": GOOD_ID})
        self.assertEqual(answer, errored)
        self.assertNotIn("card", answer)

    def test_a_missing_setting_is_an_error_without_a_card(self):
        support.use_settings(self, self.agent.settings, {"LUMI_CORE_URL": self.fake.base_url})
        for name in EXPECTATION:
            with self.subTest(tool=name):
                answer = self.call(name, {})
                self.assertEqual(answer["error"]["code"], "not_configured")
                self.assertNotIn("card", answer)


if __name__ == "__main__":
    unittest.main()
