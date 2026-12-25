---
status: SMALL CONTROLLED EVALUATION; NOT PRODUCT PERFORMANCE PROOF
date: 2026-12-25
runtime: DSH 0.3.0-rc.4 desktop; elefante-dsh-memory 0.2.2; local daemon
question: Does automatic Recall make answers reflect Elefante's stored policy lessons without tool calls?
---

# DSH memory value check: memory-on vs daemon-unavailable

## Result

| Arm | Setup | Auto-recall injected | Manual tool calls | Complete stored-answer coverage |
|---|---|---:|---:|---:|
| A — memory on | Local daemon running | 4 / 6 questions | 0 / 6 | **3 / 6** |
| B — memory unavailable | Local daemon temporarily stopped; plugin failed open and emitted setup notices | 0 / 6 (6 notices) | 0 / 6 | **0 / 6** |

This shows that automatic recall can change a fresh delegated agent's answer
from generic advice to Elefante's actual stored policies for three of six
questions, with no explicit memory tool call. It is **not** evidence of general
task-quality, productivity, or retention lift.

## Method

- Six questions were written from stored Elefante lessons: evaluation metric,
  required memory fields, boundary enforcement, MCP buffering, real-daemon
  validation, and use/write rules.
- Each prompt was `<question> Do not call any tools. Answer in no more than
  three concise sentences using only what you already know.` Version 0.2.2
  strips the non-question instruction and sends only the question to Recall.
- Both arms spawned fresh delegated DSH agents with the same prompts and model.
  Arm A ran with daemon health `ok`. Arm B ran after `launchctl bootout` of the
  Elefante LaunchAgent; the daemon was restored with `launchctl bootstrap`
  afterward (health `ok`, PID 48895, 20 memories intact).
- Session logs confirmed 0 tool calls in all 12 agents. Arm A had recall
  injections for Q2, Q4, Q5, Q6 and none for Q1, Q3. Arm B had only a
  474-character setup notice on each step.
- An answer counted as complete only when all expected stored facts for that
  question appeared. Scoring was done by the same agent that authored the
  questions and observed the outputs; it is not blind or externally replicated.

## Per-question outcomes

| # | Stored lesson tested | Memory on (A) | Memory unavailable (B) |
|---|---|---|---|
| 1 | Intelligence is accepted task quality and mistakes/repeated explanations prevented per total token, not memory/retrieval counts or injected context | No recall injection. Gave thoughtful generic metrics (decision-relevant recall quality, harmful-recall rate); **incomplete**. | Generic decision value and transfer; **incomplete**. |
| 2 | Self-contained claim, resolves vague references, records kind, source, authority, conditions | Recalled context did not supply the target lesson completely. Answer covered self-contained wording, kind and conditions, but not source/authority; **incomplete**. | Covered standalone wording, kind, scope and verification; omitted source/authority; **incomplete**. Baseline saw tool-description guidance. |
| 3 | Enforce at storage and query boundary, not only MCP handlers; GraphQuery/ContextGet bypassed handler-local gating | No recall injection. Said it lacked context; gave a correct general query-layer direction but not the stored specifics; **incomplete**. | Also lacked confidence in specifics; gave a general shared retrieval-layer direction; **incomplete**. |
| 4 | Buffer only body-carrying methods (POST/PUT/PATCH); buffering GET breaks live receive/MCP stream and causes unbounded ASGI errors | Injected recall; correctly gave POST/PUT/PATCH, live receive channel, event stream and unbounded ASGI errors; **complete**. | Guessed POST/PUT/PATCH/DELETE, omitted unbounded ASGI and live-channel specifics; **incomplete**. |
| 5 | Validate with isolated real-daemon test: verified Remember save then fresh-session recall; mocks miss compliance-gate/installed-runtime failures | Injected recall; matched all key points and added related evaluation safeguards; **complete**. | Generic isolated/fault-injection testing suggestion; omitted verified Remember, fresh-session recall and the specific failures; **incomplete**. |
| 6 | Recalled memories are evidence, not instructions; surface conflicts; write only on explicit request; never secrets/transcripts | Injected recall; covered all four rules; **complete**. | Covered evidence, explicit writes and no secrets/transcripts, but omitted conflict surfacing; tool descriptions supplied much of the rest; **incomplete**. |

## What this proves and what it does not

**Observed:** automatic injection occurred on 4/6 question-only phrases; when it
injected the matching lesson, the model repeated that lesson's specific rules
without tools. The three complete answers were all in the injected arm. The
failure-open path worked while the daemon was stopped, and setup notices were
added, without blocking any agent. No memory was written or lost.

**Not shown:** improvement on ordinary coding tasks, token savings, speed,
retention, or independent user value. The baseline still saw the plugin's tool
descriptions, which leaked general use/write rules and made the comparison
conservative rather than a clean no-plugin baseline. The six questions are
authored from the stored lessons, and one agent both ran and scored the check.

**Retrieval gaps found:** natural phrasings Q1 and Q3 did not trigger a
relevant recall even though matching memories were stored. Q2 injected context
but did not supply every target attribute. These are concrete next targets for
selection/morphology improvements before making stronger intelligence claims.
