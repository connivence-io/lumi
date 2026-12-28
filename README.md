# Lumi starter — a Hermes profile distribution

This repository is a [Hermes Agent](https://github.com/NousResearch/hermes-agent) **profile distribution**: the Lumi pack (SOUL, config, skills) on the stock upstream Hermes engine. No fork, no private repository, no API key.

## Install

From a clone of this repository (or a git URL once published):

```sh
hermes profile install github.com/connivence-io/lumi --alias
lumi-starter setup            # choose your model provider and paste your own key
lumi-starter chat             # or: hermes -p lumi-starter chat
```

The installer checks your Hermes version (>= 1.0.0), copies the distribution-owned files and creates the `lumi-starter` alias. Your own memories, sessions, `.env` and API keys stay yours and are never overwritten on `hermes profile update`.

## What is inside

- `distribution.yaml` — manifest (name, version, env requirements, distribution-owned paths).
- `SOUL.md` — the Lumi persona: workspace-first, evidence-first, secrets out of chat.
- `config.yaml` — conservative defaults (OpenRouter); replace with your own provider and model.
- `skills/` — two skills: `lumi-workspace` (use the workspace tools once the optional `lumi` plugin is installed) and `ticket-capture`.
- `LICENSE` — MIT.

## What is not inside (by design)

Memories, sessions, transcripts, API keys, bot tokens, the workspace database, the maintainer's own brain. A distribution ships the agent, never its owner's data. Workspace tools start unconfigured until the `lumi` plugin is installed and `LUMI_CORE_URL`, `LUMI_WORKSPACE` and `LUMI_TOKEN_FILE` are set; the agent says what is missing instead of failing silently.

## Update

`hermes profile update lumi-starter` pulls a new version from the recorded source in place; your config, memories, sessions and keys are preserved. Tag each release (`git tag v0.1.0`) and bump `version` in `distribution.yaml`.
