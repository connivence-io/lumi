# Modified for the standalone source preview; see CHANGES.md.
"""Loopback fixtures. Only the in-memory implementation is included."""

from __future__ import annotations

import json
import uuid
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest

from lumi_tools import LumiCore
from lumi_tools.testing import BOOTSTRAP_OBJECTS, FakePostgrest, mint_token
from typing import Any as SelfhostStack

AGENT_ID = "acme.ops.scout"

#: One property of every writable type, and a status list without "archived".
DEALS_OBJECT: dict[str, Any] = {
    "slug": "deals",
    "name": "Deals",
    "primary": "name",
    "properties": [
        {"slug": "name", "name": "Name", "type": "text"},
        {"slug": "stage", "name": "Stage", "type": "select", "options": ["lead", "won", "lost"]},
        {"slug": "amount", "name": "Amount", "type": "number"},
        {"slug": "tags", "name": "Tags", "type": "multi_select", "options": ["vip", "eu", "us"]},
        {"slug": "closed", "name": "Closed", "type": "boolean"},
        {"slug": "due", "name": "Due", "type": "date"},
        {"slug": "contact_email", "name": "Contact email", "type": "email"},
        {"slug": "owner", "name": "Owner", "type": "relation", "relation": "agents"},
        {"slug": "owner_name", "name": "Owner name", "type": "lookup"},
        {"slug": "status", "name": "Status", "type": "select", "options": ["open", "closed"]},
        {"slug": "notes", "name": "Notes", "type": "text"},
    ],
}

#: An object whose agent edits are kept as proposals (`workspace_objects.proposal_gate`).
CONTRACTS_OBJECT: dict[str, Any] = {
    "slug": "contracts",
    "name": "Contracts",
    "primary": "name",
    "proposal_gate": True,
    "properties": [
        {"slug": "name", "name": "Name", "type": "text"},
        {"slug": "terms", "name": "Terms", "type": "text"},
    ],
}

#: The first-run already creates `requests` (the R1 seed), so the extras are only these two.
EXTRA_OBJECTS = [DEALS_OBJECT, CONTRACTS_OBJECT]


