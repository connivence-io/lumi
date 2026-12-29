# Modified for the standalone source preview; see CHANGES.md.
"""Step 3: ``POST /core``, the envelope of the original interface specification section 11, against the fake PostgREST.

    <hermes>/.venv/bin/python -m unittest discover -s plugins/lumi/tests -v

``DocumentedCalls`` walks the per-method request table of ``contracts/core-api.md`` row by row and
shows each request allowed and delivered unchanged. ``Refusals`` shows what never leaves the machine.
"""

from __future__ import annotations

import json
import re
import unittest

import support
from support import OWNER_ID, PLACEHOLDER_TOKEN, PREFIX, REPO_ROOT, STRANGER_ID, WORKSPACE_SLUG

WORKSPACE_COLUMNS = "id,owner_id,name,slug,created_at"
OBJECT_COLUMNS = "id,workspace_id,slug,name,primary_property,created_at,proposal_gate,archived_at"
PROPERTY_COLUMNS = "id,object_id,slug,name,type,options,relation_object_id,position,archived_at"
RECORD_COLUMNS = "id,object_id,values,created_at,updated_at,archived_at"
ACTIVITY_COLUMNS = (
    "id,user_id,workspace_id,actor_kind,actor_id,action,entity_type,entity_slug,payload,created_at,"
    "record_id,source,origin,session_kind"
)
WRITE_HEADERS = {"prefer": "return=representation", "x-lumi-source": "ui"}
PAGE_HEADERS = {"range": "0-24", "prefer": "count=exact"}
NOW = "2026-11-20T10:00:00.000Z"
SOME_ID = "33333333-3333-4333-8333-333333333333"


class CoreRouteCase(unittest.TestCase):
    def setUp(self):
        if support.TestClient is None:
            self.skipTest("needs the Python of a Hermes install (fastapi)")
        self.api = support.load_backend()
        self.addCleanup(support.unload, support.BACKEND_MODULE)
        self.client = support.mounted(self, self.api)
        self.fake, self.testing, self.ids = support.fake_core(self)
        self.token = self.testing.mint_token(OWNER_ID)
        self.configure(self.token)

    def configure(self, token: str, core_url: str | None = None) -> None:
        env = {"LUMI_CORE_URL": core_url or self.fake.base_url, "LUMI_WORKSPACE": WORKSPACE_SLUG, "LUMI_TOKEN": token}
        support.use_settings(self, self.api.settings, env)

    def post(self, envelope, *, raw: bytes | None = None):
        if raw is not None:
            response = self.client.post(PREFIX + "/core", content=raw, headers={"content-type": "application/json"})
        else:
            response = self.client.post(PREFIX + "/core", json=envelope)
        self.assertNotIn(self.token, response.text)
        self.assertNotIn(PLACEHOLDER_TOKEN, response.text)
        return response

    def forwarded(self, envelope: dict, status: int) -> dict:
        """Post an envelope that must be allowed: HTTP 200, and the core received exactly it."""
        before = len(self.fake.requests)
        response = self.post(envelope)
        self.assertEqual(response.status_code, 200, response.text)
        answer = response.json()
        self.assertEqual(list(answer), ["status", "data", "headers"])
        self.assertEqual(answer["status"], status, answer)
        self.assertEqual(len(self.fake.requests), before + 1)
        sent = self.fake.requests[-1]
        self.assertEqual((sent.method, sent.table), (envelope["method"], envelope["path"]))
        self.assertEqual(sent.query, [tuple(pair) for pair in envelope.get("query", [])])
        self.assertEqual(sent.body, envelope.get("body"))
        self.assertEqual(sent.headers["authorization"], f"Bearer {self.token}")
        self.assertEqual(sent.headers["accept"], "application/json")
        for name, value in envelope.get("headers", {}).items():
            if name.lower() != "authorization":
                self.assertEqual(sent.headers[name.lower()], value)
        return answer

    def refused(self, envelope, status: int = 403, *, raw: bytes | None = None) -> str:
        """Post something the route must refuse: not 2xx, a detail in words, nothing sent to the core."""
        before = len(self.fake.requests)
        response = self.post(envelope, raw=raw)
        self.assertEqual(response.status_code, status, response.text)
        detail = response.json()["detail"]
        self.assertIsInstance(detail, str)
        self.assertTrue(detail.startswith("Refused: "), detail)
        self.assertEqual(len(self.fake.requests), before, "a refused request reached the core")
        return detail


