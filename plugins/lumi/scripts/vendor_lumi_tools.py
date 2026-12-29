#!/usr/bin/env python3
"""Copy ``packages/lumi-tools/src/lumi_tools`` into ``plugins/lumi/vendor/lumi_tools``.

The Hermes installer copies the directory ``plugins/lumi`` and nothing beside it, so the package
the agent half imports has to be inside it. The copy is byte for byte; nobody edits it. Change
``packages/lumi-tools``, then run this script again.

    python3 plugins/lumi/scripts/vendor_lumi_tools.py           write the copy
    python3 plugins/lumi/scripts/vendor_lumi_tools.py --check   exit 1 and say what differs

What is left out: ``testing/`` (the fake PostgREST and the self-host stack runner, which start
servers and processes and are only for tests) and Python's caches. Standard library only.
"""

from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

PLUGIN_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = PLUGIN_DIR.parents[1]
SOURCE = REPO_ROOT / "packages" / "lumi-tools" / "src" / "lumi_tools"
TARGET = PLUGIN_DIR / "vendor" / "lumi_tools"

#: Directory names that are not copied, at any depth.
LEFT_OUT_DIRECTORIES = ("testing", "__pycache__")
LEFT_OUT_SUFFIXES = (".pyc", ".pyo")


def files_under(root: Path) -> dict[str, bytes]:
    """Every copied file under ``root``: its path relative to ``root`` (with ``/``) and its bytes."""
    found: dict[str, bytes] = {}
    if not root.is_dir():
        return found
    for path in sorted(root.rglob("*")):
        relative = path.relative_to(root)
        if any(part in LEFT_OUT_DIRECTORIES for part in relative.parts) or path.suffix in LEFT_OUT_SUFFIXES:
            continue
        if path.is_file():
            found[relative.as_posix()] = path.read_bytes()
    return found


def differences(source: Path = SOURCE, target: Path = TARGET) -> list[str]:
    """What separates the copy from its source, one line per file. Empty when they are the same."""
    ours, theirs = files_under(target), files_under(source)
    lines = [f"missing from the copy: {name}" for name in theirs if name not in ours]
    lines += [f"only in the copy: {name}" for name in ours if name not in theirs]
    lines += [f"differs: {name}" for name in theirs if name in ours and ours[name] != theirs[name]]
    return lines


def write_copy(source: Path = SOURCE, target: Path = TARGET) -> list[str]:
    """Replace the copy with the source. Returns the names written."""
    files = files_under(source)
    if not files:
        raise FileNotFoundError(f"nothing to copy: {source} has no files")
    if target.exists():
        shutil.rmtree(target)
    for name, content in files.items():
        destination = target / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(content)
    return list(files)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="write nothing; exit 1 when the copy differs")
    options = parser.parse_args(argv)
    if not SOURCE.is_dir():
        print(f"vendor_lumi_tools: {SOURCE.relative_to(REPO_ROOT)} is not here; run from a repository checkout", file=sys.stderr)
        return 2
    if options.check:
        found = differences()
        for line in found:
            print(line)
        print(f"vendor_lumi_tools: {'the copy differs from its source' if found else 'the copy matches its source'} ({len(files_under(SOURCE))} files)")
        return 1 if found else 0
    written = write_copy()
    print(f"vendor_lumi_tools: wrote {len(written)} files to {TARGET.relative_to(REPO_ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