@dataclass
class World:
    """One workspace on one backend, and a way to look at the database behind the tools' back."""

    kind: str
    base_url: str
    slug: str
    owner: str
    fake: FakePostgrest | None = None
    stack: SelfhostStack | None = None

    def token(self, subject: str | None = "owner", **claims: Any) -> str:
        subject = self.owner if subject == "owner" else subject
        return self.stack.mint(subject, **claims) if self.stack else mint_token(subject, **claims)

    def core(self, *, subject: str | None = "owner", agent_id: str | None = AGENT_ID, **options: Any) -> LumiCore:
        return LumiCore(self.base_url, self.token(subject), self.slug, agent_id=agent_id, **options)

    def record(self, record_id: str) -> dict[str, Any] | None:
        if self.fake:
            return self.fake.record(record_id)
        out = self.stack.psql(f"SELECT row_to_json(r) FROM public.workspace_records r WHERE r.id = '{uuid.UUID(record_id)}';")
        return json.loads(out) if out.strip() else None

    def activity(self, record_id: str) -> list[dict[str, Any]]:
        """The record's activity events, oldest first."""
        if self.fake:
            return self.fake.activity(record_id)
        out = self.stack.psql(
            "SELECT coalesce(json_agg(row_to_json(e) ORDER BY e.created_at), '[]'::json) "
            f"FROM public.activity_events e WHERE e.record_id = '{uuid.UUID(record_id)}';"
        )
        return json.loads(out)

    def record_count(self) -> int:
        if self.fake:
            return len(self.fake.tables["workspace_records"])
        return int(
            self.stack.psql(
                "SELECT count(*) FROM public.workspace_records r JOIN public.workspace_objects o ON o.id = r.object_id "
                f"JOIN public.workspaces w ON w.id = o.workspace_id WHERE w.slug = '{self.slug}';"
            )
        )

    def add_member(self, role: str = "member") -> str:
        user_id = str(uuid.uuid4())
        if self.fake:
            workspace = next(w for w in self.fake.tables["workspaces"] if w["slug"] == self.slug)
            self.fake.add_member(workspace["id"], user_id, role)
        else:
            self.stack.psql(
                f"INSERT INTO auth.users (id) VALUES ('{user_id}') ON CONFLICT (id) DO NOTHING;"
                "INSERT INTO public.workspace_members (workspace_id, user_id, role) "
                f"SELECT id, '{user_id}', '{role}' FROM public.workspaces WHERE slug = '{self.slug}';"
            )
        return user_id

    def add_party(self, object_slug: str, record_id: str, user_id: str) -> None:
        """Make `user_id` a party on a record: what lets a guest read it."""
        if self.fake:
            self.fake.add_party(record_id, user_id)
        else:
            self.stack.psql(
                "INSERT INTO public.record_parties (user_id, record_type, record_slug, party_kind, party_id, role) "
                f"VALUES ('{uuid.UUID(self.owner)}', '{object_slug}', '{uuid.UUID(record_id)}', 'human', "
                f"'{uuid.UUID(user_id)}', 'participant');"
            )

    def drop_object(self, slug: str) -> None:
        """Remove an object and its properties, the way an operator would.

        The tools never do this; a test uses it to build a workspace that really lacks an object
        first-run creates (e.g. `requests`).
        """
        if self.fake:
            workspace = next(w for w in self.fake.tables["workspaces"] if w["slug"] == self.slug)
            gone = {
                obj["id"]
                for obj in self.fake.tables["workspace_objects"]
                if obj["workspace_id"] == workspace["id"] and obj["slug"] == slug
            }
            self.fake.tables["workspace_objects"] = [o for o in self.fake.tables["workspace_objects"] if o["id"] not in gone]
            self.fake.tables["workspace_properties"] = [p for p in self.fake.tables["workspace_properties"] if p["object_id"] not in gone]
            return
        assert self.stack is not None
        self.stack.psql(
            "DELETE FROM public.workspace_properties WHERE object_id IN (SELECT id FROM public.workspace_objects "
            f"WHERE workspace_id = (SELECT id FROM public.workspaces WHERE slug = '{self.slug}') AND slug = '{slug}');"
            "DELETE FROM public.workspace_objects "
            f"WHERE workspace_id = (SELECT id FROM public.workspaces WHERE slug = '{self.slug}') AND slug = '{slug}';"
        )

    def sibling(self) -> World:
        """Another workspace of the same owner, on the same backend."""
        return new_world(self.kind, self.fake, self.stack, owner=self.owner, extras=[])


def new_world(kind: str, fake: FakePostgrest | None, stack: SelfhostStack | None, *, owner: str, extras: list[dict[str, Any]]) -> World:
    slug = f"ws-{uuid.uuid4().hex[:12]}"
    if fake is not None:
        fake.seed_workspace(slug=slug, name="Acme", owner_id=owner, objects=[*BOOTSTRAP_OBJECTS, *extras])
        return World(kind, fake.base_url, slug, owner, fake=fake)
    assert stack is not None
    stack.bootstrap_workspace(slug=slug, name="Acme", owner_id=owner)
    if extras:
        stack.add_objects(slug=slug, objects=extras)
    return World(kind, stack.base_url, slug, owner, stack=stack)


@pytest.fixture
def fake() -> Iterator[FakePostgrest]:
    with FakePostgrest() as server:
        yield server


@pytest.fixture
def backend(fake: FakePostgrest) -> tuple[str, FakePostgrest, None]:
    return "fake", fake, None


@pytest.fixture
def world(backend: tuple[str, FakePostgrest | None, SelfhostStack | None]) -> World:
    """A workspace with the first-run objects plus `deals` and `contracts`."""
    kind, fake_server, stack = backend
    return new_world(kind, fake_server, stack, owner=str(uuid.uuid4()), extras=EXTRA_OBJECTS)


@pytest.fixture
def bare_world(backend: tuple[str, FakePostgrest | None, SelfhostStack | None]) -> World:
    """A workspace exactly as first-run leaves it: the bootstrap objects and nothing else."""
    kind, fake_server, stack = backend
    return new_world(kind, fake_server, stack, owner=str(uuid.uuid4()), extras=[])


@pytest.fixture
def fake_world(fake: FakePostgrest) -> World:
    """Fake only: for tests that read the HTTP requests the tools sent."""
    return new_world("fake", fake, None, owner=str(uuid.uuid4()), extras=EXTRA_OBJECTS)


@pytest.fixture
def core(world: World) -> Iterator[LumiCore]:
    with world.core() as client:
        yield client
