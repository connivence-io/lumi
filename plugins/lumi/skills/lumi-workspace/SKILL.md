---
name: lumi-workspace
description: "Use the Lumi workspace tools: find a record before creating one, ask the human with ask_human, leave a decision with ask_decision, show a record or a question as a card, and know what a write records."
version: 0.1.0
license: MIT
metadata:
  hermes:
    tags: [Lumi, Workspace, Records, Docs, Tasks]
---

# The Lumi workspace

A Lumi workspace is shared with the humans you work for. It holds **objects** (typed tables such as
`tasks`, `docs`, `projects`) and their **records**. You reach it with fourteen tools of the toolset
`lumi`. The humans see the same records in their app, and they see every change you make.

## Start

1. Call `workspace_info` once. It gives the workspace, the slugs of its objects, whether `ask_human` can
   be used (`needs_you`), whether `ask_decision` can be used (`has_decisions`), and the identity your
   writes are recorded under (`acting`).
2. Call `objects_list` with `object` set before you write to an object for the first time. The property
   names it returns are the only keys the write tools accept, and it lists the options of a select.

## Find before you create

A duplicate is worse than a late answer: the human then has two records and does not know which is true.

- Before `record_create` or `task_create`, call `records_search` on that object with `text` set to the
  name you are about to use. If a record matches, update it with `record_update` or `task_update`.
- Before `doc_put` on a new doc, call `doc_get` with the slug, or `records_search` on `docs`.
- `records_search` cuts long text at 200 characters. Read the whole record with `record_get` before you
  decide it is not the one, and before you change it.
- `doc_put` replaces the body whole. Read it with `doc_get` first, change the part you mean to change,
  and send the whole body back.
- `record_update` and `task_update` are patches: only the properties you name change.
- There is no delete. `record_archive` takes a record out of lists and search; a human can restore it.
  Archive only what you were asked to remove, or what you created by mistake in this conversation.

## Ask the human with `ask_human`

Use `ask_human` when you are blocked on a question or need an approval and you have **no**
recommendation to offer. When you do have one, use `ask_decision` below instead. Do not guess, and do
not write the question into a doc or a task where nobody looks for it.

- `question` is one line. Put the context in `detail` (markdown). When the answer is one of a few, list
  them in `choices`. Set `kind` to `approval` when you ask for a yes or a no on something you will do.
  Set `about` to the id of the record the question concerns.
- The question becomes an item of the human's "Needs you" list, with status `open`, signed with your
  agent id. The tool returns the item's `id`. Keep it.
- **Nothing calls you back.** The human answers in their app, when they see it: that may be minutes or
  days. Their answer is written to the item: `status` becomes `answered` and the reply is in
  `values.answer`. A human may also set the item to `dismissed`: take that as "no answer; do not go on".
- To learn the answer, call `record_get` with the item's id, at the start of a later turn or when the
  human comes back to the conversation. Do not poll in a loop, and do not keep working on the part that
  depends on the answer.
- Say in your reply to the human that you asked, and what you are waiting for. In this chat, that reply is the question card: copy `card` alone onto its own line and end the turn. Do not wait and do not poll.
- A message that starts with `[Lumi]` is the person's answer or dismissal. Read it and go on. The two sentences are in Show a card. The stored answer is still on the item, where `record_get` reads `values.answer`.
- Before you ask, call `records_search` on `requests` with `filters` `{"status": "open"}`: if your
  question is already open, do not ask it twice.
- If the tool answers `needs_you_unavailable` or `agent_id_required`, nothing was sent. Ask the question
  in the conversation instead, and tell the human what the error said.

## Ask for a decision with `ask_decision`

When you know what you would do, do not ask an open question: leave a decision. It carries your
recommendation, so the human answers in one click instead of reading a paragraph.

- `question` is one line. `recommendation` is one line: the choice you would make and why. `choices`
  lists the allowed answers, the recommended one first. `owner` and `deadline` are optional; put the
  context in `detail` and the record concerned in `about`.
- The decision becomes a record of the `decisions` object, with status `open` and your agent id in
  `asked_by`. The tool returns its `id`. Keep it.
- **Nothing calls you back.** The human answers in their app: `status` becomes `answered`, and
  `values.answer` and `values.reason` carry the reply. Read them with `record_get` at the start of a
  later turn. Do not poll in a loop.
- If you also ask in the conversation, write the decision **first**, then ask: if the human walks away,
  the decision is still in their "Needs you" list. When they answer, write it back to the record with
  `record_update` (`answer`, `reason`, `status` `answered`, `decided_at`, `decided_by`).
- Show the record card and end the turn: copy the `card` field alone onto its own line.
- Before you ask, call `records_search` on `decisions` with `filters` `{"status": "open"}`: if the same
  decision is already open, do not ask it twice.
- If the tool answers `decisions_unavailable` or `agent_id_required`, nothing was sent. Ask in the
  conversation instead, and say what the error said.

## What a write records

- Each create, update and archive leaves one row in the workspace's activity trail, which the humans
  read. `activity_recent` shows it to you: when, who, the action, the object and the record.
- "Who" is the identity in `acting` of `workspace_info`. In this version a write made with these tools is
  recorded as the workspace member whose credential the plugin holds, not as you. Your agent id appears
  only as `asked_by` on the questions you ask. So do not tell a human "the trail shows I did it", and
  say in your reply which records you created or changed, with their ids.
- A refused write changes nothing. An unknown property name or a value of the wrong type refuses the
  whole write: read the error, fix the arguments with `objects_list`, and try once more.

## Show a card

Show a card when you have created or changed a record the person asked about, or when they ask to see one. One card per record, never one per row of a search.

Copy the `card` field alone onto its own line. Do not invent a directive the field did not give you. The two forms are:

::lumi-record{object="<slug of the object>" id="<uuid of the record>"}

::lumi-request{id="<uuid of the item>"}

After `ask_human`, show the question card and end the turn. Do not wait and do not poll.

A message that starts with `[Lumi]` is the person's answer or dismissal. Read it and go on. It is exactly one of:

[Lumi] Request <id> answered: <answer>

[Lumi] Request <id> dismissed.

## When the tools are not in the list

A default session does not put these fourteen tools in the tool list. Call each one by its name above, through tool_call. tool_search lists the name; tool_describe loads the arguments.

## When a tool answers an error

A tool does not fail: it answers `{"error": {"code", "message", "hint"}}`. Read `hint`.

| `code` | What to do |
| --- | --- |
| `not_configured` | The plugin lacks a setting, and the message names it. Tell the human; no tool will work until they set it. Do not retry. |
| `unauthorized`, `forbidden`, `workspace_not_found` | The credential is refused or cannot do this. Tell the human. Do not retry. |
| `unreachable` | The workspace did not answer. Try once more later, then tell the human. |
| `unknown_object`, `unknown_property`, `invalid_value`, `invalid_arguments` | Your arguments are wrong. Call `objects_list` and correct them. |
| `needs_you_unavailable`, `decisions_unavailable` | The workspace lacks that object. Nothing was sent: ask in the conversation. |
| `not_found`, `archived` | The record is not there, or is archived. Search again; do not create a copy without asking. |
| `conflict` | Someone saved the record since you read it, or the slug is taken. Read it again with `record_get`, or find the other record with `records_search`, then decide. |
| `core_error`, `internal_error` | Not yours to fix. Do not retry more than once; tell the human what the message said. |
