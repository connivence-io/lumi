# Three layers, no fork

Lumi is built on the stock Hermes Agent engine, in three separable layers:

1. **Engine** — `NousResearch/hermes-agent` (MIT), upstream. Never forked. Installed and updated with `hermes` itself, same CLI, same Desktop app, same gateway. Fixes we need go upstream as pull requests.
2. **Distribution** — this repository. A Hermes *profile distribution* (`distribution.yaml`, `SOUL.md`, `config.yaml`, `skills/`). Installed with `hermes profile install <url>`; updated in place with `hermes profile update`. Carries the agent, never memories, sessions, keys or workspace data.
3. **Pack (tools)** — the `lumi` plugin, installed as a Hermes plugin, configured with `LUMI_CORE_URL`, `LUMI_WORKSPACE`, `LUMI_TOKEN_FILE`. It gives the agent workspace tools (`workspace_info`, `records_search`, `doc_put`, `task_create`, `ask_human`).

## What a person does

```sh
hermes profile install github.com/connivence-io/lumi --alias
lumi-starter setup        # their own model provider + key
lumi-starter chat         # CLI, or: hermes desktop / hermes webapp for the GUI
```

On a server, the same profile runs behind the Hermes gateway (Telegram, Discord, API server), with `hermes webapp` for the browser UI and `hermes desktop` for the native app.

## Why this is simpler than a desktop fork

- The app is Hermes Desktop (macOS, Windows, Linux; signed releases; auto-update), not a private Electron rebuild.
- The engine is upstream Hermes 1.1.x, not a branch thousands of commits behind.
- Distribution and plugin are plain git repositories; contributors install and open pull requests without touching any private code.
- Anything missing is a plugin capability or a distribution skill, not a fork patch.

## What stays ours

SOUL, skills, the `lumi` plugin and the Lumi core (workspace database, records, docs, decisions). What is Hermes's: the agent loop, models, tools, memory, cron, delegation, Kanban, gateway and Desktop.
