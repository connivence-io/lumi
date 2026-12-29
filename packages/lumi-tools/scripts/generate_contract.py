#!/usr/bin/env python3
"""Write contracts/agent-tools.json from the tool registry.

    uv run python scripts/generate_contract.py          # rewrite the file
    uv run python scripts/generate_contract.py --check  # exit 1 when the file is stale
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from lumi_tools.contract import render_contract

CONTRACT_PATH = Path(__file__).resolve().parents[3] / "contracts" / "agent-tools.json"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="compare only; exit 1 when stale")
    parser.add_argument("--out", type=Path, default=CONTRACT_PATH)
    args = parser.parse_args()

    rendered = render_contract()
    current = args.out.read_text(encoding="utf-8") if args.out.exists() else None
    if args.check:
        if current == rendered:
            print(f"{args.out}: fresh")
            return 0
        print(f"{args.out}: stale, run scripts/generate_contract.py", file=sys.stderr)
        return 1
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(rendered, encoding="utf-8")
    print(f"{args.out}: {'unchanged' if current == rendered else 'written'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
