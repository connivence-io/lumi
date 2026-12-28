---
name: lumi-workspace
description: "Use when reading or writing a Lumi workspace: objects, records, docs, tasks."
license: MIT
---

# Lumi workspace

The Lumi plugin gives this agent workspace tools. Start with `workspace_info` to see the workspace, its objects and whether the connection is configured (`LUMI_CORE_URL`, `LUMI_WORKSPACE`, `LUMI_TOKEN_FILE`).

## Read before you write

1. `objects_list` — the typed tables the workspace has and their record counts.
2. `records_search` — find an existing record before creating one (search by the object and a few keywords).
3. `record_get` / `doc_get` — read the full record or document body before editing it.
4. `record_create` / `record_update` / `doc_put` — write the smallest change that answers the need. Record what you changed in one plain line.
5. `task_create` / `task_update` — capture an idea, a problem, a request or a decision as a task rather than leaving it in the chat.
6. `ask_human` — put a decision in the person's "Needs you" list when you are blocked, with a recommendation and the option not taken.

## Rules

- Never invent a record id or field name: read the object's fields with `objects_list` first.
- One decision per question; state the recommendation and what it costs.
- Never paste secrets, tokens or private keys into a record, a task or a document.
- If a tool answers that the connection is not configured, say so plainly and list the three keys that are missing; do not retry in a loop.
