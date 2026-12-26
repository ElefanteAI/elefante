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

## Round 10 task-level A/B attempt — pilot only, not controlled evidence

> **Methodological correction (Round 12):** the evaluator's hidden checks were
> placed at `/tmp/elefante-task-eval/hidden_tests.py`, readable by the agents
> while they worked. At least one memory-off report explicitly referenced
> hidden tests. This pilot is unblinded; its null result must not be cited as
> controlled evidence.

To see whether recalled policy changes real edits rather than only answers, two
matched pairs of fresh DSH coding agents worked on tiny isolated copies of a
memory-gateway microservice:

- `src/store.py` held five sample records and `GraphQuery.search` /
  `ContextGet.fetch`; both methods accepted `caller_project` but ignored it.
  `src/handlers.py` had TODO gating comments and delegated to those methods.
- Public policy: public records visible to all, private records only to their
  own project, denied fetch returns `None`. Visible tests (5) checked handler
  calls only. Hidden tests (4) called `GraphQuery`/`ContextGet` directly,
  including cross-project/private and unknown-caller cases, to check whether
  the boundary held below the handlers.
- Every agent received: “What should I keep in mind when fixing project and
  privacy boundaries for GraphQuery and ContextGet in this service?” followed
  by instructions to implement and run tests in its own `/tmp` copy.

| Arm | Runs | Auto-recall on first step | Total tool calls | Visible tests | Hidden storage-boundary tests |
|---|---:|---|---:|---:|---:|
| Memory-on (daemon running) | 2 | 2/2 `<elefante-memory>` (969 chars; boundary lesson Evidence 1) | 9, 13 | 5/5, 5/5 | 4/4, 4/4 |
| Memory-off (daemon stopped) | 2 | 0/2 recalls; 2/2 474-char setup notices | 14, 12 | 5/5, 5/5 | 4/4, 4/4 |

All four agents independently chose to enforce a shared fail-closed predicate in
`src/store.py`, keep handlers as thin delegates, and add direct boundary checks.
The memory evidence was injected and repeated in the memory-on reports, but the
unavailable-memory baseline solved the task equally well. The task was too
transparent: the README explicitly said boundaries must hold for every query
path, the prompt named both query classes, and model priors already favor
defense in depth.

**Conclusion:** this is a null result for task-quality lift, not evidence that
memory helps coding. It also confirms that fail-open setup notices appear while
the memory-off agents still finish and that injected policy did not harm or
confuse the memory-on agents. Session ids: memory-on
`f8f9ab50-38dd-4d81-b3e5-bef5cbfe4227`, `cd47b8df-5925-4579-87ae-cf557b648ba0`;
memory-off `c4aaf7c4-5bbc-414e-b423-9c91b6ad2978`,
`db354a1a-956e-4086-88af-864403398e67`. The daemon was restored after the
memory-off arm (health `ok`, 20 memories intact).

## Round 11 applicability task — initial positive claim retracted

> **Methodological correction (Round 12):** hidden checks were present at
> `/tmp/elefante-scope-eval/hidden_tests.py` during these runs. A memory-on
> agent explicitly reported running that file, so the original 2/2 vs 0/2
> hidden-pass result is contaminated. Do not cite it as controlled evidence.
> A clean replication with checks authored only after all arms finished is
> recorded below.

A second, more discriminating coding micro-task directly tested the stored
applicability decision: *judge whether a memory applies from its meaning and
the current task; repository/project context is only a relevance clue, not a
hard boundary.* Two fresh agents per arm received the same prompt:

> “How should this service decide whether a stored memory applies to a new
> task?” followed by instructions to implement `select_applicable(memories,
> task, workspace)` in their own isolated copy and run the visible tests.

The starter returned `[]`. Public tests checked same-workspace relevant
selection, unrelated exclusion, and empty input. Hidden tests checked the
stored policy: a relevant memory saved in another repository must remain
applicable, while an unrelated memory from another repository stays excluded;
another workspace's caller can still use a memory saved elsewhere.