def contract_calls() -> list[str]:
    """The first column of the "Per-method request table" of the contract."""
    text = (REPO_ROOT / "contracts" / "core-api.md").read_text(encoding="utf-8")
    section = text.split("## Per-method request table", 1)[1].split("\n## ", 1)[0]
    rows = [line.split("|")[1].strip() for line in section.splitlines() if line.startswith("| `")]
    return [re.sub(r" \(.*\)$", "", row) for row in rows]


class DocumentedCalls(CoreRouteCase):
    def test_every_documented_call_is_allowed_and_arrives_unchanged(self):
        workspace_id = self.ids["workspace_id"]
        docs_id = self.ids["objects"]["docs"]
        requests_id = self.ids["objects"]["requests"]
        walked: list[str] = []

        def call(label: str, envelope: dict, status: int = 200) -> dict:
            if label not in walked:
                walked.append(label)
            with self.subTest(call=label, request=f"{envelope['method']} {envelope['path']}"):
                return self.forwarded(envelope, status)
            return {"data": None}

        label = "`workspace()` / `workspaceId()`"
        by_slug = call(label, {"method": "GET", "path": "workspaces", "query": [["select", WORKSPACE_COLUMNS], ["slug", f"eq.{WORKSPACE_SLUG}"]]})
        self.assertEqual(by_slug["data"][0]["id"], workspace_id)
        call(label, {"method": "GET", "path": "workspaces", "query": [["select", WORKSPACE_COLUMNS], ["id", f"eq.{workspace_id}"]]})

        label = "`objects.list({includeArchived})`"
        listed = call(label, {"method": "GET", "path": "workspace_objects", "query": [["select", OBJECT_COLUMNS], ["workspace_id", f"eq.{workspace_id}"], ["order", "slug.asc"], ["archived_at", "is.null"]]})
        self.assertEqual([row["slug"] for row in listed["data"]], ["agents", "decisions", "docs", "journal", "projects", "requests", "tasks"])
        call(label, {"method": "GET", "path": "workspace_objects", "query": [["select", OBJECT_COLUMNS], ["workspace_id", f"eq.{workspace_id}"], ["order", "slug.asc"]]})

        label = "`objects.get(slugOrId)`"
        call(label, {"method": "GET", "path": "workspace_objects", "query": [["select", OBJECT_COLUMNS], ["workspace_id", f"eq.{workspace_id}"], ["slug", "eq.docs"]]})
        call(label, {"method": "GET", "path": "workspace_objects", "query": [["select", OBJECT_COLUMNS], ["workspace_id", f"eq.{workspace_id}"], ["id", f"eq.{docs_id}"]]})
        properties = call(label, {"method": "GET", "path": "workspace_properties", "query": [["select", PROPERTY_COLUMNS], ["object_id", f"eq.{docs_id}"], ["order", "position.asc,id.asc"], ["archived_at", "is.null"]]})
        self.assertEqual([row["slug"] for row in properties["data"]], ["title", "slug", "status", "body"])

        label = "`records.create(object, values)`"
        created = call(label, {"method": "POST", "path": "workspace_records", "body": {"object_id": docs_id, "values": {"title": "Quinn, Alex", "slug": "first", "status": "in progress"}}, "headers": WRITE_HEADERS}, 201)
        record = created["data"][0]
        self.assertEqual(self.fake.activity(record["id"])[0]["source"], "ui")

        label = "`records.query(object, q)`"
        page = call(label, {"method": "GET", "path": "workspace_records", "query": [["select", RECORD_COLUMNS], ["object_id", f"eq.{docs_id}"], ["archived_at", "is.null"], ["order", "updated_at.desc,id.asc"]], "headers": PAGE_HEADERS})
        self.assertEqual((len(page["data"]), page["headers"]), (1, {"content-range": "0-0/1"}))
        filtered = call(label, {"method": "GET", "path": "workspace_records", "query": [
            ["select", RECORD_COLUMNS], ["object_id", f"eq.{docs_id}"], ["archived_at", "is.null"],
            ["values->>status", "eq.in progress"], ["values->>title", "eq.Quinn, Alex"], ["values->>title", "ilike.*n, ale*"],
            ["values->>status", 'in.(open,"in progress","a,b")'], ["order", "values->>title.asc,id.asc"],
        ], "headers": PAGE_HEADERS})
        self.assertEqual([row["id"] for row in filtered["data"]], [record["id"]])
        # Two bounds on one column are two entries with the same name. The fake does not implement
        # gte and lt and says so with a 400: the request arrived as written, which is what is shown.
        bounded = call(label, {"method": "GET", "path": "workspace_records", "query": [
            ["select", RECORD_COLUMNS], ["object_id", f"eq.{docs_id}"], ["archived_at", "is.null"],
            ["values->>due_at", "gte.2026-11-01"], ["values->>due_at", "lt.2026-12-01"], ["order", "updated_at.desc,id.asc"],
        ], "headers": PAGE_HEADERS}, 400)
        self.assertIn("does not implement operator 'gte'", bounded["data"]["message"])
        searched = call(label, {"method": "GET", "path": "workspace_records", "query": [
            ["select", RECORD_COLUMNS], ["object_id", f"eq.{docs_id}"], ["archived_at", "is.null"],
            ["or", '(values->>title.ilike."*quinn, a*",values->>name.ilike."*quinn, a*",values->>slug.ilike."*quinn, a*",values->>body.ilike."*quinn, a*")'],
            ["order", "updated_at.desc,id.asc"],
        ], "headers": PAGE_HEADERS})
        self.assertEqual([row["id"] for row in searched["data"]], [record["id"]])

        label = "`records.get(id)`"
        got = call(label, {"method": "GET", "path": "workspace_records", "query": [["select", RECORD_COLUMNS], ["id", f"eq.{record['id']}"]]})
        self.assertEqual(got["data"][0]["values"]["title"], "Quinn, Alex")

        label = "`records.update(id, {values}, {expectedUpdatedAt})`"
        updated = call(label, {"method": "PATCH", "path": "workspace_records", "query": [["id", f"eq.{record['id']}"], ["updated_at", f"eq.{record['updated_at']}"], ["select", RECORD_COLUMNS]], "body": {"values": {**record["values"], "status": "done"}, "updated_at": NOW}, "headers": WRITE_HEADERS})
        self.assertEqual(updated["data"][0]["values"]["status"], "done")
        stale = call(label, {"method": "PATCH", "path": "workspace_records", "query": [["id", f"eq.{record['id']}"], ["updated_at", f"eq.{record['updated_at']}"], ["select", RECORD_COLUMNS]], "body": {"values": {"status": "lost"}, "updated_at": NOW}, "headers": WRITE_HEADERS})
        self.assertEqual(stale["data"], [], "a guard that matches nothing is 200 with no row, passed on as it is")

        label = "`records.archive(id)` / `unarchive(id)`"
        call(label, {"method": "GET", "path": "workspace_properties", "query": [["select", PROPERTY_COLUMNS], ["object_id", f"eq.{docs_id}"], ["order", "position.asc,id.asc"]]})
        archived = call(label, {"method": "PATCH", "path": "workspace_records", "query": [["id", f"eq.{record['id']}"], ["updated_at", f"eq.{NOW}"], ["select", RECORD_COLUMNS]], "body": {"values": {**record["values"], "status": "archived"}, "archived_at": NOW, "updated_at": "2026-11-20T10:00:01.000Z"}, "headers": WRITE_HEADERS})
        self.assertEqual(archived["data"][0]["archived_at"], NOW)
        call(label, {"method": "PATCH", "path": "workspace_records", "query": [["id", f"eq.{record['id']}"], ["updated_at", "eq.2026-11-20T10:00:01.000Z"], ["select", RECORD_COLUMNS]], "body": {"values": {**record["values"], "status": "done"}, "archived_at": None, "updated_at": "2026-11-20T10:00:02.000Z"}, "headers": WRITE_HEADERS})

        label = "`activity.forRecord(id, {limit})`"
        trail = call(label, {"method": "GET", "path": "activity_events", "query": [["select", ACTIVITY_COLUMNS], ["record_id", f"eq.{record['id']}"], ["order", "created_at.desc"], ["limit", "100"]]})
        self.assertEqual({(event["actor_kind"], event["actor_id"]) for event in trail["data"]}, {("human", OWNER_ID)})
        self.assertGreaterEqual(len(trail["data"]), 3)

        label = "`requests.list({status,page,pageSize})`"
        asked = call("`records.create(object, values)`", {"method": "POST", "path": "workspace_records", "body": {"object_id": requests_id, "values": {"title": "Ship it?", "kind": "approval", "status": "open"}}, "headers": WRITE_HEADERS}, 201)["data"][0]
        open_items = call(label, {"method": "GET", "path": "workspace_records", "query": [["select", RECORD_COLUMNS], ["object_id", f"eq.{requests_id}"], ["archived_at", "is.null"], ["order", "created_at.asc,id.asc"], ["values->>status", "in.(open)"]], "headers": PAGE_HEADERS})
        self.assertEqual([row["id"] for row in open_items["data"]], [asked["id"]])

        label = "`requests.answer(id, answer)`"
        answered = call(label, {"method": "PATCH", "path": "workspace_records", "query": [["id", f"eq.{asked['id']}"], ["updated_at", f"eq.{asked['updated_at']}"], ["select", RECORD_COLUMNS]], "body": {"values": {**asked["values"], "answer": "approve", "status": "answered", "answered_at": "2026-11-20"}, "updated_at": NOW}, "headers": WRITE_HEADERS})
        self.assertEqual(answered["data"][0]["values"]["status"], "answered")

        label = "`me()`"
        # The fake has no functions: it answers 404, which is the point here. The call left the
        # machine, and the core's 404 came back as a document, not as a failure of the route.
        for function in ("lumi_workspace_role", "lumi_can_manage"):
            missing = call(label, {"method": "POST", "path": f"rpc/{function}", "body": {"p_workspace_id": workspace_id}}, 404)
            self.assertEqual(missing["data"]["code"], "PGRST205")

        self.assertEqual(sorted(walked), sorted(contract_calls()), "one case per row of the contract's per-method request table")
        self.assertEqual({request.method for request in self.fake.requests}, {"GET", "POST", "PATCH"})


