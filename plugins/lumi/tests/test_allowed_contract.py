"""Step 3: the allowed list is what ``contracts/core-api.md`` documents and nothing else.

The contract is not on the gateway host, so the list is data in ``dashboard/lumi_plugin/allowed.py``.
This test reads the contract and fails when the data and the file disagree, in either direction.

    <hermes>/.venv/bin/python -m unittest discover -s plugins/lumi/tests -v
"""

from __future__ import annotations

import re
import unittest

from support import REPO_ROOT, library

allowed = library("allowed")

CONTRACT = REPO_ROOT / allowed.CONTRACT


def section(text: str, heading: str) -> str:
    """The body of one ``## heading`` section of the contract."""
    return text.split(f"\n## {heading}", 1)[1].split("\n## ", 1)[0]


def table_rows(body: str) -> list[list[str]]:
    """The cells of each data row of the first markdown table in ``body``."""
    rows = [line for line in body.splitlines() if line.startswith("|")]
    return [[cell.strip() for cell in line.strip("|").split("|")] for line in rows[2:]]


class AllowedListFollowsTheContract(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not CONTRACT.exists():
            raise unittest.SkipTest(f"needs the repository checkout ({allowed.CONTRACT})")
        cls.text = CONTRACT.read_text(encoding="utf-8")

    def test_tables_methods_and_columns(self):
        found = {}
        for name, access, body in re.findall(r"^### `(\w+)` — ([a-z ]+)\n\n(.*?)(?=^### |^## )", self.text, re.MULTILINE | re.DOTALL):
            columns = re.match(r"`([a-z_,]+)`", body)
            self.assertIsNotNone(columns, f"{name}: the first line after the heading is the column list")
            found[name] = (access, tuple(columns.group(1).split(",")))
        self.assertEqual(sorted(found), sorted(allowed.TABLES))
        self.assertIn(f"The client touches {('zero one two three four five six seven'.split())[len(found)]} tables", self.text)
        methods_of = {"read": ("GET",), "read and write": ("GET", "POST", "PATCH")}
        for name, (access, columns) in found.items():
            with self.subTest(table=name):
                self.assertEqual(allowed.TABLES[name].columns, columns)
                self.assertEqual(allowed.TABLES[name].methods, methods_of[access])
                self.assertEqual(bool(allowed.TABLES[name].insert or allowed.TABLES[name].update), access == "read and write")

    def test_write_bodies(self):
        writes = self.text.split("\nWrites:\n", 1)[1].split("\n### ", 1)[0]
        post = re.search(r"- `POST` with body `(\{.*?\})`", writes).group(1)
        patch = re.search(r"- `PATCH` with body `(\{.*?\})`", writes).group(1)
        records = allowed.TABLES["workspace_records"]
        self.assertEqual(sorted(re.findall(r'"(\w+)":', post)), sorted(records.insert))
        self.assertEqual(sorted(re.findall(r'"(\w+)":', patch)), sorted(records.update))
        self.assertIn("filters\n  `id=eq.<uuid>` + `updated_at=eq.<token>`", writes, "the update names one row and carries the guard")
        self.assertIn("`POST` sends\n  no `select`", self.text)

    def test_rpc_functions(self):
        body = section(self.text, "RPC functions")
        documented = {}
        for name, signature, *_rest in table_rows(body):
            arguments = re.match(r"`\((.*?)\) →", signature).group(1)
            documented[name.strip("`")] = tuple(part.split()[0] for part in arguments.split(",") if part.strip())
        self.assertEqual(documented, allowed.RPC_FUNCTIONS)
        not_used = body.split("**not** used by this client:", 1)[1]
        others = set(re.findall(r"`(\w+)\(", not_used)) | set(re.findall(r"^- `(\w+)`", not_used, re.MULTILINE)) | set(re.findall(r", `(\w+)`", not_used))
        self.assertGreaterEqual(others, {"lumi_activity_last_by_entity_type", "accept_workspace_invite", "promote_record_proposal", "reject_record_proposal", "submit_record_write"})
        self.assertEqual(others & set(allowed.RPC_FUNCTIONS), set())
        for name in others:
            with self.assertRaises(allowed.Refused):
                allowed.check_envelope({"method": "POST", "path": f"rpc/{name}", "body": {}})

    def test_request_headers_row_for_row(self):
        rows = [(header.strip("`"), where, re.match(r"`([^`]+)`", value).group(1)) for header, where, value in table_rows(section(self.text, "Headers the client sends"))]
        credential = [row for row in rows if row[0] in allowed.DROPPED_HEADERS]
        self.assertEqual(credential, [("authorization", "when a token is available", "Bearer <jwt>")])
        self.assertEqual([row for row in rows if row not in credential], list(allowed.REQUEST_HEADERS))
        self.assertEqual(sorted({header for header, _where, _value in rows}), sorted({*allowed.HEADER_NAMES, *allowed.DROPPED_HEADERS}))

    def test_query_grammar(self):
        body = section(self.text, "Query grammar used (the whole subset)")
        filters = body.split("- Filters:", 1)[1].split("\n- ", 1)[0]
        self.assertEqual(tuple(re.findall(r"`col=(\w+)\.", filters)), allowed.FILTER_OPERATORS)
        self.assertIn("`col=is.null`", filters)
        self.assertIn("`col=in.(v1,v2)`", filters)
        keywords = re.findall(r"^- `(\w+)=", body, re.MULTILINE)
        self.assertEqual(sorted(keywords), sorted(allowed.QUERY_KEYWORDS))
        self.assertIn(f'- `or=(values->>title.{allowed.SEARCH_OPERATOR}."*term*",…)` — one level, for search only.', body)

    def test_methods(self):
        body = section(self.text, "Per-method request table")
        used = set(re.findall(r"`(GET|POST|PATCH|PUT|DELETE|HEAD|OPTIONS)\b", body)) | set(re.findall(r"\b(GET|POST|PATCH|PUT|DELETE|HEAD|OPTIONS) [a-z]", body))
        self.assertEqual(sorted(used), sorted(allowed.METHODS))
        self.assertIn("- No deletes:", self.text)
        self.assertNotIn("DELETE", allowed.METHODS)

    def test_every_path_of_the_per_method_table_is_on_the_list(self):
        body = section(self.text, "Per-method request table")
        paths = set(re.findall(r"(?:GET|POST|PATCH) ([a-z_/]+)", body))
        known = set(allowed.TABLES) | {allowed.RPC_PREFIX + name for name in allowed.RPC_FUNCTIONS}
        self.assertEqual(paths, known)

    def test_envelope_fields_are_the_transport_request(self):
        source = REPO_ROOT / "packages" / "lumi-client" / "src" / "transport.ts"
        if not source.exists():
            self.skipTest("needs the repository checkout (packages/lumi-client)")
        declared = source.read_text(encoding="utf-8").split("export type LumiTransportRequest = {", 1)[1].split("\n}", 1)[0]
        self.assertEqual(sorted(re.findall(r"^  (\w+)\??:", declared, re.MULTILINE)), sorted(allowed.ENVELOPE_FIELDS))


if __name__ == "__main__":
    unittest.main()
