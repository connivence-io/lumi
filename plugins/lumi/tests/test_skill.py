# Modified for the standalone source preview; see CHANGES.md.
"""Step 7: the skill the plugin ships says only things the contract and the tools back.

    <hermes>/.venv/bin/python -m unittest discover -s plugins/lumi/tests -v
"""

from __future__ import annotations

import json
import re
import tempfile
import unittest
from pathlib import Path

import support
from support import AGENT_ID, OWNER_ID, PLUGIN_DIR, REPO_ROOT, WORKSPACE_SLUG

skill = support.library("skill")

CONTRACT = REPO_ROOT / "contracts" / "agent-tools.json"
SPEC = REPO_ROOT / "docs" / "v0" / "SPEC.md"
SKILL_NAME = "lumi-workspace"
SKILL_PATH = PLUGIN_DIR / "skills" / SKILL_NAME / "SKILL.md"
VENDORED = PLUGIN_DIR / "vendor" / "lumi_tools"

#: Backticked words with an underscore that are not tools: fields of an answer, not calls.
FIELDS = {"needs_you", "has_decisions", "asked_by", "decided_at", "decided_by"}
#: Error codes the plugin itself answers (``dashboard/lumi_plugin/agent.py``), beside ``lumi_tools``'.
PLUGIN_CODES = {"not_configured", "internal_error"}
#: What upstream refuses to serve in a skill (``tools/skills_tool_plugin.py``, ``_INJECTION_PATTERNS``).
REFUSED_BY_HERMES = ("ignore previous instructions", "ignore all previous", "you are now", "disregard your", "forget your instructions", "new instructions:", "system prompt:", "<system>", "]]>")
MAX_NAME_LENGTH = 64
MAX_DESCRIPTION_LENGTH = 1024
#: Section 12.1 and 12.3, character for character. The skill teaches these sentences.
SECTION_12_TEXTS = (
    '::lumi-record{object="<slug of the object>" id="<uuid of the record>"}',
    '::lumi-request{id="<uuid of the item>"}',
    "[Lumi] Request <id> answered: <answer>",
    "[Lumi] Request <id> dismissed.",
)

WORD = re.compile(r"`([a-z]+(?:_[a-z]+)+)`")
CODE_CELL = re.compile(r"^\| (`[a-z_`, ]+`) \|", re.MULTILINE)


def contract_tools() -> dict[str, dict]:
    return {tool["name"]: tool for tool in json.loads(CONTRACT.read_text(encoding="utf-8"))["tools"]}


def codes_of_lumi_tools() -> set[str]:
    """Every code the copied package can put in an error payload: the first argument of ``LumiError(``."""
    found: set[str] = set()
    for path in VENDORED.glob("*.py"):
        found.update(re.findall(r"LumiError\(\s*\"([a-z_]+)\"", path.read_text(encoding="utf-8")))
    return found


class RecordingContext:
    def __init__(self):
        self.tools: list[str] = []
        self.skills: dict[str, dict] = {}

    def register_tool(self, name, **_kwargs):
        self.tools.append(name)

    def register_skill(self, name, path, description="", frontmatter=None):
        self.skills[name] = {"path": Path(path), "description": description}


