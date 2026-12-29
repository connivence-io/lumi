"""Step 1: the settings. Where they are read, what is reported, and that no value is.

    <hermes>/.venv/bin/python -m unittest discover -s plugins/lumi/tests -v
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from support import PLACEHOLDER_TOKEN, REPO_ROOT, config_reader, env_reader, library

settings = library("settings")

CORE = "http://127.0.0.1:3002"


def read(env: dict | None = None, config: dict | None = None):
    return settings.read_settings(env_reader(env or {}), config_reader(config))


class TokenFile:
    """A token file in a temp directory, removed with the test."""

    def __init__(self, test: unittest.TestCase, content: str = PLACEHOLDER_TOKEN + "\n"):
        directory = tempfile.TemporaryDirectory(prefix="lumi-settings-")
        test.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "token"
        self.path.write_text(content, encoding="utf-8")

    def __str__(self) -> str:
        return str(self.path)


class Names(unittest.TestCase):
    def test_the_five_names_are_the_ones_lumi_mcp_reads(self):
        source = REPO_ROOT / "packages" / "lumi-mcp" / "src" / "lumi_mcp" / "config.py"
        if not source.exists():
            self.skipTest("needs the repository checkout (packages/lumi-mcp)")
        theirs = set(re.findall(r'^ENV_[A-Z_]+ = "([A-Z_]+)"$', source.read_text(encoding="utf-8"), re.MULTILINE))
        ours = {settings.CORE_URL, settings.WORKSPACE, settings.TOKEN_FILE, settings.TOKEN, settings.AGENT_ID}
        self.assertEqual(ours, theirs)
        self.assertEqual(len(ours), 5)


class WhereSettingsAreRead(unittest.TestCase):
    def test_everything_from_the_environment(self):
        token = TokenFile(self)
        got = read({"LUMI_CORE_URL": CORE + "/", "LUMI_WORKSPACE": "acme", "LUMI_TOKEN_FILE": str(token), "LUMI_AGENT_ID": "acme.ops.scout"})
        self.assertEqual(got.problems, {})
        self.assertTrue(got.configured)
        self.assertEqual((got.core_url, got.workspace, got.agent_id), (CORE, "acme", "acme.ops.scout"))
        self.assertEqual(got.token(), PLACEHOLDER_TOKEN)

    def test_everything_but_the_token_from_config_yaml(self):
        token = TokenFile(self)
        got = read(config={"LUMI_CORE_URL": CORE, "LUMI_WORKSPACE": "acme", "LUMI_TOKEN_FILE": str(token), "LUMI_AGENT_ID": "acme.ops.scout"})
        self.assertEqual(got.problems, {})
        self.assertEqual((got.core_url, got.workspace, got.agent_id), (CORE, "acme", "acme.ops.scout"))
        self.assertEqual(got.token(), PLACEHOLDER_TOKEN)

    def test_the_environment_wins_over_config_yaml(self):
        got = read(
            {"LUMI_WORKSPACE": "from-env", "LUMI_TOKEN": PLACEHOLDER_TOKEN},
            {"LUMI_CORE_URL": CORE, "LUMI_WORKSPACE": "from-config"},
        )
        self.assertEqual(got.problems, {})
        self.assertEqual(got.workspace, "from-env")
        self.assertEqual(got.core_url, CORE)

    def test_a_token_in_config_yaml_is_not_read(self):
        got = read(config={"LUMI_CORE_URL": CORE, "LUMI_WORKSPACE": "acme", "LUMI_TOKEN": PLACEHOLDER_TOKEN})
        self.assertEqual(got.missing, ["LUMI_TOKEN or LUMI_TOKEN_FILE"])
        with self.assertRaises(settings.SettingsError):
            got.token()

    def test_a_workspace_that_yaml_read_as_a_number_is_text(self):
        got = read({"LUMI_TOKEN": PLACEHOLDER_TOKEN}, {"LUMI_CORE_URL": CORE, "LUMI_WORKSPACE": 42})
        self.assertEqual((got.problems, got.workspace), ({}, "42"))

    def test_the_agent_id_is_optional(self):
        got = read({"LUMI_CORE_URL": CORE, "LUMI_WORKSPACE": "acme", "LUMI_TOKEN": PLACEHOLDER_TOKEN})
        self.assertTrue(got.configured)
        self.assertIsNone(got.agent_id)

    def test_outside_hermes_the_process_environment_is_read(self):
        if settings.get_env_value is not None:
            self.skipTest("this is the Python of a Hermes install: Hermes's own readers are used")
        os.environ["LUMI_WORKSPACE"] = "from-process"
        self.addCleanup(os.environ.pop, "LUMI_WORKSPACE", None)
        self.assertEqual(settings.read_settings().workspace, "from-process")


class TokenIsReadAtEachUse(unittest.TestCase):
    def test_a_renewed_token_file_needs_no_restart(self):
        token = TokenFile(self, "first-token-value-000000\n")
        got = read({"LUMI_CORE_URL": CORE, "LUMI_WORKSPACE": "acme", "LUMI_TOKEN_FILE": str(token)})
        self.assertEqual(got.token(), "first-token-value-000000")
        token.path.write_text("second-token-value-111111\n", encoding="utf-8")
        self.assertEqual(got.token(), "second-token-value-111111")

    def test_a_token_file_that_goes_away_is_named(self):
        token = TokenFile(self)
        got = read({"LUMI_CORE_URL": CORE, "LUMI_WORKSPACE": "acme", "LUMI_TOKEN_FILE": str(token)})
        token.path.write_text("", encoding="utf-8")
        with self.assertRaises(settings.SettingsError) as raised:
            got.token()
        self.assertEqual(list(raised.exception.problems), ["LUMI_TOKEN_FILE"])

    def test_a_token_in_the_environment_is_read_at_each_use(self):
        env = {"LUMI_CORE_URL": CORE, "LUMI_WORKSPACE": "acme", "LUMI_TOKEN": "first-token-value-000000"}
        got = settings.read_settings(env.get, config_reader(None))
        env["LUMI_TOKEN"] = "second-token-value-111111"
        self.assertEqual(got.token(), "second-token-value-111111")

    def test_the_settings_object_holds_no_token(self):
        token = TokenFile(self)
        from_file = read({"LUMI_CORE_URL": CORE, "LUMI_WORKSPACE": "acme", "LUMI_TOKEN_FILE": str(token)})
        from_env = read({"LUMI_CORE_URL": CORE, "LUMI_WORKSPACE": "acme", "LUMI_TOKEN": PLACEHOLDER_TOKEN})
        for got in (from_file, from_env):
            self.assertTrue(got.configured)
            self.assertNotIn(PLACEHOLDER_TOKEN, repr(got))
            self.assertNotIn(PLACEHOLDER_TOKEN, repr(vars(got)))
            self.assertNotIn(PLACEHOLDER_TOKEN, repr(got.identity()))


class WhatIsReported(unittest.TestCase):
    def test_nothing_set(self):
        got = read()
        self.assertFalse(got.configured)
        self.assertEqual(got.missing, ["LUMI_CORE_URL", "LUMI_WORKSPACE", "LUMI_TOKEN or LUMI_TOKEN_FILE"])
        self.assertEqual(
            settings.describe(got.problems),
            "Lumi is not configured: LUMI_CORE_URL is not set; LUMI_WORKSPACE is not set; "
            "LUMI_TOKEN or LUMI_TOKEN_FILE is not set.",
        )
        with self.assertRaises(settings.SettingsError):
            got.require()

    def test_an_unreadable_token_file_is_reported_by_its_name(self):
        base = {"LUMI_CORE_URL": CORE, "LUMI_WORKSPACE": "acme"}
        cases = {
            "/nonexistent/lumi/token": "could not be read (FileNotFoundError)",
            str(TokenFile(self, "")): "empty file",
            str(TokenFile(self, "  \n")): "empty file",
            str(TokenFile(self, "two words\n")): "whitespace",
            str(TokenFile(self, "x" * 20000)): "larger than",
            "relative/token": "absolute path",
        }
        for path, reason in cases.items():
            got = read({**base, "LUMI_TOKEN_FILE": path})
            self.assertEqual(got.missing, ["LUMI_TOKEN_FILE"], path)
            self.assertIn(reason, got.problems["LUMI_TOKEN_FILE"], path)
            self.assertNotIn(path, settings.describe(got.problems))

    def test_a_token_file_that_is_a_directory(self):
        directory = tempfile.mkdtemp(prefix="lumi-settings-")
        self.addCleanup(os.rmdir, directory)
        got = read({"LUMI_CORE_URL": CORE, "LUMI_WORKSPACE": "acme", "LUMI_TOKEN_FILE": directory})
        self.assertEqual(got.missing, ["LUMI_TOKEN_FILE"])
        self.assertIn("IsADirectoryError", got.problems["LUMI_TOKEN_FILE"])

    def test_both_token_settings_is_a_refusal_as_in_lumi_mcp(self):
        token = TokenFile(self)
        got = read({"LUMI_CORE_URL": CORE, "LUMI_WORKSPACE": "acme", "LUMI_TOKEN": PLACEHOLDER_TOKEN, "LUMI_TOKEN_FILE": str(token)})
        self.assertEqual(got.missing, ["LUMI_TOKEN or LUMI_TOKEN_FILE"])
        self.assertIn("both set", got.problems["LUMI_TOKEN or LUMI_TOKEN_FILE"])

    def test_a_core_url_that_cannot_be_used(self):
        bad = {
            "127.0.0.1:3002": "http:// or https://",
            "ftp://core.example.test": "http:// or https://",
            "http://": "http:// or https://",
            "https://member:hunter2secret@core.example.test": "user name or a password",
            "https://core.example.test/rest/v1?apikey=hunter2secret": "query or a fragment",
            "http://core.example.test:notaport": "is not a URL",
        }
        for value, reason in bad.items():
            got = read({"LUMI_CORE_URL": value, "LUMI_WORKSPACE": "acme", "LUMI_TOKEN": PLACEHOLDER_TOKEN})
            self.assertEqual(got.missing, ["LUMI_CORE_URL"], value)
            self.assertIn(reason, got.problems["LUMI_CORE_URL"], value)
            self.assertIsNone(got.core_url)
            self.assertNotIn("hunter2secret", settings.describe(got.problems))

    def test_a_core_url_keeps_its_path(self):
        got = read({"LUMI_CORE_URL": "https://core.example.test/rest/v1/", "LUMI_WORKSPACE": "acme", "LUMI_TOKEN": PLACEHOLDER_TOKEN})
        self.assertEqual((got.problems, got.core_url), ({}, "https://core.example.test/rest/v1"))

    def test_an_agent_id_that_cannot_be_used(self):
        for value in ("two words", "x" * 257):
            got = read({"LUMI_CORE_URL": CORE, "LUMI_WORKSPACE": "acme", "LUMI_TOKEN": PLACEHOLDER_TOKEN, "LUMI_AGENT_ID": value})
            self.assertEqual(got.missing, ["LUMI_AGENT_ID"])

    def test_a_setting_that_is_a_list_in_config_yaml(self):
        got = read({"LUMI_TOKEN": PLACEHOLDER_TOKEN}, {"LUMI_CORE_URL": CORE, "LUMI_WORKSPACE": ["a", "b"]})
        self.assertEqual(got.missing, ["LUMI_WORKSPACE"])
        self.assertIn("one value", got.problems["LUMI_WORKSPACE"])

    def test_a_reader_that_raises_is_reported_and_nothing_raises(self):
        def broken_env(name):
            raise PermissionError(f"scope refused {name} = {PLACEHOLDER_TOKEN}")

        def broken_config():
            raise ValueError(f"bad yaml near {PLACEHOLDER_TOKEN}")

        got = settings.read_settings(broken_env, broken_config)
        self.assertFalse(got.configured)
        self.assertIn("PermissionError", got.problems["LUMI_CORE_URL"])
        got = settings.read_settings(env_reader({}), broken_config)
        self.assertIn("config.yaml could not be read: ValueError", got.problems["LUMI_CORE_URL"])
        self.assertNotIn(PLACEHOLDER_TOKEN, settings.describe(got.problems))

    def test_no_message_carries_a_token(self):
        token = TokenFile(self, PLACEHOLDER_TOKEN + " trailing-word\n")
        samples = [
            read({"LUMI_CORE_URL": CORE, "LUMI_WORKSPACE": "acme", "LUMI_TOKEN_FILE": str(token)}),
            read({"LUMI_CORE_URL": CORE, "LUMI_WORKSPACE": "acme", "LUMI_TOKEN": PLACEHOLDER_TOKEN + "\tx"}),
            read({"LUMI_CORE_URL": CORE, "LUMI_WORKSPACE": "acme", "LUMI_TOKEN": PLACEHOLDER_TOKEN, "LUMI_TOKEN_FILE": str(token)}),
        ]
        for got in samples:
            self.assertFalse(got.configured)
            text = settings.describe(got.problems) + repr(got) + str(settings.SettingsError(got.problems))
            self.assertNotIn(PLACEHOLDER_TOKEN, text)


_PRINT_SETTINGS = """
import json, sys
sys.path.insert(0, sys.argv[1])
from support import library
got = library("settings").read_settings()
print(json.dumps({"core_url": got.core_url, "workspace": got.workspace, "agent_id": got.agent_id,
                  "token_file": str(got.token_file) if got.token_file else None, "token_in_env": got.token_in_env,
                  "missing": got.missing, "token_chars": len(got.token()) if got.configured else None}))