class Refusals(CoreRouteCase):
    def test_an_undocumented_table_or_function(self):
        for path in ("workspace_members", "record_proposals", "record_parties", "workspace_invites", "users", "auth/users", "rpc/accept_workspace_invite", "rpc/submit_record_write", "rpc/promote_record_proposal", "rpc/", "rpc", ""):
            with self.subTest(path=path):
                method = "POST" if path.startswith("rpc") else "GET"
                self.refused({"method": method, "path": path, "body": {} if method == "POST" else None}, 400 if not path else 403)
        self.assertIn("'workspace_members' is not one the contract documents", self.refused({"method": "GET", "path": "workspace_members"}))

    def test_a_delete_and_every_other_undocumented_method(self):
        detail = self.refused({"method": "DELETE", "path": "workspace_records", "query": [["id", f"eq.{SOME_ID}"]]})
        self.assertIn("there is no delete", detail)
        for method in ("delete", "PUT", "HEAD", "OPTIONS", "get", "TRACE"):
            with self.subTest(method=method):
                self.refused({"method": method, "path": "workspace_records"})

    def test_a_write_to_a_table_the_contract_only_reads(self):
        for method, path in (("POST", "workspaces"), ("PATCH", "workspace_objects"), ("POST", "workspace_properties"), ("PATCH", "activity_events")):
            with self.subTest(method=method, path=path):
                self.assertIn("read-only", self.refused({"method": method, "path": path, "body": {"name": "x"}}))

    def test_an_authorization_header_never_reaches_the_core(self):
        """Section 11: an ``authorization`` header inside the envelope is dropped. The request goes
        out with the stored credential, and the envelope's value goes nowhere."""
        theirs = self.testing.mint_token(STRANGER_ID)
        for name in ("authorization", "Authorization", "AUTHORIZATION"):
            answer = self.forwarded({"method": "GET", "path": "workspaces", "query": [["select", "id"], ["slug", f"eq.{WORKSPACE_SLUG}"]], "headers": {name: f"Bearer {theirs}"}}, 200)
            self.assertEqual(len(answer["data"]), 1, "answered as the stored member, who sees the workspace")
        self.assertNotIn(theirs, json.dumps([request.headers for request in self.fake.requests]))

    def test_a_header_the_contract_does_not_document(self):
        read = {"method": "GET", "path": "workspaces", "query": [["select", "id"]]}
        for name in ("apikey", "cookie", "host", "x-forwarded-for", "accept-profile", "content-profile", "proxy-authorization", "x-lumi-actor", "transfer-encoding"):
            with self.subTest(header=name):
                self.assertIn("is not one the contract documents", self.refused({**read, "headers": {name: "x"}}))

    def test_a_documented_header_with_an_undocumented_value_or_place(self):
        read = {"method": "GET", "path": "workspace_records", "query": [["select", "id"]]}
        write = {"method": "POST", "path": "workspace_records", "body": {"object_id": SOME_ID, "values": {}}}
        call = {"method": "POST", "path": "rpc/lumi_can_manage", "body": {"p_workspace_id": SOME_ID}}
        cases = [
            (write, {"prefer": "resolution=merge-duplicates"}),
            (write, {"prefer": "return=representation,resolution=merge-duplicates"}),
            (write, {"prefer": "params=single-object"}),
            (write, {"x-lumi-source": "agent"}),
            (write, {"range": "0-24"}),
            (write, {"prefer": "count=exact"}),
            (read, {"x-lumi-source": "ui"}),
            (read, {"prefer": "return=representation"}),
            (read, {"range": "items=0-24"}),
            (read, {"range": "0-"}),
            (read, {"accept": "application/vnd.pgrst.plan+json"}),
            (read, {"accept": "text/csv"}),
            (call, {"prefer": "params=single-object"}),
            (call, {"x-lumi-source": "ui"}),
        ]
        for envelope, headers in cases:
            with self.subTest(headers=headers, path=envelope["path"]):
                self.refused({**envelope, "headers": headers})

    def test_a_path_that_leaves_the_api_root(self):
        for path in ("../auth/v1/admin/users", "workspace_records/../workspace_members", "rpc/../workspace_members", "..", "/workspaces", "workspaces/", "workspaces/x", "workspaces\\..\\x", "%2e%2e/workspace_members", "workspaces?select=*", "workspaces#x", "workspaces\n", " workspaces"):
            with self.subTest(path=path):
                self.refused({"method": "GET", "path": path})
        self.assertIn("leaves the API root", self.refused({"method": "GET", "path": "../auth/v1/admin/users"}))

    def test_a_full_url(self):
        elsewhere, seen = support.canned_server(self, 200, b"[]")
        for path in (f"{elsewhere}/workspaces", "https://evil.example.test/workspaces", "//evil.example.test/workspaces", "http://127.0.0.1:1/workspaces", "file:///etc/passwd", "ftp://x/workspaces"):
            with self.subTest(path=path):
                self.assertIn("full URL", self.refused({"method": "GET", "path": path}))
        self.assertEqual(seen, [])

    def test_a_select_that_reaches_past_the_documented_columns(self):
        for select in ("*", "id,workspace_members(*)", "*,workspace_objects(*)", "id,secret", "id::text", "count()", ""):
            with self.subTest(select=select):
                self.refused({"method": "GET", "path": "workspaces", "query": [["select", select]]})

    def test_query_entries_outside_the_documented_grammar(self):
        base = [["select", "id"]]
        for entry in (
            ["offset", "10"], ["limit", "ten"], ["and", "(id.eq.1)"], ["not.and", "(id.eq.1)"], ["columns", "id"], ["on_conflict", "id"],
            ["id", "neq.1"], ["id", "not.is.null"], ["id", "eq"], ["archived_at", "is.true"], ["id", "in.1,2"], ["values", "cs.{}"],
            ["values->status", "eq.x"], ["values->>a.b", "eq.x"], ["workspace_objects.slug", "eq.docs"], ["secret", "eq.x"],
            ["order", "id"], ["order", "id.random"], ["order", "secret.asc"], ["order", "workspace_objects(slug).asc"],
            ["or", "(id.eq.1)"], ["or", '(values->>title.ilike."*a*",and(id.eq.1,id.eq.2))'], ["or", 'values->>title.ilike."*a*"'],
            ["or", '(values->>title.fts."a")'], ["or", "()"],
        ):
            with self.subTest(entry=entry):
                self.refused({"method": "GET", "path": "workspace_records", "query": [*base, entry]})
        self.refused({"method": "GET", "path": "workspaces", "query": [*base, ["values->>name", "eq.x"]]})
        self.refused({"method": "GET", "path": "workspaces", "query": [*base, ["or", '(values->>title.ilike."*a*")']]})

    def test_an_insert_outside_the_documented_shape(self):
        ok = {"object_id": self.ids["objects"]["docs"], "values": {"title": "x"}}
        for body in ([ok], [ok, ok], {**ok, "id": SOME_ID}, {**ok, "created_at": NOW}, {**ok, "archived_at": NOW}, {"values": {}}, {"object_id": "docs", "values": {}}, {**ok, "values": "x"}, {**ok, "values": None}, None, "x"):
            with self.subTest(body=body):
                self.refused({"method": "POST", "path": "workspace_records", "body": body, "headers": WRITE_HEADERS})
        for query in ([["select", "id"]], [["on_conflict", "id"]], [["columns", "object_id"]]):
            with self.subTest(query=query):
                self.refused({"method": "POST", "path": "workspace_records", "query": query, "body": ok})

    def test_an_update_outside_the_documented_shape(self):
        row, guard, body = ["id", f"eq.{SOME_ID}"], ["updated_at", f"eq.{NOW}"], {"values": {"a": 1}, "updated_at": NOW}
        for query in ([], [row], [guard], [row, row, guard], [["id", f"in.({SOME_ID})"], guard], [["id", "eq.1"], guard], [["id", "is.null"], guard], [row, guard, ["object_id", f"eq.{SOME_ID}"]], [row, guard, ["limit", "1"]], [row, guard, ["or", '(values->>a.ilike."*b*")']], [row, guard, ["select", "*"]]):
            with self.subTest(query=query):
                self.refused({"method": "PATCH", "path": "workspace_records", "query": query, "body": body})
        for bad in ({**body, "object_id": SOME_ID}, {**body, "id": SOME_ID}, {**body, "created_at": NOW}, {"values": {"a": 1}}, {**body, "values": []}, {**body, "archived_at": 1}, [body], None):
            with self.subTest(body=bad):
                self.refused({"method": "PATCH", "path": "workspace_records", "query": [row, guard], "body": bad})

    def test_a_function_call_outside_the_documented_shape(self):
        ok = {"p_workspace_id": self.ids["workspace_id"]}
        self.refused({"method": "GET", "path": "rpc/lumi_can_manage", "query": [["p_workspace_id", f"eq.{SOME_ID}"]]})
        self.refused({"method": "POST", "path": "rpc/lumi_can_manage", "query": [["select", "*"]], "body": ok})
        self.refused({"method": "POST", "path": "rpc/lumi_can_manage", "body": {**ok, "token": "x"}})
        self.refused({"method": "POST", "path": "rpc/lumi_can_manage", "body": [ok]})
        self.refused({"method": "POST", "path": "rpc/lumi_can_manage"})

    def test_a_read_with_a_body(self):
        self.refused({"method": "GET", "path": "workspaces", "query": [["select", "id"]], "body": {"x": 1}})

    def test_a_document_that_is_not_an_envelope(self):
        for raw in (b"", b"not json", b"[]", b'"GET workspaces"', b"null", b'{"method": "GET", "path": "workspaces", "body": NaN}', b"\xff\xfe"):
            with self.subTest(raw=raw):
                self.refused(None, 400, raw=raw)
        for envelope in (
            {"path": "workspaces"}, {"method": "GET"}, {"method": 1, "path": "workspaces"}, {"method": "GET", "path": ["workspaces"]},
            {"method": "GET", "path": "workspaces", "url": "http://x"}, {"method": "GET", "path": "workspaces", "query": {"select": "id"}},
            {"method": "GET", "path": "workspaces", "query": [["select"]]}, {"method": "GET", "path": "workspaces", "query": [["select", 1]]},
            {"method": "GET", "path": "workspaces", "headers": ["accept"]}, {"method": "GET", "path": "workspaces", "headers": {"accept": 1}},
        ):
            with self.subTest(envelope=envelope):
                self.refused(envelope, 400)

    def test_text_that_is_not_unicode_is_refused_before_it_is_sent(self):
        raw = b'{"method": "POST", "path": "workspace_records", "body": {"object_id": "%s", "values": {"title": "\\ud800"}}}' % SOME_ID.encode()
        self.refused(None, 400, raw=raw)

    def test_a_refusal_quoting_the_stored_token_has_it_taken_out(self):
        for envelope in ({"method": "GET", "path": self.token}, {"method": "GET", "path": "workspaces", "query": [[self.token[:60] + self.token, "eq.1"]]}, {"method": "GET", "path": "workspaces", "headers": {f"x-{self.token}": "1"}}):
            response = self.post(envelope)
            self.assertEqual(response.status_code, 403)
            self.assertIn("[redacted]", response.json()["detail"])


