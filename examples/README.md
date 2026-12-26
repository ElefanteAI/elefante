# Try Elefante With One Real Memory

> Applies to v2.18.1 · Audience: first-time users and connected agents

A five-minute check of the full memory loop using a real decision from your
work. No preloaded demo data.

## Before you start

- [Install Elefante](../docs/how-to/install.md) and restart the agent you
  connected during setup.
- Use a real project folder. It is a memory-isolation boundary; Elefante does
  not scan its files or import conversations.
- Choose one durable decision you genuinely want the agent to remember. Do not
  use a password, API key, transcript, guess, or temporary status update.

## 1. Remember one real decision

Tell your connected agent a rule from your work. For example, only if it is
actually your rule:

> Remember for this project: every customer-facing change must be checked on
> desktop and mobile before release.

Read the result: did Elefante add a record, find existing knowledge, or block
the write? A request to remember is not proof that anything was stored.

## 2. Recall it for a later task

Start a new conversation in the same project and ask:

> What must I verify before releasing this customer-facing change?

Have the agent use Elefante Recall once. Check two things:

1. **Memory selection** — the saved decision should be supplied. If nothing
   qualifies, Recall should return no match or blocked, not an unrelated
   memory.
2. **Task use** — the answer should include desktop and mobile checking.
   Selection alone does not prove the answer used the memory well.

## 3. Inspect the evidence in Home

Ask your connected agent to open Elefante Home and use the browser window it
opens. A bare `localhost:8000` visit is inspection-only; action buttons stay
disabled.

1. **Memory Intelligence → Library** — find the decision and inspect its
   source, project, lifecycle, and health.
2. **Recall** — enter the same question and run the read-only check. The
   dashboard shows supplied memory; it does not answer the question.
3. **Recover → Back up now** — create a verified backup and read its receipt.

The demo is complete only when the record is visible, Recall supplies it, the
agent uses it in the task, and the backup reports verified completion. A green
status alone is not enough.

## 4. Keep or remove the demo memory

Keep the record if it remains a real rule. Otherwise open it in **Memory
Intelligence** and use **Archive** so it is no longer eligible for Recall.
Permanent deletion is a separate backup-bound action and is unnecessary for
normal cleanup.

## Advanced agent integration

These are for configuring or building an MCP-capable agent, not additional
first-use steps:

| Guide | Use it for |
|---|---|
| [Agent integration tutorial](AGENT_TUTORIAL.md) | Exact search, Recall, write, correction, and result-handling rules |
| [System-prompt fallback](system-prompt-template.md) | Minimal host guidance when no equivalent instruction surface exists |
| [Complete user guide](../docs/README.md) | Dashboard areas, released features, recovery, and troubleshooting |
| [Tool reference](../docs/reference/tools.md) | Exact schemas for the 18 tools and 2 prompts |
