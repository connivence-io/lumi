"""`contracts/agent-tools.json`: the registry written down for readers that are not Python."""

from __future__ import annotations

import json
from typing import Any

from .registry import TOOLS

CONTRACT_NAME = "lumi-agent-tools"
CONTRACT_VERSION = 1
GENERATOR = "packages/lumi-tools/scripts/generate_contract.py"


def build_contract() -> dict[str, Any]:
    return {
        "contract": CONTRACT_NAME,
        "version": CONTRACT_VERSION,
        "generated_by": GENERATOR,
        "tools": [tool.spec() for tool in TOOLS],
    }


def render_contract() -> str:
    return json.dumps(build_contract(), indent=2, ensure_ascii=False) + "\n"