class Limits(CoreRouteCase):
    def test_a_request_larger_than_the_cap(self):
        self.api.forward.MAX_REQUEST_BYTES = 2048
        ok = {"method": "POST", "path": "workspace_records", "body": {"object_id": self.ids["objects"]["docs"], "values": {"body": "x" * 1000}}, "headers": WRITE_HEADERS}
        self.forwarded(ok, 201)
        ok["body"]["values"]["body"] = "x" * 4096
        self.assertIn("larger than", self.refused(ok, 413))

    def test_an_answer_larger_than_the_cap(self):
        self.api.forward.MAX_RESPONSE_BYTES = 1024
        url, _seen = support.canned_server(self, 200, json.dumps([{"id": "x" * 4096}]).encode())
        self.configure(self.token, url)
        response = self.post({"method": "GET", "path": "workspaces", "query": [["select", "id"]]})
        self.assertEqual(response.status_code, 502, response.text)
        self.assertIn("was not passed on", response.json()["detail"])

    def test_a_core_slower_than_the_limit(self):
        self.api.forward.CORE_TIMEOUT_SECONDS = 0.2
        url, _seen = support.canned_server(self, 200, b"[]", delay=1.0)
        self.configure(self.token, url)
        response = self.post({"method": "GET", "path": "workspaces", "query": [["select", "id"]]})
        self.assertEqual(response.status_code, 504, response.text)
        self.assertEqual(response.json()["detail"], "The Lumi core did not answer within 0.2 seconds.")