"""


class InsideHermes(unittest.TestCase):
    """The two places a Hermes user puts the settings, read by Hermes's own readers in a throwaway home."""

    def setUp(self):
        if settings.get_env_value is None:
            self.skipTest("needs the Python of a Hermes install (hermes_cli.config)")
        home = tempfile.TemporaryDirectory(prefix="lumi-hermes-home-")
        self.addCleanup(home.cleanup)
        self.home = Path(home.name)

    def read_in_hermes(self, extra_env: dict | None = None) -> dict:
        env = {k: v for k, v in os.environ.items() if not k.startswith("LUMI_")}
        env.update({"HERMES_HOME": str(self.home), **(extra_env or {})})
        done = subprocess.run(
            [sys.executable, "-c", _PRINT_SETTINGS, str(Path(__file__).resolve().parent)],
            capture_output=True, text=True, env=env, timeout=120,
        )
        self.assertEqual(done.returncode, 0, done.stderr[-2000:])
        self.assertNotIn(PLACEHOLDER_TOKEN, done.stdout + done.stderr)
        return json.loads(done.stdout.strip().splitlines()[-1])

    def test_config_yaml_and_the_profile_env_file(self):
        token = TokenFile(self)
        (self.home / "config.yaml").write_text(
            "plugins:\n  entries:\n    lumi:\n      settings:\n"
            f"        LUMI_CORE_URL: {CORE}\n        LUMI_WORKSPACE: acme\n        LUMI_TOKEN_FILE: {token}\n",
            encoding="utf-8",
        )
        (self.home / ".env").write_text("LUMI_AGENT_ID=acme.ops.scout\n", encoding="utf-8")
        got = self.read_in_hermes()
        self.assertEqual(got["missing"], [])
        self.assertEqual((got["core_url"], got["workspace"], got["agent_id"]), (CORE, "acme", "acme.ops.scout"))
        self.assertEqual((got["token_file"], got["token_chars"]), (str(token), len(PLACEHOLDER_TOKEN)))

    def test_the_token_in_the_profile_env_file_and_the_process_environment_on_top(self):
        (self.home / "config.yaml").write_text(
            f"plugins:\n  entries:\n    lumi:\n      settings:\n        LUMI_CORE_URL: {CORE}\n        LUMI_WORKSPACE: from-config\n",
            encoding="utf-8",
        )
        (self.home / ".env").write_text(f"LUMI_TOKEN={PLACEHOLDER_TOKEN}\n", encoding="utf-8")
        got = self.read_in_hermes({"LUMI_WORKSPACE": "from-process"})
        self.assertEqual(got["missing"], [])
        self.assertEqual((got["workspace"], got["token_in_env"], got["token_chars"]), ("from-process", True, len(PLACEHOLDER_TOKEN)))

    def test_an_empty_home_is_not_configured(self):
        got = self.read_in_hermes()
        self.assertEqual(got["missing"], ["LUMI_CORE_URL", "LUMI_WORKSPACE", "LUMI_TOKEN or LUMI_TOKEN_FILE"])


if __name__ == "__main__":
    unittest.main()