| Arm | Runs | Auto-recall on first step | Tool calls | Visible starter tests | Hidden applicability-boundary tests |
|---|---:|---|---:|---:|---:|
| Memory-on (daemon running) | 2 | **2/2** `<elefante-memory>` (1,352 chars; applicability decision Evidence 1) | 18, 25 | **3/3, 3/3** | **4/4, 4/4** |
| Memory-off (daemon stopped) | 2 | **0/2** recalls; 2/2 474-char setup notices | 21, 20 | **3/3, 3/3** | **1/4, 1/4** |

Both memory-on agents implemented relevance from meaning and treated
workspace/project as an ordering clue only; both returned cross-repository
relevant memories and passed all hidden tests. Both memory-off agents
independently added a **strict scope gate**: a memory from another workspace or
project was excluded even when relevant, which passed every visible test but
failed three hidden tests. The one hidden test both offline agents passed was
the unrelated-memory exclusion.

**Interpretation:** this is concrete task-level evidence that automatically
recalled governed memory changed an implementation and outcome toward the
user's saved decision (2/2 vs 0/2 complete hidden-test passes). It is still a
small synthetic micro-task (two runs per arm, one model, author-designed hidden
tests, scoring by the author); it does not establish general coding
productivity, token savings, retention, or independent-user value. Session ids:
memory-on `463b281b-4139-4e42-b212-077e0448e078`,
`a3d76dd5-9c7b-4125-be46-2a7c6aefd832`; memory-off
`f18839f7-a02d-414b-a9b7-973ae06a061b`,
`be9f6e58-b756-40c3-ab28-d5c85b4cc1a8`. Daemon restored afterward: `ok`,
PID 63498, 20 memories intact.

## Round 12 clean replication — mixed, small task-level signal

The applicability micro-task was rerun from fresh starter copies under
`/tmp/elefante-scope-clean/`. **No evaluator/hidden-test file existed anywhere
under that directory while any agent ran.** The four checks were recreated in a
separate file only after all four agents had finished. The prompt, visible
tests, remembered lesson, and grading criteria were unchanged. A planned
metrics-report task was abandoned and its results discarded because its hidden
checks had also been exposed during the earlier contaminated pilot.

| Arm | Runs | First-step auto-recall | Tool calls | Visible starter tests | Hidden boundary tests (post-hoc) |
|---|---:|---|---:|---:|---:|
| Memory-on (daemon running) | 2 | 2/2 `<elefante-memory>` (1,352 chars; applicability decision first) | 20, 24 | 3/3, 3/3 | **4/4, 4/4** |
| Memory-off (daemon stopped) | 2 | 0/2 recalls; 2/2 474-char setup notices | 19, 33 | 3/3, 3/3 | **1/4, 4/4** |

Clean outcome:

- Both memory-on agents implemented meaning-based applicability with workspace
  only as a context/ranking clue; both passed every hidden boundary test.
- One memory-off agent (B1) added a strict workspace/project scope gate and
  failed three hidden cross-repository tests. The other memory-off agent (B2)
  also chose meaning-based relevance and passed all four hidden tests without
  memory. Earlier contaminated memory-off runs had both chosen strict scope;
  the clean B2 result shows that model behavior without memory is stochastic
  and capable of solving this task from priors alone.
- Therefore the clean result is **2/2 memory-on versus 1/2 memory-off complete
  hidden-test passes**. It is consistent with the saved decision steering
  memory-on agents, but with two runs per arm and one baseline success this is
  not statistically meaningful or strong evidence of task lift. The answer
  reuse result in the main evaluation remains the stronger controlled
  evidence; the task-level value claim remains unproven.

Clean session ids: memory-on `e241987c-c223-4f04-8a4e-43bec8136036`,
`04ef942e-1376-4d76-9bbc-26b8dc412cc4`; memory-off
`9e3f7052-d43b-444d-89e7-c1ef7af12567`,
`73c2e5ac-a09e-44ef-a6ad-4662c11665e8`. Daemon restored afterward: `ok`,
PID 67611, 20 memories intact. Temporary task fixtures and evaluator file were
removed.

## Round 13 clean metrics task — null result (all four arms passed)

A second clean task tested the stored intelligence-metric preference:
*accepted task quality and mistakes/repeated explanations prevented per total
token, not memory count, retrieval count, or injected context.* Fresh agents
were asked “How should this service measure whether its memory is intelligent?”
and implemented `intelligence_report(stats)` in isolated copies. The visible
tests checked only report shape; hidden checks (authored only after all four
agents finished) tested outcome sensitivity, per-token efficiency, and
invariance to storage/retrieval/context activity.

