---
status: RETRIEVAL BENCHMARK; LIVE LOCAL DAEMON; NOT TASK-OUTCOME PROOF
date: 2026-12-25
runtime: DSH 0.3.0-rc.4 desktop; elefante-dsh-memory 0.2.2; 20 live memories
---

# Natural-paraphrase recall benchmark

## What was measured

Twenty-seven read-only natural questions were written from nine stored Elefante
lessons: memory applicability, memory fields, intelligence metric, evidence and
write rules, safe saving, access boundaries, HTTP buffering, real-daemon
validation, and the diagnostic selection lesson. Each question was sent through
the live local Memory search path for the DSH workspace with stored memories
included. A question counted as a hit only if the intended stored lesson was in
the governed `answer_context.selected_evidence`.

This measures whether natural wording reaches the intended stored lesson. It is
not a full Recall/tool-call test and does not grade answer correctness or task
outcomes. Other relevant or generic lessons can appear beside the target; extra
non-target selections were not penalized.

## Result

| Metric | Before round 7 repair | After repair |
|---|---:|---:|
| Target lesson selected | 18 / 27 (66.7%) | **22 / 27 (81.5%)** |
| Questions with no target selected | 9 | 5 |
| Median search latency | 179.5 ms | 161.1 ms |
| Maximum latency | 895 ms | 725 ms |

The four changes were: folder-boundary question (previously selected only the
memory-fields lesson; now returns applicability first), memory-field details,
mock-test sufficiency, and what mocks miss. The first was a wrong-target
selection; the others had no injection before.

## Per-question observations

Letters identify the target lesson; the selected column lists lessons returned
in governed answer context, in order. `✓` means the target was included.

| # | Target | Natural question | Before | After |
|---:|---|---|---|---|
| 1 | A | What should Elefante rely on when deciding if a stored memory applies to the current work? | A, H, I ✓ | A, H, I ✓ |
| 2 | A | Is a repository or project folder a strict boundary for whether a memory can be used? | B ✗ | A, B ✓ |
| 3 | A | Do users need to register folders before DSH memories can be used? | A, D ✓ | A, D ✓ |
| 4 | B | What makes a saved lesson usable by a future session without guessing? | I ✗ | I ✗ |
| 5 | B | What details should a memory record so it can be ignored correctly when conditions change? | NONE ✗ | B ✓ |
| 6 | B | How self-contained should a durable memory be? | B, C ✓ | B, C ✓ |
| 7 | C | Should Elefante count memories or measure accepted task outcomes per token? | C, A ✓ | C, A ✓ |
| 8 | C | How do we know whether Elefante's memory makes the product more useful? | A, C, H ✓ | A, C, H ✓ |
| 9 | C | What should Elefante not use as a proxy for memory intelligence? | A, C, H ✓ | A, C, H ✓ |
| 10 | D | Can recalled memory override the user's instructions? | D, A ✓ | D, A ✓ |
| 11 | D | What should Elefante do when two stored memories conflict? | A, I ✗ | A, I ✗ |
| 12 | D | When is it allowed to store a new memory? | B, D ✓ | B, D ✓ |
| 13 | E | How should Elefante handle a duplicate memory before saving a new one? | C, I ✗ | C, I ✗ |
| 14 | E | How can a memory write or correction be verified safely? | E, H, D ✓ | E, H, D ✓ |
| 15 | E | What should happen if a memory verification check fails after writing? | E, I ✓ | E, I ✓ |
| 16 | F | Can project or privacy checks live only in individual MCP handlers? | F ✓ | F ✓ |
| 17 | F | Why did GraphQuery and ContextGet bypass strict project gating? | F ✓ | F ✓ |
| 18 | F | At what layer should access control be enforced? | NONE ✗ | NONE ✗ |
| 19 | G | Should the request-size middleware read body-carrying methods only, and what happens if it reads GET? | G ✓ | G ✓ |
| 20 | G | What breaks when the server buffers an MCP GET request? | G ✓ | G ✓ |
| 21 | G | Which methods must the Streamable HTTP size wrapper handle? | G ✓ | G ✓ |
| 22 | H | Should mocked recall tests be enough to ship a save or recall change? | NONE ✗ | H ✓ |
| 23 | H | How can we prove a saved memory can really be recalled afterward? | I, D ✗ | I, D ✗ |
| 24 | H | What runtime failures can mocks miss in memory tests? | NONE ✗ | H ✓ |
| 25 | I | Why did a compound recall question find all eight candidates but return nothing? | I ✓ | I ✓ |
| 26 | I | How should a question with several clauses be scored? | I ✓ | I ✓ |
| 27 | I | How do we preserve precision when scoring multi-part recall questions? | I ✓ | I ✓ |

## Repair tested

The previous rule allowed a dense answer to survive a mismatched saved-cue focus
only at semantic ≥0.94 with ≥2 matched terms and coverage ≥0.25. Four direct
answers with strong lexical evidence but semantic 0.892–0.935 were still vetoed.
The selector now also accepts a direct answer at semantic ≥0.88, ≥3 matched
terms, and coverage ≥0.55 when only the saved cue focus differs. Explicit
low-similarity property mismatches and identifier, privacy, lifecycle, trust,
conflict and governance gates are unchanged.

Compiler tests: **74/74** pass, including three new direct-evidence cases and
the existing unknown-property/noise abstention regressions. The deployed
selector SHA-256 is `de4632b714d739e36fbf29633c34fb67b86bd41f6c8a14e31fd310e3520f1b98`.

## Remaining misses and noise

- **Five target misses remain:** future-session usability of a lesson,
  conflicting-memory handling, duplicate-memory handling, “at what layer”
  access control, and proving a saved memory can be recalled later. Their top
  candidate is not always the target; some target vectors are only 0.85–0.88.
  These need better retrieval/paraphrase handling rather than another focus
  threshold.
- **Non-target selections remain:** the applicability lesson is often returned
  beside the intended lesson, and one boundary paraphrase still includes the
  memory-fields lesson second. Selection is more useful than before on that
  query, but precision is not solved.
- **Not evaluated here:** answer correctness in this 27-question set, general
  coding tasks, token savings, long-term retention, or independent users.