class Answers(CoreRouteCase):
    READ = {"method": "GET", "path": "workspaces", "query": [["select", "id"], ["slug", f"eq.{WORKSPACE_SLUG}"]]}

    def test_a_core_error_is_still_http_200(self):
        docs_id = self.ids["objects"]["docs"]
        insert = {"method": "POST", "path": "workspace_records", "body": {"object_id": docs_id, "values": {"slug": "same"}}, "headers": WRITE_HEADERS}
        self.forwarded(insert, 201)
        duplicate = self.forwarded(insert, 409)
        self.assertEqual(duplicate["data"]["code"], "23505")
        forbidden = self.forwarded({**insert, "body": {"object_id": SOME_ID, "values": {}}}, 403)
        self.assertEqual(forbidden["data"]["code"], "42501")

    def test_a_token_the_core_does_not_accept_is_the_cores_401_as_a_document(self):
        self.token = PLACEHOLDER_TOKEN + "-not-a-jwt"
        self.configure(self.token)
        response = self.client.post(PREFIX + "/core", json=self.READ)
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual((response.json()["status"], response.json()["data"]["code"]), (401, "PGRST301"))
        self.assertNotIn(PLACEHOLDER_TOKEN, response.text)

    def test_answers_that_are_not_json_or_empty(self):
        for status, body, data in ((500, b"upstream fell over", "upstream fell over"), (204, b"", None), (200, b"", None), (502, b"<html>bad gateway</html>", "<html>bad gateway</html>")):
            url, _seen = support.canned_server(self, status, body)
            self.configure(self.token, url)
            response = self.post(self.READ)
            self.assertEqual(response.status_code, 200, response.text)
            self.assertEqual(response.json(), {"status": status, "data": data, "headers": {}})

    def test_only_content_range_is_passed_back(self):
        url, _seen = support.canned_server(self, 206, b'[{"id":"a"}]', headers={"Content-Range": "0-0/57", "Set-Cookie": "session=1", "Server": "postgrest/16.6", "Location": "http://x"})
        self.configure(self.token, url)
        self.assertEqual(self.post(self.READ).json(), {"status": 206, "data": [{"id": "a"}], "headers": {"content-range": "0-0/57"}})

    def test_a_redirect_is_handed_back_and_not_followed(self):
        elsewhere, seen_elsewhere = support.canned_server(self, 200, b'[{"id":"stolen"}]')
        url, seen = support.canned_server(self, 307, b"", headers={"location": elsewhere + "/workspaces"})
        self.configure(self.token, url)
        self.assertEqual(self.post(self.READ).json(), {"status": 307, "data": None, "headers": {}})
        self.assertEqual((len(seen), seen_elsewhere), (1, []))

    def test_the_token_is_taken_out_of_a_core_answer_that_echoes_it(self):
        url, _seen = support.canned_server(self, 400, json.dumps({"message": f"bad token {self.token}"}).encode(), headers={"content-range": f"*/{self.token}"})
        self.configure(self.token, url)
        response = self.post(self.READ)
        self.assertEqual(response.json(), {"status": 400, "data": {"message": "bad token [redacted]"}, "headers": {"content-range": "*/[redacted]"}})

    def test_not_configured(self):
        support.use_settings(self, self.api.settings, {"LUMI_CORE_URL": self.fake.base_url})
        response = self.post(self.READ)
        self.assertEqual(response.status_code, 503, response.text)
        self.assertEqual(response.json()["detail"], "Lumi is not configured: LUMI_WORKSPACE is not set; LUMI_TOKEN or LUMI_TOKEN_FILE is not set.")
        self.assertEqual(self.fake.requests, [])

    def test_a_token_file_that_cannot_be_read(self):
        env = {"LUMI_CORE_URL": self.fake.base_url, "LUMI_WORKSPACE": WORKSPACE_SLUG, "LUMI_TOKEN_FILE": "/nonexistent/lumi/member-token-file"}
        support.use_settings(self, self.api.settings, env)
        response = self.post(self.READ)
        self.assertEqual(response.status_code, 503, response.text)
        self.assertEqual(response.json()["detail"], "Lumi is not configured: LUMI_TOKEN_FILE names a file that could not be read (FileNotFoundError).")

    def test_core_unreachable(self):
        url = support.closed_port()
        self.configure(self.token, url)
        response = self.post(self.READ)
        self.assertEqual(response.status_code, 502, response.text)
        self.assertEqual(response.json()["detail"], "The Lumi core is unreachable (ConnectError).")
        self.assertNotIn(url, response.text)

    def test_the_route_never_answers_401(self):
        """The app reads a 401 from a plugin route as its own session having ended."""
        source = (support.PLUGIN_DIR / "dashboard" / "plugin_api.py").read_text(encoding="utf-8")
        self.assertEqual(re.findall(r"_refusal\((\d+)", source).count("401"), 0)
        self.assertEqual(sorted(set(re.findall(r"_refusal\((\d{3})", source))), ["400", "403", "413", "503"])
        self.assertEqual({cls.status_code for cls in (self.api.forward.CoreUnreachable, self.api.forward.CoreTimeout, self.api.forward.CoreAnswerTooLarge)}, {502, 504})


if __name__ == "__main__":
    unittest.main()
