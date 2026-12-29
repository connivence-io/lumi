"""The skills the plugin ships: ``skills/<name>/SKILL.md`` in the plugin directory.

Hermes lets a plugin ship a skill (``ctx.register_skill``, ``hermes_cli/plugins_content.py``;
"Bundle skills" in ``website/docs/developer-guide/plugins/index.md``). The description shown in
the agent's skill index is the one given at registration, so it is read here from the file's own
front matter: the file stays the single place where it is written.
"""

from __future__ import annotations

from pathlib import Path
from typing import NamedTuple

SKILL_FILE = "SKILL.md"
FENCE = "---"


class BundledSkill(NamedTuple):
    name: str
    path: Path
    description: str


def front_matter(text: str) -> dict[str, str]:
    """The top-level ``key: value`` lines of a skill's front matter, quotes taken off.

    Nested blocks are skipped: only ``name`` and ``description`` are read from the result.
    """
    lines = text.splitlines()
    if not lines or lines[0].strip() != FENCE:
        return {}
    fields: dict[str, str] = {}
    for line in lines[1:]:
        if line.strip() == FENCE:
            return fields
        if line[:1] in (" ", "\t", "#", "") or ":" not in line:
            continue
        key, _, value = line.partition(":")
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        fields[key.strip()] = value
    return {}


def bundled_skills(plugin_dir: Path) -> list[BundledSkill]:
    """Every ``skills/<name>/SKILL.md`` of the plugin, by name. A missing directory is no skill."""
    root = plugin_dir / "skills"
    if not root.is_dir():
        return []
    found: list[BundledSkill] = []
    for child in sorted(root.iterdir()):
        path = child / SKILL_FILE
        if child.is_dir() and path.is_file():
            fields = front_matter(path.read_text(encoding="utf-8"))
            found.append(BundledSkill(child.name, path, fields.get("description", "")))
    return found
