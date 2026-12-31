# Lumi

Lumi is a workspace for people and agents, built on the stock Hermes Agent engine (MIT, never forked). This repository carries two layers:

- **`lumi-starter`** — a Hermes profile distribution (`distribution.yaml`, `SOUL.md`, `config.yaml`, `skills/`): install it with one command and bring your own model key.
- **source preview** — the `lumi` Hermes plugin, `lumi-tools` (agent workspace tools), `lumi-client`, `lumi-router` and `workspace-ui`, with synthetic fixtures and tests.

## Quick start — Lumi as a Hermes profile

Requirements: [Hermes Agent](https://github.com/NousResearch/hermes-agent) >= 1.0.0 (CLI, Desktop or gateway).

```sh
hermes profile install github.com/connivence-io/lumi --alias
lumi-starter setup            # choose your model provider and paste your own key
lumi-starter chat             # or: hermes -p lumi-starter chat
```

The installer copies the distribution files and creates the `lumi-starter` alias. Your memories, sessions, `.env` and API keys stay yours and are never overwritten by `hermes profile update lumi-starter`. The optional `lumi` plugin adds workspace tools; it is configured with `LUMI_CORE_URL`, `LUMI_WORKSPACE` and `LUMI_TOKEN_FILE`. See `docs/ARCHITECTURE.md` for the three-layer design.

### Optional: install the `lumi` plugin

The plugin ships in this repository under `plugins/lumi`. The Hermes plugin installer does not yet accept a remote URL with a subdirectory, so install it from a local clone:

```sh
git clone https://github.com/connivence-io/lumi.git
cd lumi
hermes plugins install "file://$PWD#plugins/lumi" --enable --yes-deps
```

## Workspace developer preview

This repository also ships `lumi-starter`, a Hermes profile distribution (`distribution.yaml`, `SOUL.md`, `config.yaml`, `skills/`): install it with `hermes profile install github.com/connivence-io/lumi --alias`. The source packages and the `lumi` plugin live below under `packages/` and `plugins/`.

Build a project workspace for people and agents. The example connects a React interface, a typed client and agent tools for documents, records, tasks, questions and activity. Start with the tests, not a live account. No private repository is required by design.

**Scope:** source for contributors. Not a one-click plugin, server, desktop distribution or production deployment. The test backend is an in-memory stand-in, not a persistent brain. A real workspace requires a compatible core. The optional routing example only classifies input locally. No provider or subscription is needed for these tests.

## First run — no account, no package download

From the repository root, with Node 22.18+ supporting type stripping:

```sh
node --experimental-strip-types --test packages/lumi-router/test/offline.test.mjs
```

## First workspace change

Use Python 3.11+ in an isolated environment with `httpx` (0.27 or later, below 1), `pytest` 8+ and `fastapi`. The tools lockfile is available under `packages/lumi-tools`; FastAPI and its test client are additional dependencies for plugin tests. Inspect the skipped test count: a minimal environment can skip host-dependent coverage. Install dependencies in your own environment before these commands. Use only synthetic fixtures.

```sh
export PYTHONPATH="$PWD/packages/lumi-tools/src"
export LUMI_INTEGRATION=0
python -m pytest -q packages/lumi-tools/tests/test_docs_tasks_tools.py -k task_create
python -m pytest -q packages/lumi-tools/tests
python plugins/lumi/scripts/vendor_lumi_tools.py --check
python -m unittest discover -s plugins/lumi/tests
```

Start with a failing test for a boundary condition in task creation. Adjust the handler in `packages/lumi-tools/src/lumi_tools`, then regenerate the vendor copy using `python plugins/lumi/scripts/vendor_lumi_tools.py`. If the interface changes, run `python packages/lumi-tools/scripts/generate_contract.py`, review `contracts/agent-tools.json`, and rerun the checks. Do not edit generated files by hand.

## Client and UI

Use a modern Node and npm compatible with the lockfiles. Initial dependency downloads require access to the package registry. From the root:

```sh
(cd packages/lumi-client && npm ci && npm run typecheck && npm test)
(cd packages/workspace-ui && npm ci && npm run typecheck && npm test)
(cd plugins/lumi && npm ci && npm run verify)
```

The plugin build emits `plugins/lumi/desktop/plugin.js` locally. Do not submit the generated file. The test host, display actor prefix and IDs are illustrative. Integration with a particular host, authentication, persistence and deployment are separate concerns. See the contribution guide before signing off a commit.

## License

Apache License 2.0 for the code, packages and plugin (see `LICENSE` and `NOTICE`); MIT for the `lumi-starter` distribution and the workspace skill at `plugins/lumi/skills/lumi-workspace` (see `LICENSE-MIT`). Contributions are accepted with DCO 1.1 sign-off (see `CONTRIBUTING.md`); no copyright assignment. See also `CHANGES.md`, `TRADEMARKS.md` and `TESTING.md`.
