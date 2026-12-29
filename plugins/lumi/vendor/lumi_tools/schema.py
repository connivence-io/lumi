"""The workspace's registry (objects and their typed properties) and the write checks built on it.

A record's fields live in `workspace_records.values` (json), so Postgres does not reject an unknown
key or a mistyped value. The checks here are what stops an agent from inventing a column.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any

from .errors import LumiError

_UUID_RE = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$", re.IGNORECASE)

@dataclass(frozen=True)
class Property:
    id: str
    slug: str
    name: str
    type: str
    options: tuple[str, ...] = ()
    relation_object_id: str | None = None


@dataclass(frozen=True)
class ObjectDef:
    id: str
    slug: str
    name: str
    primary_property: str | None
    proposal_gate: bool = False
    properties: dict[str, Property] = field(default_factory=dict)

    @property
    def title_key(self) -> str | None:
        """The property that holds a record's title: the primary property, else `title`, else `name`."""
        if self.primary_property and self.primary_property in self.properties:
            return self.primary_property
        for candidate in ("title", "name"):
            if candidate in self.properties:
                return candidate
        return None

    def title_of(self, values: dict[str, Any]) -> str | None:
        for key in (self.title_key, "title", "name", "slug"):
            value = values.get(key) if key else None
            if isinstance(value, (str, int, float)) and not isinstance(value, bool) and str(value).strip():
                return str(value).strip()
        return None

    def property(self, slug: str) -> Property:
        found = self.properties.get(slug)
        if found is None:
            raise unknown_property(self, [slug])
        return found


@dataclass(frozen=True)
class Registry:
    objects: dict[str, ObjectDef]

    def by_id(self, object_id: str) -> ObjectDef | None:
        for obj in self.objects.values():
            if obj.id == object_id:
                return obj
        return None


def unknown_object(registry: Registry, slug: str) -> LumiError:
    known = ", ".join(sorted(registry.objects)) or "none"
    return LumiError(
        "unknown_object",
        f"This workspace has no object '{slug}'. Objects: {known}.",
        hint="Use objects_list to see the objects and their properties.",
    )


def unknown_property(obj: ObjectDef, slugs: list[str]) -> LumiError:
    known = ", ".join(obj.properties) or "none"
    named = ", ".join(f"'{slug}'" for slug in slugs)
    noun = "property" if len(slugs) == 1 else "properties"
    return LumiError(
        "unknown_property",
        f"Object '{obj.slug}' has no {noun} {named}. Properties: {known}.",
        hint="Nothing was written. Use only these property names, or ask the human to add the property.",
    )


def parse_options(raw: Any) -> tuple[str, ...]:
    """Option values of a select. Same reading as the admin app (`propertyOptions` in src/lib/eav.ts)."""
    if isinstance(raw, str) and raw.strip():
        try:
            raw = json.loads(raw)
        except ValueError:
            return tuple(line.strip() for line in raw.split("\n") if line.strip())
    if not isinstance(raw, list):
        return ()
    options: list[str] = []
    for item in raw:
        if isinstance(item, dict):
            value = item.get("value", item.get("label"))
            if value is not None:
                options.append(str(value))
        elif item is not None:
            options.append(str(item))
    return tuple(options)


def build_registry(objects: list[dict[str, Any]], properties: list[dict[str, Any]]) -> Registry:
    by_object: dict[str, dict[str, Property]] = {}
    for row in properties:
        prop = Property(
            id=str(row["id"]),
            slug=str(row["slug"]),
            name=str(row.get("name") or row["slug"]),
            type=str(row.get("type") or "text"),
            options=parse_options(row.get("options")),
            relation_object_id=row.get("relation_object_id") or None,
        )
        by_object.setdefault(str(row["object_id"]), {})[prop.slug] = prop
    built: dict[str, ObjectDef] = {}
    for row in objects:
        object_id = str(row["id"])
        built[str(row["slug"])] = ObjectDef(
            id=object_id,
            slug=str(row["slug"]),
            name=str(row.get("name") or row["slug"]),
            primary_property=row.get("primary_property") or None,
            proposal_gate=bool(row.get("proposal_gate")),
            properties=by_object.get(object_id, {}),
        )
    return Registry(objects=built)


def _is_iso_date(value: str) -> bool:
    try:
        date.fromisoformat(value)
        return True
    except ValueError:
        pass
    try:
        datetime.fromisoformat(value.replace("Z", "+00:00"))
        return True
    except ValueError:
        return False


def _type_problem(prop: Property, value: Any) -> str | None:
    """Why `value` does not fit `prop`, or None. `None` clears any property."""
    if value is None:
        return None
    kind = prop.type
    if kind == "lookup":
        return "is a lookup: it is computed from a relation and cannot be written"
    if kind in ("text", "email"):
        return None if isinstance(value, str) else "expects text"
    if kind == "select":
        if not isinstance(value, str):
            return "expects one option as text"
        if prop.options and value not in prop.options:
            return f"must be one of: {', '.join(prop.options)}"
        return None
    if kind == "multi_select":
        if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
            return "expects a list of options"
        if prop.options:
            extra = [item for item in value if item not in prop.options]
            if extra:
                return f"has unknown options {extra}; allowed: {', '.join(prop.options)}"
        return None
    if kind == "number":
        return None if isinstance(value, (int, float)) and not isinstance(value, bool) else "expects a number"
    if kind == "boolean":
        return None if isinstance(value, bool) else "expects true or false"
    if kind == "date":
        return None if isinstance(value, str) and _is_iso_date(value) else "expects an ISO date (YYYY-MM-DD)"
    if kind == "relation":
        ids = value if isinstance(value, list) else [value]
        if ids and all(isinstance(item, str) and _UUID_RE.match(item) for item in ids):
            return None
        return "expects a record id, or a list of record ids"
    # A type newer than this library: accept scalars, refuse structures.
    return None if isinstance(value, (str, int, float, bool)) else "expects a simple value"


def validate_values(obj: ObjectDef, values: dict[str, Any]) -> None:
    """Refuse the whole write when a property name is unknown or a value does not fit its type."""
    unknown = [slug for slug in values if slug not in obj.properties]
    if unknown:
        raise unknown_property(obj, unknown)
    problems = {}
    for slug, value in values.items():
        problem = _type_problem(obj.properties[slug], value)
        if problem:
            problems[slug] = problem
    if problems:
        listed = "; ".join(f"'{slug}' {problem}" for slug, problem in problems.items())
        raise LumiError(
            "invalid_value",
            f"Nothing was written to '{obj.slug}': {listed}.",
            details={"properties": problems},
        )
