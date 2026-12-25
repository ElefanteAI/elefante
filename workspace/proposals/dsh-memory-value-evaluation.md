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
| A initial — memory on | Local daemon running, original selector | 4 / 6 questions | 0 / 6 | **3 / 6** |
| A repaired — memory on | Same daemon and plugin, dense-paraphrase selector repair deployed | **6 / 6** | 0 / 6 | **6 / 6** |
| B — memory unavailable | Local daemon temporarily stopped; plugin failed open and emitted setup notices | 0 / 6 (6 notices) | 0 / 6 | **0 / 6** |

After repairing the two selector failures found by the initial arm, automatic
recall supplied the relevant stored policy for all six questions; fresh agents
then reproduced the stored specifics with no explicit memory tool call, versus
zero complete answers when memory was unavailable. This is controlled answer
delivery/reuse evidence, **not** general task-quality, productivity, or
retention lift.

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

## Round 6 repair and rerun

The three missing cases were diagnosed against the live search response:

- **Q1 and Q3 were vetoed by saved-cue focus.** Q1's stored metric lesson was
  semantically ranked second (`0.942`) and matched two effective terms, but
  asked as “what metric…judge” against a cue saved as “how…measure”; Q3's
  boundary lesson ranked first (`0.965`, seven matched terms, coverage `0.78`)
  but asked “where” against a cue saved as “why”. Both were rejected as
  `recall_cue_focus=different`.
- **Q2 was ranked last among its admissible candidates.** The memory-fields
  lesson was the only high-coverage direct answer (`5/9` terms, coverage
  `0.556`, `direct_answer=1`), but its `context` role gave it lower
  actionability (`0.308`) than three role-boosted guidance candidates
  (`0.358–0.371`), so it fell outside the three-item answer.

The selector now allows a dense independent direct answer to survive only a
`different` cue-focus mismatch when semantic similarity is at least `0.94`,
at least two effective query terms match, and effective coverage is at least
`0.25`. It does not relax low-similarity explicit property mismatches;
identifier, scope, trust, privacy, lifecycle, conflict and governance gates
remain unchanged. Admissible direct answers now rank ahead of role-only
guidance, with higher effective query coverage first among them.

Verification:

- Compiler suite: **71/71** pass, including three new regressions for the
  natural metric/location paraphrases and direct-answer priority. Set of
  retrieval/routing/adapter suites: **302 passed, 57 skipped, 2 deselected**.
- Live direct Recall after hot-deploying the repaired selector:
  Q1 `supplied` 1 (the metric lesson), Q2 `supplied` 2 (memory-fields lesson
  first), Q3 `supplied` 1 (the boundary lesson).
- Full memory-on rerun with six new fresh agents: **6/6 injected**, **0 tool
  calls in all six**, and **6/6 complete stored-answer coverage**. Session ids:
  Q1 `5a705542-b5d2-4c98-bd97-2eb665b12423`;
  Q2 `da8552ab-2c65-4d1b-86bc-6846967571e7`;
  Q3 `7ec336cc-2e2f-4454-9644-bbda5e9fdabb`;
  Q4 `1b0f2050-beef-409f-9fa8-4e7b08bd3f74`;
  Q5 `af573cb1-1f40-44e3-9b0b-77397c2fd677`;
  Q6 `7afb81e2-936f-4da8-a82b-22b98961775e`.
  Q1 now answered accepted task outcomes, repeated mistakes prevented per total
  token, and explicitly rejected counts/context size. Q2 included standalone
  wording, vague-reference resolution, kind, source, authority and conditions.
  Q3 named storage/query boundary, handler-local bypass and both queries.
- The memory-unavailable arm was not rerun because the selector is not reached
  when the daemon is unreachable; its six prior zero-complete answers and
  notices remain the comparison. The repaired arm is still one model,
  self-authored questions and non-blind scoring, so the result proves
  controlled answer reuse, not broad task outcomes or independent adoption.
