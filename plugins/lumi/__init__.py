"""Lumi, agent half: the tools of ``contracts/agent-tools.json`` in the toolset ``lumi``, and the
skill ``lumi:lumi-workspace`` that teaches an agent when to use them.

Hermes imports this package and calls ``register(ctx)`` when ``lumi`` is in
``plugins.enabled``. ``plugin.yaml`` only declares; this file registers. The tools themselves
are ``dashboard/lumi_plugin/agent.py`` over the copy of ``lumi_tools`` in ``vendor/``.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .dashboard.lumi_plugin import agent, skill

PLUGIN_DIR = Path(__file__).resolve().parent


def register(ctx: Any) -> None:
    """Register every contract tool and the bundled skill. It loads without settings: each tool
    then says what is missing."""
    for spec in agent.tool_specs():
        ctx.register_tool(
            name=spec["name"],
            toolset=agent.TOOLSET,
            schema=spec,
            handler=agent.handler_for(spec["name"]),
            description=spec["description"],
        )
    for bundled in skill.bundled_skills(PLUGIN_DIR):
        ctx.register_skill(bundled.name, bundled.path, description=bundled.description)
