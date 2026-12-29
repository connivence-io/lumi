"""Step 5: ``vendor/lumi_tools`` is ``packages/lumi-tools/src/lumi_tools``, copied by the script.

    <hermes>/.venv/bin/python -m unittest discover -s plugins/lumi/tests -v
"""

from __future__ import annotations

import ast
import importlib.util
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

from support import PLUGIN_DIR, library_root, needs_httpx

SCRIPT = PLUGIN_DIR / "scripts" / "vendor_lumi_tools.py"


def load_script():
    spec = importlib.util.spec_from_file_location("vendor_lumi_tools_under_test", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


script = load_script()


class TheCopy(unittest.TestCase):
    def test_the_copy_is_its_source(self):
        """Fails when someone edits ``packages/lumi-tools`` and does not run the script, or edits the copy."""
        if not script.SOURCE.is_dir():
            self.skipTest("needs the repository checkout (packages/lumi-tools)")
        self.assertEqual(script.differences(), [], "run: python3 plugins/lumi/scripts/vendor_lumi_tools.py")
        self.assertEqual(script.main(["--check"]), 0)

    def test_the_check_names_each_kind_of_difference(self):
        if not script.SOURCE.is_dir():
            self.skipTest("needs the repository checkout (packages/lumi-tools)")
        scratch = tempfile.TemporaryDirectory(prefix="lumi-vendor-")
        self.addCleanup(scratch.cleanup)
        copy = Path(scratch.name) / "lumi_tools"
        self.assertEqual(sorted(script.write_copy(script.SOURCE, copy)), sorted(script.files_under(script.SOURCE)))
        self.assertEqual(script.differences(script.SOURCE, copy), [])
        (copy / "core.py").write_text((copy / "core.py").read_text(encoding="utf-8") + "\n# edited\n", encoding="utf-8")
        (copy / "errors.py").unlink()
        (copy / "extra.py").write_text("", encoding="utf-8")
        self.assertEqual(
            script.differences(script.SOURCE, copy),
            ["missing from the copy: errors.py", "only in the copy: extra.py", "differs: core.py"],
        )
        script.write_copy(script.SOURCE, copy)
        self.assertEqual(script.differences(script.SOURCE, copy), [])

    def test_what_is_left_out(self):
        names = set(script.files_under(script.TARGET))
        self.assertIn("__init__.py", names)
        self.assertIn("registry.py", names)
        self.assertEqual([name for name in names if name.startswith("testing/") or "__pycache__" in name], [])
        self.assertFalse((script.TARGET / "testing").exists(), "the fake core and the stack runner are not shipped")

    def test_the_copy_imports_from_inside_the_plugin_only(self):
        """The installer copies ``plugins/lumi`` and nothing beside it: the copy may import the
        standard library, ``httpx`` (a direct pin of Hermes) and itself."""
        outside = set()
        for name, content in script.files_under(script.TARGET).items():
            if not name.endswith(".py"):
                continue
            for node in ast.walk(ast.parse(content)):
                if isinstance(node, ast.Import):
                    outside.update(alias.name.split(".")[0] for alias in node.names)
                elif isinstance(node, ast.ImportFrom) and node.level == 0:
                    outside.add((node.module or "").split(".")[0])
        self.assertEqual(sorted(outside - set(sys.stdlib_module_names)), ["httpx"])

    def test_an_installed_copy_of_the_plugin_loads_its_tools_without_the_repository(self):
        """What the installer leaves on disk: the plugin directory alone, somewhere else."""
        needs_httpx(self)
        scratch = tempfile.TemporaryDirectory(prefix="lumi-installed-")
        self.addCleanup(scratch.cleanup)
        installed = Path(scratch.name) / "lumi"
        shutil.copytree(PLUGIN_DIR, installed, ignore=shutil.ignore_patterns("node_modules", "__pycache__", "desktop-src", "tests"))
        with library_root(installed, "lumi_installed_copy_under_test") as root:
            tools = importlib.import_module(f"{root}.vendor.lumi_tools")
            agent = importlib.import_module(f"{root}.dashboard.lumi_plugin.agent")
            self.assertTrue(Path(tools.__file__).is_relative_to(installed))
            self.assertEqual(len(tools.TOOLS), 14)
            self.assertEqual([spec["name"] for spec in agent.tool_specs()], [tool.name for tool in tools.TOOLS])


if __name__ == "__main__":
    unittest.main()