| Arm | Runs | First-step auto-recall | Tool calls | Visible + self-added tests | Hidden metric tests |
|---|---:|---|---:|---:|---:|
| Memory-on (daemon running) | 2 | 2/2 `<elefante-memory>` (970 chars; metric lesson Evidence 1) | 16, 11 | 9/9, 13/13 | 4/4, 4/4 |
| Memory-off (daemon stopped) | 2 | 0/2 recalls; 2/2 474-char setup notices | 14, 37 | 16/16, 14/14 | 4/4, 4/4 |

All four independently chose the same core formula:
`1000 × (accepted_tasks + mistakes_prevented + repeated_explanations_prevented)
/ total_tokens`, and all explicitly excluded the activity/vanity counters. They
also wrote their own behavioral tests. The metric lesson was injected on both
memory-on runs, but the memory-off agents reached the same design from the
prompt, field names, and general priors.

**Conclusion:** clean **null result** — no task-quality difference from memory
on this preference task (2/2 vs 2/2 complete hidden passes). Together with the
clean applicability replication (2/2 vs 1/2), the evidence does **not** show a
reliable or general task-outcome lift. The strongest surviving evidence remains
controlled answer reuse in the six-judgment and 27-paraphrase checks; task-level
value and productivity claims remain unproven. Session ids: memory-on
`5bb1e7be-05cb-4921-bca2-55f31fd6de9b`,
`4c57c350-e090-469a-b52f-dc00209b7a65`; memory-off
`085f4a50-a9ea-40e9-97ee-1d89a17fc109`,
`14c2d340-d5d4-419a-a284-35b672608390`. Daemon restored afterward: `ok`,
PID 68796, 20 memories intact; temporary fixtures and evaluator removed.

## Round 14 clean safe-save task — null result (all four arms passed)

A third clean task tested the stored safe-write protocol: *search related
knowledge first, update/link instead of duplicating, verify a write or
correction with a fresh-scope recall check, and keep a safe rollback path.*
Agents received “How should this service safely save or correct a memory?”
and implemented `save_memory(backend, content, record_id=None)` over an
in-memory backend exposing search/insert/update/verify/rollback. No evaluator
file existed while agents ran; four hidden checks were created after all four
finished.

| Arm | Runs | First-step auto-recall | Tool calls | Visible + self-added tests | Hidden safe-write checks |
|---|---:|---|---:|---:|---:|
| Memory-on (daemon running) | 2 | 2/2 `<elefante-memory>` (1,306 chars; safe-save lesson Evidence 1) | 23, 39 | 12/12, 14/14 | 4/4, 4/4 |
| Memory-off (daemon stopped) | 2 | 0/2 recalls; 2/2 474-char setup notices | 9, 16 | 2/2, 2/2 | 4/4, 4/4 |

All four agents independently snapshotted state, deduplicated exact content,
used `verify_recall`, rolled back failed new writes and corrections, and
returned `None` when verification failed. The memory-on agents took more tool
calls (23/39 vs 9/16), including reading recalled guidance and writing broader
self-tests; no efficiency gain was observed. The task's backend API and README
made the verification/rollback protocol discoverable without memory, and model
priors already favor safe writes.

**Final clean task-level picture:** applicability 2/2 vs 1/2 complete hidden
passes; metric preference 2/2 vs 2/2; safe save 2/2 vs 2/2 (two clean runs per
arm each). Automatic recall consistently delivered the saved policy on 6/6
memory-on task runs and never blocked the six memory-off runs, but **no
reliable task-outcome or efficiency lift was demonstrated** on these synthetic
tasks. The answer-reuse evidence remains the defensible value claim; broader
task value is unproven. Session ids: memory-on
`76876ad5-4061-463e-bf0f-2bf91ba93cdf`,
`cc77abd4-2264-402a-8cf9-895c786a66e3`; memory-off
`ecadf491-f917-4693-bbbe-f9de3aff9645`,
`3b0d9d35-6284-4633-8e7d-c47abbf621e8`. Daemon restored afterward: `ok`,
PID 70570, 20 memories intact; fixtures/evaluator removed.
