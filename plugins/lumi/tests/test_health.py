# Modified for the standalone source preview; see CHANGES.md.
"""Step 2: ``GET /health``, exactly the document of the original interface specification section 11.

    <hermes>/.venv/bin/python -m unittest discover -s plugins/lumi/tests -v
"""

from __future__ import annotations

import json
import re
import tempfile
import unittest
from pathlib import Path

import support
from support import AGENT_ID, OWNER_ID, PLACEHOLDER_TOKEN, PLUGIN_DIR, PREFIX, STRANGER_ID, WORKSPACE_SLUG

HEALTH_KEYS = ["ok", "plugin", "version", "configured", "missing", "workspace", "core"]


class Health(unittest.TestCase):
    def setUp(self):
        if support.TestClient is None:
            self.skipTest("needs the Python of a Hermes install (fastapi)")
        self.api = support.load_backend()
        self.addCleanup(support.unload, support.BACKEND_MODULE)
        self.client = support.mounted(self, self.api)

    def health(self, env: dict, config: dict | None = None) -> dict:
        support.use_settings(self, self.api.settings, env, config)
        response = self.client.get(PREFIX + "/health")
        self.assertEqual(response.status_code, 200, response.text)
        body = response.json()
        self.assertEqual(list(body), HEALTH_KEYS)
        self.assertIs(body["ok"], True)
        self.assertEqual(body["plugin"], "lumi")
        for name, value in env.items():
            if name != "LUMI_WORKSPACE":  # the token, the path of its file, the core URL, the agent id
                self.assertNotIn(value, response.text)
        return body

    def env(self, core_url: str, token: str, **more: str) -> dict:
        return {"LUMI_CORE_URL": core_url, "LUMI_WORKSPACE": WORKSPACE_SLUG, "LUMI_TOKEN": token, **more}

    def test_nothing_set(self):
        body = self.health({})
        self.assertEqual(
            body,
            {
                "ok": True,
                "plugin": "lumi",
                "version": "0.1.0",
                "configured": False,
                "missing": ["LUMI_CORE_URL", "LUMI_WORKSPACE", "LUMI_TOKEN or LUMI_TOKEN_FILE"],
                "workspace": None,
                "core": "not_configured",
            },
        )

    def test_not_configured_sends_nothing_to_the_core(self):
        fake, _testing, _ids = support.fake_core(self)
        body = self.health({"LUMI_CORE_URL": fake.base_url, "LUMI_WORKSPACE": WORKSPACE_SLUG})
        self.assertEqual((body["configured"], body["missing"], body["core"]), (False, ["LUMI_TOKEN or LUMI_TOKEN_FILE"], "not_configured"))
        self.assertEqual(body["workspace"], WORKSPACE_SLUG)
        self.assertEqual(fake.requests, [])

    def test_an_unreadable_token_file_is_named_and_its_path_is_not(self):
        fake, _testing, _ids = support.fake_core(self)
        path = "/nonexistent/lumi/member-token-file"
        body = self.health({"LUMI_CORE_URL": fake.base_url, "LUMI_WORKSPACE": WORKSPACE_SLUG, "LUMI_TOKEN_FILE": path})
        self.assertEqual((body["configured"], body["missing"], body["core"]), (False, ["LUMI_TOKEN_FILE"], "not_configured"))

    def test_ok_by_slug_is_one_read_of_the_workspace_row(self):
        fake, testing, _ids = support.fake_core(self)
        token = testing.mint_token(OWNER_ID)
        body = self.health(self.env(fake.base_url, token, LUMI_AGENT_ID=AGENT_ID))
        self.assertEqual((body["configured"], body["missing"], body["workspace"], body["core"]), (True, [], WORKSPACE_SLUG, "ok"))
        self.assertEqual(len(fake.requests), 1)
        sent = fake.requests[0]
        self.assertEqual((sent.method, sent.table), ("GET", "workspaces"))
        self.assertEqual(sorted(sent.query), [("select", "id"), ("slug", f"eq.{WORKSPACE_SLUG}")])
        self.assertEqual(sent.headers["authorization"], f"Bearer {token}")

    def test_ok_by_id(self):
        fake, testing, ids = support.fake_core(self)
        env = self.env(fake.base_url, testing.mint_token(OWNER_ID))
        env["LUMI_WORKSPACE"] = ids["workspace_id"]
        body = self.health(env)
        self.assertEqual((body["workspace"], body["core"]), (ids["workspace_id"], "ok"))
        self.assertIn(("id", f"eq.{ids['workspace_id']}"), fake.requests[0].query)

    def test_settings_from_config_yaml(self):
        fake, testing, _ids = support.fake_core(self)
        body = self.health(
            {"LUMI_TOKEN": testing.mint_token(OWNER_ID)},
            {"LUMI_CORE_URL": fake.base_url, "LUMI_WORKSPACE": WORKSPACE_SLUG},
        )
        self.assertEqual((body["configured"], body["core"]), (True, "ok"))

    def test_refused_when_the_member_cannot_see_the_workspace(self):
        fake, testing, _ids = support.fake_core(self)
        body = self.health(self.env(fake.base_url, testing.mint_token(STRANGER_ID)))
        self.assertEqual((body["configured"], body["core"]), (True, "refused"))

    def test_refused_when_the_workspace_does_not_exist(self):
        fake, testing, _ids = support.fake_core(self)
        env = self.env(fake.base_url, testing.mint_token(OWNER_ID))
        env["LUMI_WORKSPACE"] = "no-such-workspace"
        self.assertEqual(self.health(env)["core"], "refused")

    def test_refused_when_the_token_is_not_accepted(self):
        fake, testing, _ids = support.fake_core(self)
        self.assertEqual(self.health(self.env(fake.base_url, PLACEHOLDER_TOKEN))["core"], "refused")
        self.assertEqual(self.health(self.env(fake.base_url, testing.mint_token(OWNER_ID, ttl=-60)))["core"], "refused")

    def test_unreachable_when_nothing_listens(self):
        body = self.health(self.env(support.closed_port(), PLACEHOLDER_TOKEN))
        self.assertEqual((body["configured"], body["core"]), (True, "unreachable"))

    def test_unreachable_when_the_answer_is_not_the_cores(self):
        for status, answer in ((404, b'{"message":"not here"}'), (500, b"oops"), (200, b"<html>hello</html>"), (200, b'{"rows":[]}')):
            url, seen = support.canned_server(self, status, answer)
            self.assertEqual(self.health(self.env(url, PLACEHOLDER_TOKEN))["core"], "unreachable", (status, answer))
            self.assertEqual(len(seen), 1)

    def test_a_redirect_is_not_followed(self):
        elsewhere, seen_elsewhere = support.canned_server(self, 200, b'[{"id":"x"}]')
        url, seen = support.canned_server(self, 307, b"", headers={"location": elsewhere + "/workspaces"})
        self.assertEqual(self.health(self.env(url, PLACEHOLDER_TOKEN))["core"], "unreachable")
        self.assertEqual((len(seen), seen_elsewhere), (1, []))

    def test_unreachable_when_the_core_is_too_slow(self):
        url, _seen = support.canned_server(self, 200, b'[{"id":"x"}]', delay=1.0)
        self.api.forward.HEALTH_TIMEOUT_SECONDS = 0.2
        self.assertEqual(self.health(self.env(url, PLACEHOLDER_TOKEN))["core"], "unreachable")

    def test_a_renewed_token_file_is_used_without_a_reload(self):
        fake, testing, _ids = support.fake_core(self)
        directory = tempfile.TemporaryDirectory(prefix="lumi-health-")
        self.addCleanup(directory.cleanup)
        token_file = Path(directory.name) / "token"
        token_file.write_text(testing.mint_token(OWNER_ID, ttl=-60) + "\n", encoding="utf-8")
        env = {"LUMI_CORE_URL": fake.base_url, "LUMI_WORKSPACE": WORKSPACE_SLUG, "LUMI_TOKEN_FILE": str(token_file)}
        self.assertEqual(self.health(env)["core"], "refused")
        fresh = testing.mint_token(OWNER_ID)
        token_file.write_text(fresh + "\n", encoding="utf-8")
        self.assertEqual(self.client.get(PREFIX + "/health").json()["core"], "ok")
        self.assertEqual(fake.requests[-1].headers["authorization"], f"Bearer {fresh}")


class Version(unittest.TestCase):
    def test_one_version_in_the_three_places_that_state_it(self):
        library = support.library("__init__")
        manifest = json.loads((PLUGIN_DIR / "dashboard" / "manifest.json").read_text(encoding="utf-8"))
        declared = re.search(r"^version: (\S+)$", (PLUGIN_DIR / "plugin.yaml").read_text(encoding="utf-8"), re.MULTILINE)
        self.assertEqual({library.PLUGIN_VERSION, manifest["version"], declared.group(1)}, {"0.1.0"})
        self.assertEqual({library.PLUGIN_ID, manifest["name"]}, {"lumi"})


if __name__ == "__main__":
    unittest.main()
