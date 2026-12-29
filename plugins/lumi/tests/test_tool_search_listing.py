"""What ``tool_search`` shows a model of the 14 Lumi tools, at Hermes ``v0.23.2``.

The listing inside the ``tool_search`` description is built by ``_short_desc`` in
``tools/tool_search_catalog.py`` (tag ``v0.23.2``, lines 211-231): the first sentence, then
clipped on a word boundary. The code caps that line at 80 characters
(``CATALOG_SUMMARY_MAX_CHARS``). The user guide on the same tag says 60
(``website/docs/user-guide/features/tool-search.md``, the ``listing`` row). This test prints
both and says, for the 60-character cut, whether the line still tells a model what the tool
is for. It does not edit ``contracts/agent-tools.json``.

    python3 -W ignore -m unittest plugins.lumi.tests.test_tool_search_listing -v
"""

from __future__ import annotations

import json
import re
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
CONTRACT = REPO_ROOT / "contracts" / "agent-tools.json"

# ``tools/tool_search_catalog.py`` at v0.23.2. ``e.g.`` / ``i.e.`` / ``etc.`` do not end a sentence.
_SENTENCE_END = re.compile(r"(?<!\be\.g)(?<!\bi\.e)(?<!\betc)[.!?](?=\s|$)")
CODE_CAP = 80  # CATALOG_SUMMARY_MAX_CHARS
DOCS_CAP = 60  # the figure the user guide states, and the cut this card judges

# A 60-character line still tells what the tool is for when it keeps this opening.
# ``workspace_info`` does not: its first sentence is "Start here."
STILL_TELLS = {
    "activity_recent": "Lists the latest changes",
    "ask_human": "Asks the human a question",
    "ask_decision": "Asks the human to decide",
    "doc_get": "Reads a doc",
    "doc_put": "Writes the markdown body",
    "objects_list": "Lists the workspace's objects",
    "record_archive": "Archives a record",
    "record_create": "Creates a record",
    "record_get": "Reads one record",
    "record_update": "Changes some properties",
    "records_search": "Finds records of one object",
    "task_create": "Creates a task",
    "task_update": "Changes a task",
}
DOES_NOT_TELL = {"workspace_info": "Start here."}


def short_desc(description: str, max_chars: int) -> str:
    """``_short_desc`` from Hermes ``v0.23.2`` (``tools/tool_search_catalog.py``)."""
    text = " ".join((description or "").split())
    match = _SENTENCE_END.search(text)
    text = text[: match.end()] if match else text
    if len(text) <= max_chars:
        return text
    clipped = text[:max_chars]
    clipped = clipped.rsplit(" ", 1)[0] if " " in clipped else clipped
    return clipped.rstrip(",;: ") + "…"


def catalog_lines(tools: list[dict], max_chars: int) -> list[str]:
    """The lines of one ``lumi`` group, sorted by name, as the listing renders them."""
    lines = []
    for tool in sorted(tools, key=lambda item: item["name"]):
        summary = short_desc(tool["description"], max_chars)
        lines.append(f"- {tool['name']}: {summary}" if summary else f"- {tool['name']}")
    return lines


def load_tools() -> list[dict]:
    return json.loads(CONTRACT.read_text(encoding="utf-8"))["tools"]


class ToolSearchListing(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not CONTRACT.is_file():
            raise unittest.SkipTest("needs the repository checkout (contracts/agent-tools.json)")
        cls.tools = load_tools()

    def test_the_listing_tool_search_carries_and_the_sixty_character_cut(self):
        self.assertEqual(len(self.tools), 14)
        names = {tool["name"] for tool in self.tools}
        self.assertEqual(names, set(STILL_TELLS) | set(DOES_NOT_TELL))

        carried = catalog_lines(self.tools, CODE_CAP)
        at_sixty = catalog_lines(self.tools, DOCS_CAP)
        print()
        print("tool_search listing for the 14 Lumi tools at Hermes v0.23.2")
        print("code cap 80 (CATALOG_SUMMARY_MAX_CHARS); the user guide says 60")
        print("lumi tools (14):")
        for line in carried:
            print(line)
        print()
        print("first sentence cut at 60 characters:")
        for line in at_sixty:
            name = line.split(":", 1)[0].removeprefix("- ")
            tells = name in STILL_TELLS
            print(f"{'yes' if tells else 'NO '}  {line}")

        by_name = {}
        for line in at_sixty:
            name, _, summary = line.partition(": ")
            by_name[name.removeprefix("- ")] = summary
        for name, opening in STILL_TELLS.items():
            self.assertTrue(by_name[name].startswith(opening), by_name[name])
        for name, summary in DOES_NOT_TELL.items():
            self.assertEqual(by_name[name], summary)
        # The code's 80-character line does not rescue workspace_info: the first sentence is shorter.
        carried_info = next(line for line in carried if line.startswith("- workspace_info:"))
        self.assertEqual(carried_info, "- workspace_info: Start here.")


if __name__ == "__main__":
    unittest.main()
