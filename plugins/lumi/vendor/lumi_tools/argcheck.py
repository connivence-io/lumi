"""Checks tool arguments against the JSON-schema subset the registry uses.

Kept in the library so the in-process tools (Hermes) refuse the same calls the MCP server does,
without a schema dependency. Supported keywords: type, enum, properties, required,
additionalProperties, items, minLength, maxLength, minimum, maximum, minItems, maxItems.
"""

from __future__ import annotations

from typing import Any

_TYPES: dict[str, tuple[type, ...]] = {
    "string": (str,),
    "boolean": (bool,),
    "object": (dict,),
    "array": (list,),
    "null": (type(None),),
}


def _is_type(value: Any, name: str) -> bool:
    if name == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if name == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    return isinstance(value, _TYPES.get(name, ()))


def _article(name: str) -> str:
    return f"an {name}" if name[0] in "aeio" else f"a {name}"


def check(value: Any, schema: dict[str, Any], path: str = "") -> list[str]:
    """Every way `value` breaks `schema`, as sentences. An empty list means it fits."""
    where = path or "arguments"
    expected = schema.get("type")
    if expected is not None:
        names = expected if isinstance(expected, list) else [expected]
        if not any(_is_type(value, name) for name in names):
            return [f"{where} must be {' or '.join(_article(name) for name in names)}"]

    problems: list[str] = []
    if "enum" in schema and value not in schema["enum"]:
        problems.append(f"{where} must be one of: {', '.join(map(str, schema['enum']))}")

    if isinstance(value, str):
        if len(value) < schema.get("minLength", 0):
            problems.append(f"{where} must not be empty" if schema["minLength"] == 1 else f"{where} is too short")
        if "maxLength" in schema and len(value) > schema["maxLength"]:
            problems.append(f"{where} is longer than {schema['maxLength']} characters")

    if _is_type(value, "number"):
        if "minimum" in schema and value < schema["minimum"]:
            problems.append(f"{where} must be at least {schema['minimum']}")
        if "maximum" in schema and value > schema["maximum"]:
            problems.append(f"{where} must be at most {schema['maximum']}")

    if isinstance(value, list):
        if len(value) < schema.get("minItems", 0):
            problems.append(f"{where} needs at least {schema['minItems']} item(s)")
        if "maxItems" in schema and len(value) > schema["maxItems"]:
            problems.append(f"{where} takes at most {schema['maxItems']} items")
        if isinstance(schema.get("items"), dict):
            for index, item in enumerate(value):
                problems += check(item, schema["items"], f"{path}[{index}]" if path else f"[{index}]")

    if isinstance(value, dict):
        properties: dict[str, Any] = schema.get("properties", {})
        for name in schema.get("required", []):
            if name not in value:
                problems.append(f"{f'{path}.{name}' if path else name} is required")
        extra = schema.get("additionalProperties", True)
        for name, item in value.items():
            child = f"{path}.{name}" if path else name
            if name in properties:
                problems += check(item, properties[name], child)
            elif extra is False:
                allowed = ", ".join(properties) or "none"
                problems.append(f"{child} is not an argument (allowed: {allowed})")
            elif isinstance(extra, dict):
                problems += check(item, extra, child)
    return problems
