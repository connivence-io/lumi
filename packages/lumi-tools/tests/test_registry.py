from __future__ import annotations

import inspect
import json
import subprocess
import sys
from pathlib import Path

import pytest

from conftest import World
from lumi_tools import TOOLS, LumiError, build_contract, call_tool, get_tool, invoke_tool, render_contract
from lumi_tools.argcheck import check

PACKAGE = Path(__file__).resolve().parents[1]
REPO_ROOT = PACKAGE.parents[1]
CONTRACT = REPO_ROOT / "contracts" / "agent-tools.json"
GENERATOR = PACKAGE / "scripts" / "generate_contract.py"

CARD_TOOLS = [
    "workspace_info",
    "objects_list",
    "records_search",
    "record_get",
    "record_create",
    "record_update",
    "record_archive",
    "doc_get",
    "doc_put",
    "task_create",
    "task_update",
    "ask_human",
    "ask_decision",
    "activity_recent",
]


def test_the_registry_holds_exactly_the_card_tools() -> None:
    assert [tool.name for tool in TOOLS] == CARD_TOOLS
    assert {tool.name for tool in TOOLS if tool.read_only} == {
        "workspace_info", "objects_list", "records_search", "record_get", "doc_get", "activity_recent",
    }


@pytest.mark.parametrize("tool", TOOLS, ids=lambda tool: tool.name)
def test_schema_and_function_agree(tool) -> None:
    schema = tool.input_schema
    assert schema["type"] == "object" and schema["additionalProperties"] is False
    assert set(schema["required"]) <= set(schema["properties"])
    assert len(tool.description) >= 60 and tool.description == tool.description.strip()

    parameters = list(inspect.signature(tool.func).parameters.values())
    assert parameters[0].name == "core"
    keyword = {p.name: p for p in parameters[1:]}
    assert all(p.kind is inspect.Parameter.KEYWORD_ONLY for p in keyword.values())
    assert set(keyword) == set(schema["properties"])
    assert {name for name, p in keyword.items() if p.default is inspect.Parameter.empty} == set(schema["required"])
    json.dumps(schema)


def test_unknown_tool() -> None:
    with pytest.raises(LumiError) as refused:
        get_tool("record_delete")
    assert refused.value.code == "unknown_tool" and "record_archive" in refused.value.message


def test_arguments_are_checked_before_anything_is_sent(fake_world: World) -> None:
    with fake_world.core() as core:
        for name, arguments, says in (
            ("record_get", {}, "id is required"),
            ("record_get", {"id": 7}, "id must be a string"),
            ("record_get", {"id": "x", "expand": True}, "expand is not an argument (allowed: id, fields)"),
            ("records_search", {"object": "tasks", "limit": 0}, "limit must be at least 1"),
            ("records_search", {"object": "tasks", "limit": 500}, "limit must be at most 100"),
            ("records_search", {"object": "tasks", "limit": 2.5}, "limit must be an integer"),
            ("records_search", {"object": "tasks", "fields": "name"}, "fields must be an array"),
            ("records_search", {"object": "tasks", "fields": ["name", 3]}, "fields[1] must be a string"),
            ("record_create", {"object": "tasks", "values": ["name"]}, "values must be an object"),
            ("ask_human", {"question": "x" * 501}, "question is longer than 500 characters"),
            ("workspace_info", {"verbose": True}, "verbose is not an argument (allowed: none)"),
        ):
            with pytest.raises(LumiError) as refused:
                call_tool(core, name, arguments)
            assert refused.value.code == "invalid_arguments" and says in refused.value.message, (name, arguments)
        with pytest.raises(LumiError):
            call_tool(core, "record_get", ["id"])  # type: ignore[arg-type]
    assert fake_world.fake.requests == []


def test_a_null_optional_argument_means_left_out(fake_world: World) -> None:
    with fake_world.core() as core:
        found = call_tool(core, "records_search", {"object": "tasks", "text": None, "filters": None, "limit": None})
        assert found == {"object": "tasks", "records": [], "more": False}
        with pytest.raises(LumiError) as refused:
            call_tool(core, "records_search", {"object": None})
        assert "object must be a string" in refused.value.message


def test_invoke_tool_never_raises_for_a_refusal(fake_world: World) -> None:
    with fake_world.core() as core:
        ok, payload = invoke_tool(core, "record_create", {"object": "invoices", "values": {"name": "x"}})
        assert ok is False and set(payload) == {"error"}
        assert payload["error"]["code"] == "unknown_object" and payload["error"]["hint"]
        ok, payload = invoke_tool(core, "no_such_tool")
        assert ok is False and payload["error"]["code"] == "unknown_tool"
        ok, payload = invoke_tool(core, "workspace_info")
        assert ok is True and "error" not in payload


def test_argcheck_nested_paths() -> None:
    schema = {
        "type": "object",
        "properties": {"items": {"type": "array", "minItems": 1, "items": {"type": "object", "required": ["id"], "properties": {"id": {"type": "string"}}}}},
    }
    assert check({"items": [{"id": "a"}]}, schema) == []
    assert check({"items": []}, schema) == ["items needs at least 1 item(s)"]
    assert check({"items": [{"id": 1}, {}]}, schema) == ["items[0].id must be a string", "items[1].id is required"]
    assert check("x", {"type": ["integer", "null"]}) == ["arguments must be an integer or a null"]
    assert check(True, {"type": "integer"}) == ["arguments must be an integer"]


# -- contracts/agent-tools.json -----------------------------------------------------------------


def test_the_contract_file_is_fresh() -> None:
    assert CONTRACT.exists(), "run: uv run python scripts/generate_contract.py"
    assert CONTRACT.read_text(encoding="utf-8") == render_contract(), (
        "contracts/agent-tools.json is stale. Run: uv run python scripts/generate_contract.py"
    )


def test_the_contract_lists_every_tool() -> None:
    contract = build_contract()
    assert contract["contract"] == "lumi-agent-tools" and contract["version"] == 1
    assert [tool["name"] for tool in contract["tools"]] == CARD_TOOLS
    for tool in contract["tools"]:
        assert set(tool) == {"name", "description", "read_only", "input_schema"}
    assert json.loads(render_contract()) == contract and render_contract().endswith("}\n")


def test_the_generator_check_fails_on_a_stale_file(tmp_path: Path) -> None:
    def run(*arguments: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run([sys.executable, str(GENERATOR), *arguments], capture_output=True, text=True)

    assert run("--check").returncode == 0

    copy = tmp_path / "agent-tools.json"
    assert run("--check", "--out", str(copy)).returncode == 1
    assert run("--out", str(copy)).returncode == 0 and copy.read_text() == render_contract()
    assert run("--check", "--out", str(copy)).returncode == 0

    stale = json.loads(copy.read_text())
    stale["tools"][0]["description"] += " (edited by hand)"
    copy.write_text(json.dumps(stale, indent=2) + "\n")
    checked = run("--check", "--out", str(copy))
    assert checked.returncode == 1 and "stale" in checked.stderr