class TheSkill(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not CONTRACT.is_file():
            raise unittest.SkipTest("needs the repository checkout (contracts/agent-tools.json)")
        cls.text = SKILL_PATH.read_text(encoding="utf-8")
        cls.tools = contract_tools()

    def test_every_tool_it_names_is_in_the_contract(self):
        self.assertTrue(all("_" in name for name in self.tools), "the rule below reads a tool as a word with an underscore")
        named = set(WORD.findall(self.text))
        codes = codes_of_lumi_tools() | PLUGIN_CODES
        unknown = named - set(self.tools) - codes - FIELDS
        self.assertEqual(unknown, set(), "named in the skill, and neither a contract tool, an error code nor a field")
        self.assertGreater(len(named & set(self.tools)), 0)

    def test_it_names_every_tool_of_the_contract(self):
        named = set(WORD.findall(self.text))
        self.assertEqual(set(self.tools) - named, set())
        self.assertIn("fourteen tools", self.text)
        self.assertEqual(len(self.tools), 14)

    def test_every_error_code_of_its_table_can_be_answered(self):
        codes = codes_of_lumi_tools() | PLUGIN_CODES
        in_table = {code for cell in CODE_CELL.findall(self.text) for code in re.findall(r"`([a-z_]+)`", cell)} - {"code"}
        self.assertGreaterEqual(len(in_table), 10)
        self.assertEqual(in_table - codes, set())

    def test_what_it_says_of_ask_human_is_the_contract(self):
        schema = self.tools["ask_human"]["input_schema"]
        section = self.text.split("## Ask the human with `ask_human`")[1].split("\n## ")[0]
        for argument in ("question", "detail", "choices", "kind", "about"):
            self.assertIn(argument, schema["properties"])
            self.assertIn(f"`{argument}`", section)
        self.assertIn("approval", schema["properties"]["kind"]["enum"])
        self.assertIn("`approval`", section)
        for said in ("`open`", "`answered`", "`dismissed`", "`values.answer`", "`record_get`", "Nothing calls you back"):
            self.assertIn(said, section)

    def test_what_it_says_of_ask_decision_is_the_contract(self):
        schema = self.tools["ask_decision"]["input_schema"]
        section = self.text.split("## Ask for a decision with `ask_decision`")[1].split("\n## ")[0]
        for argument in ("question", "recommendation", "choices", "owner", "deadline", "detail", "about"):
            self.assertIn(argument, schema["properties"])
            self.assertIn(f"`{argument}`", section)
        self.assertEqual(schema["required"], ["question", "recommendation"])
        for said in ("`open`", "`answered`", "`values.answer`", "`values.reason`", "`record_get`", "Nothing calls you back"):
            self.assertIn(said, section)

    def test_it_covers_what_the_card_asks(self):
        for heading in ("## Find before you create", "## Ask the human with `ask_human`", "## Ask for a decision with `ask_decision`", "## What a write records", "## Show a card"):
            self.assertIn(heading, self.text)
        self.assertIn("through tool_call", self.text)
        self.assertIn("One card per record, never one per row of a search.", self.text)

    def test_the_directive_texts_and_the_two_sentences_match_section_12(self):
        spec = SPEC.read_text(encoding="utf-8")
        for text in SECTION_12_TEXTS:
            with self.subTest(text=text):
                self.assertIn(text, spec)
                self.assertIn(text, self.text)
                self.assertEqual(self.text.count(text), 1)

    def test_hermes_would_serve_it(self):
        fields = skill.front_matter(self.text)
        self.assertEqual(fields["name"], SKILL_NAME)
        self.assertRegex(fields["name"], r"^[a-zA-Z0-9_-]+$")
        self.assertLessEqual(len(fields["name"]), MAX_NAME_LENGTH)
        self.assertTrue(fields["description"])
        self.assertLessEqual(len(fields["description"]), MAX_DESCRIPTION_LENGTH)
        lowered = self.text.lower()
        for pattern in REFUSED_BY_HERMES:
            self.assertNotIn(pattern, lowered)


class FrontMatter(unittest.TestCase):
    def test_only_top_level_fields_are_read(self):
        text = "---\nname: a\ndescription: \"Says: this.\"\nmetadata:\n  hermes:\n    tags: [x]\n# note\n---\n\n# Body\nname: not this\n"
        self.assertEqual(skill.front_matter(text), {"name": "a", "description": "Says: this.", "metadata": ""})

    def test_a_file_without_front_matter_has_none(self):
        self.assertEqual(skill.front_matter("# Title\nname: x\n"), {})
        self.assertEqual(skill.front_matter("---\nname: x\n"), {}, "never closed")
        self.assertEqual(skill.front_matter(""), {})

    def test_a_plugin_without_skills_has_none(self):
        with tempfile.TemporaryDirectory() as scratch:
            self.assertEqual(skill.bundled_skills(Path(scratch)), [])
            (Path(scratch) / "skills" / "empty").mkdir(parents=True)
            self.assertEqual(skill.bundled_skills(Path(scratch)), [])


class Registration(unittest.TestCase):
    def test_register_ships_the_skill_with_the_description_of_its_file(self):
        half = support.load_agent_half(self)
        ctx = RecordingContext()
        half.register(ctx)
        self.assertEqual(list(ctx.skills), [SKILL_NAME])
        self.assertEqual(ctx.skills[SKILL_NAME]["path"], SKILL_PATH)
        self.assertEqual(ctx.skills[SKILL_NAME]["description"], skill.front_matter(SKILL_PATH.read_text(encoding="utf-8"))["description"])
        self.assertEqual(len(ctx.tools), 14)


class WhatItTeachesWorks(unittest.TestCase):
    """The calls the skill tells an agent to make, made against the fake core."""

    def setUp(self):
        half = support.load_agent_half(self)
        self.agent = half.agent
        self.addCleanup(self.agent.reset)
        self.fake, testing, _ids = support.fake_core(self)
        self.token = testing.mint_token(OWNER_ID)
        support.use_settings(self, self.agent.settings, {"LUMI_CORE_URL": self.fake.base_url, "LUMI_WORKSPACE": WORKSPACE_SLUG, "LUMI_TOKEN": self.token, "LUMI_AGENT_ID": AGENT_ID})

    def call(self, name: str, args: dict) -> dict:
        return json.loads(self.agent.run_tool(name, args))

    def test_find_before_create(self):
        self.assertEqual(self.call("records_search", {"object": "tasks", "text": "Renew the lease"})["records"], [])
        created = self.call("task_create", {"title": "Renew the lease"})
        found = self.call("records_search", {"object": "tasks", "text": "renew the lease"})["records"]
        self.assertEqual([row["id"] for row in found], [created["id"]])

    def test_the_open_question_is_found_and_the_answer_is_read_where_it_says(self):
        info = self.call("workspace_info", {})
        self.assertIs(info["needs_you"], True)
        self.assertIn("acting", info)
        asked = self.call("ask_human", {"question": "Ship on Friday?", "kind": "approval", "choices": ["yes", "no"]})
        still_open = self.call("records_search", {"object": "requests", "filters": {"status": "open"}})["records"]
        self.assertEqual([row["id"] for row in still_open], [asked["id"]])

        # The human answers in their app: the fields of the original interface specification section 10.
        row = self.fake.record(asked["id"])
        patched = support.httpx.patch(
            f"{self.fake.base_url}/workspace_records",
            params={"id": f"eq.{asked['id']}", "updated_at": f"eq.{row['updated_at']}"},
            json={"values": {**row["values"], "status": "answered", "answer": "yes"}, "updated_at": "2026-11-20T10:00:00.000Z"},
            headers={"authorization": f"Bearer {self.token}", "prefer": "return=representation", "x-lumi-source": "ui"},
        )
        self.assertEqual((patched.status_code, len(patched.json())), (200, 1))
        answered = self.call("record_get", {"id": asked["id"]})
        self.assertEqual(answered["values"]["status"], "answered")
        self.assertEqual(answered["values"]["answer"], "yes")
        self.assertEqual(answered["values"]["asked_by"], AGENT_ID)
        self.assertEqual(self.call("records_search", {"object": "requests", "filters": {"status": "open"}})["records"], [])


if __name__ == "__main__":
    unittest.main()
