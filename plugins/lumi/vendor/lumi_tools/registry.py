"""The one registry of agent-facing tools: name, description, argument schema, function.

`contracts/agent-tools.json` is generated from `TOOLS`; the MCP server and the Hermes plugin serve
it as is. Changing a name, a description or a schema here is a contract change.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from . import tools
from .argcheck import check
from .core import LumiCore
from .errors import LumiError


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    input_schema: dict[str, Any]
    func: Callable[..., dict[str, Any]]
    read_only: bool

    def spec(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "description": self.description,
            "read_only": self.read_only,
            "input_schema": self.input_schema,
        }


def _schema(properties: dict[str, Any] | None = None, required: list[str] | None = None) -> dict[str, Any]:
    return {
        "type": "object",
        "properties": properties or {},
        "required": required or [],
        "additionalProperties": False,
    }


_RECORD_ID = {"type": "string", "minLength": 1, "description": "Record id (UUID)."}
_OBJECT = {"type": "string", "minLength": 1, "description": "Object slug, for example 'tasks'. See objects_list."}
_FIELDS = {
    "type": "array",
    "items": {"type": "string", "minLength": 1},
    "maxItems": 30,
    "description": "Property names to return.",
}
_LIMIT = {"type": "integer", "minimum": 1, "maximum": 100, "description": "How many to return. Default 20."}
_MARKDOWN = {"type": "string", "maxLength": 200_000}

TOOLS: tuple[Tool, ...] = (
    Tool(
        name="workspace_info",
        description=(
            "Start here. Returns the workspace (id, slug, name), the slugs of its objects, whether it has a "
            "'Needs you' list for ask_human, whether it has a 'decisions' object for ask_decision, and the "
            "identity that writes made with these tools are recorded under."
        ),
        input_schema=_schema(),
        func=tools.workspace_info,
        read_only=True,
    ),
    Tool(
        name="objects_list",
        description=(
            "Lists the workspace's objects (typed tables of records) with their record counts and each object's "
            "property names and types. Pass `object` to get one object in detail: property labels, the options of "
            "a select and the target of a relation. Property names are the only keys the write tools accept."
        ),
        input_schema=_schema({"object": _OBJECT}),
        func=tools.objects_list,
        read_only=True,
    ),
    Tool(
        name="records_search",
        description=(
            "Finds records of one object, most recently updated first. `text` matches the title and the other "
            "text properties, ignoring case. `filters` maps a property name to the value it must have: a list "
            "matches any of its values, null matches an empty property. Each result is the record id and title, "
            "plus the properties named in `fields`. Long text is cut at 200 characters: use record_get for the "
            "full value. Archived records are left out unless `include_archived` is true."
        ),
        input_schema=_schema(
            {
                "object": _OBJECT,
                "text": {"type": "string", "maxLength": 200, "description": "Words to look for."},
                "filters": {
                    "type": "object",
                    "description": "Property name to required value, for example {\"status\": \"todo\"}.",
                },
                "fields": _FIELDS,
                "limit": _LIMIT,
                "include_archived": {"type": "boolean", "description": "Also return archived records."},
            },
            ["object"],
        ),
        func=tools.records_search,
        read_only=True,
    ),
    Tool(
        name="record_get",
        description=(
            "Reads one record by id: its object, title, values and timestamps. Pass `fields` to get only some "
            "properties."
        ),
        input_schema=_schema({"id": _RECORD_ID, "fields": _FIELDS}, ["id"]),
        func=tools.record_get,
        read_only=True,
    ),
    Tool(
        name="record_create",
        description=(
            "Creates a record in an object. `values` maps property names to values, and must include the "
            "object's title property. An unknown property name or a value of the wrong type is refused and "
            "nothing is written. Returns the new record's id."
        ),
        input_schema=_schema(
            {
                "object": _OBJECT,
                "values": {"type": "object", "description": "Property name to value."},
            },
            ["object", "values"],
        ),
        func=tools.record_create,
        read_only=False,
    ),
    Tool(
        name="record_update",
        description=(
            "Changes some properties of a record. `values` is a patch: only the properties it names change, and "
            "every other stored value is kept. Set a property to null to clear it. If someone else saved the "
            "record in the meantime, the patch is applied on top of their version; pass `expected_updated_at` "
            "(from record_get) to be refused instead. Archived records are not edited."
        ),
        input_schema=_schema(
            {
                "id": _RECORD_ID,
                "values": {"type": "object", "description": "Property name to new value. Unnamed properties stay."},
                "expected_updated_at": {
                    "type": "string",
                    "minLength": 1,
                    "description": "The updated_at you read. The write is refused if the record moved on.",
                },
            },
            ["id", "values"],
        ),
        func=tools.record_update,
        read_only=False,
    ),
    Tool(
        name="record_archive",
        description=(
            "Archives a record: it leaves lists and search, is kept, and a human can restore it. There is no "
            "delete."
        ),
        input_schema=_schema({"id": _RECORD_ID}, ["id"]),
        func=tools.record_archive,
        read_only=False,
    ),
    Tool(
        name="doc_get",
        description="Reads a doc by its slug or id: title, status and the markdown body.",
        input_schema=_schema(
            {"doc": {"type": "string", "minLength": 1, "description": "Doc slug or record id."}},
            ["doc"],
        ),
        func=tools.doc_get,
        read_only=True,
    ),
    Tool(
        name="doc_put",
        description=(
            "Writes the markdown body of a doc. When `doc` names an existing doc (slug or id), its body is "
            "replaced, and its title or status when given. Otherwise a doc is created: `title` is required, and "
            "`doc`, if given, becomes its slug. The body is replaced whole, so read it with doc_get before "
            "editing part of it."
        ),
        input_schema=_schema(
            {
                "doc": {"type": "string", "minLength": 1, "description": "Slug or id of the doc to write."},
                "title": {"type": "string", "minLength": 1, "maxLength": 500},
                "body": {**_MARKDOWN, "description": "The whole body, in markdown."},
                "status": {"type": "string", "minLength": 1},
            },
            ["body"],
        ),
        func=tools.doc_put,
        read_only=False,
    ),
    Tool(
        name="task_create",
        description=(
            "Creates a task. `title` is required. `status` and `body` (markdown) are optional. `values` sets any "
            "other task property by name."
        ),
        input_schema=_schema(
            {
                "title": {"type": "string", "minLength": 1, "maxLength": 500},
                "status": {"type": "string", "minLength": 1},
                "body": _MARKDOWN,
                "values": {"type": "object", "description": "Other task properties, name to value."},
            },
            ["title"],
        ),
        func=tools.task_create,
        read_only=False,
    ),
    Tool(
        name="task_update",
        description=(
            "Changes a task: any of `title`, `status`, `body`, or other properties in `values`. Only what is "
            "given changes."
        ),
        input_schema=_schema(
            {
                "id": _RECORD_ID,
                "title": {"type": "string", "minLength": 1, "maxLength": 500},
                "status": {"type": "string", "minLength": 1},
                "body": _MARKDOWN,
                "values": {"type": "object", "description": "Other task properties, name to new value."},
            },
            ["id"],
        ),
        func=tools.task_update,
        read_only=False,
    ),
    Tool(
        name="ask_human",
        description=(
            "Asks the human a question and leaves it in their 'Needs you' list. Use it when you are blocked on "
            "a decision or need an approval, instead of guessing. `question` is one line. `choices` lists the "
            "allowed answers; leave it out for a free answer. `detail` is context, in markdown. `about` is the "
            "id of the record the question concerns. Returns the item's id: read it later with record_get to "
            "see the answer."
        ),
        input_schema=_schema(
            {
                "question": {"type": "string", "minLength": 1, "maxLength": 500},
                "kind": {
                    "type": "string",
                    "enum": list(tools.REQUEST_KINDS),
                    "description": "'question' (default) or 'approval'.",
                },
                "choices": {
                    "type": "array",
                    "items": {"type": "string", "minLength": 1, "maxLength": 200},
                    "maxItems": 12,
                },
                "detail": _MARKDOWN,
                "about": _RECORD_ID,
            },
            ["question"],
        ),
        func=tools.ask_human,
        read_only=False,
    ),
    Tool(
        name="ask_decision",
        description=(
            "Asks the human to decide and leaves a first-class decision in their 'Needs you' list: the "
            "question, your recommendation, the allowed choices, an owner and an optional deadline. Use it "
            "instead of ask_human whenever you have a recommendation. `question` and `recommendation` are one "
            "line each; `choices` lists the allowed answers with the recommended one first. The human answers "
            "in the app; read the record later with record_get, where `answer` and `reason` carry the reply."
        ),
        input_schema=_schema(
            {
                "question": {"type": "string", "minLength": 1, "maxLength": 500},
                "recommendation": {"type": "string", "minLength": 1, "maxLength": 2000},
                "choices": {
                    "type": "array",
                    "items": {"type": "string", "minLength": 1, "maxLength": 200},
                    "maxItems": 12,
                },
                "owner": {
                    "type": "string",
                    "minLength": 1,
                    "maxLength": 200,
                    "description": "Who must answer; defaults to the workspace owner.",
                },
                "deadline": {
                    "type": "string",
                    "minLength": 1,
                    "description": "ISO date, YYYY-MM-DD.",
                },
                "detail": _MARKDOWN,
                "about": _RECORD_ID,
            },
            ["question", "recommendation"],
        ),
        func=tools.ask_decision,
        read_only=False,
    ),
    Tool(
        name="activity_recent",
        description=(
            "Lists the latest changes in the workspace, newest first: when, who (actor kind and id), the action, "
            "the object and the record. Narrow it with `record_id` or `object`."
        ),
        input_schema=_schema({"limit": _LIMIT, "record_id": _RECORD_ID, "object": _OBJECT}),
        func=tools.activity_recent,
        read_only=True,
    ),
)

_BY_NAME = {tool.name: tool for tool in TOOLS}


def get_tool(name: str) -> Tool:
    tool = _BY_NAME.get(name)
    if tool is None:
        raise LumiError("unknown_tool", f"There is no tool '{name}'. Tools: {', '.join(_BY_NAME)}.")
    return tool


def call_tool(core: LumiCore, name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Run one tool. Raises `LumiError` when the arguments or the workspace refuse the call."""
    tool = get_tool(name)
    args = arguments or {}
    if not isinstance(args, dict):
        raise LumiError("invalid_arguments", "Arguments must be an object.")
    # Models often send null for an argument they mean to leave out.
    required = tool.input_schema.get("required", [])
    args = {key: value for key, value in args.items() if value is not None or key in required}
    problems = check(args, tool.input_schema)
    if problems:
        raise LumiError("invalid_arguments", f"{name}: {'; '.join(problems)}.")
    return tool.func(core, **args)


def invoke_tool(core: LumiCore, name: str, arguments: dict[str, Any] | None = None) -> tuple[bool, dict[str, Any]]:
    """Run one tool and never raise for an expected failure: `(ok, result or {"error": ...})`."""
    try:
        return True, call_tool(core, name, arguments)
    except LumiError as error:
        return False, error.to_payload()
