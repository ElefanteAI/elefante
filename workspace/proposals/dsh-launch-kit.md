# Elefante memory for DSH — historical launch-kit draft

> **Superseded draft for 0.2.8.** Do not cite its proof or metrics as current;
> see [`workspace/understanding/PROJECT-KNOWLEDGE-MODEL.md`](../understanding/PROJECT-KNOWLEDGE-MODEL.md).

Status: internal launch plan for **0.2.8**. Nothing here is approved external
copy; no “best ever,” productivity, ROI, or injection-proof claim belongs in a
launch until independent evidence exists.

## One sentence

**Your DSH agent forgets between sessions. Elefante remembers locally — with a
visible receipt for every recall and an approval card before every write.**

Short variant: **Local memory for DSH with receipts, not vibes.**

## What is now demonstrable (0.2.8)

1. **A recall you can see.** A fresh chat asks a stored-policy question without
   repeating it; DSH shows a collapsed context row with source
   `elefante-memory` and summary **“Recalled 3 local memories · evidence
   only”**. Expand it to read the bounded evidence the model received.
2. **A miss you can see.** Ask something unrelated; the row says **“No
   relevant local memory found · answered without memory.”** The user never has
   to wonder whether memory ran.
3. **A write you must approve.** Asking DSH to remember a rule opens a native
   approval card with the exact content, kind, workspace, and verification
   question. Nothing reaches the daemon until **Approve and save**. **Deny**
   writes nothing. Delegated agents cannot approve writes.
4. **A credential stop.** High-confidence secret shapes in proposed content or
   verification question are rejected before the approval card with no echo of
   the secret and no daemon request.
5. **A local boundary.** The daemon requires a private per-install bearer
   token, rejects browser Origin and non-loopback Host requests, and answers
   unauthenticated calls with 401. The plugin and stdio bridge read the token
   automatically.
6. **Concurrency doesn’t silently take memory down.** A 100-call shared-client
   burst went from 18/100 success with a daemon restart to **100/100 in each of
   three runs**, stable PID, p95 3.32–3.36 s.

## 30-second demo storyboard (screen recording, synthetic workspace only)

Use a throwaway registered demo workspace and harmless rules such as “Demo
exports use `.demo` files.” Never record real memory, tokens, or user data.

- **0–4 s — hook.** DSH chat: “Remember that demo exports must use `.demo`
  files. Use Elefante memory for this.”
- **4–10 s — approval.** The approval card appears showing the exact content
  and target workspace. Click **Approve and save**. Show the verified write
  result.
- **10–18 s — payoff.** Fresh chat: “Which extension should a demo export
  use?” without restating the rule. Answer uses `.demo`. Point at the collapsed
  **`elefante-memory` · Recalled 1 local memory · evidence only** row; expand it.
- **18–23 s — miss.** Ask “What is the capital of the Moon?” The row says
  **No relevant local memory found · answered without memory**. Memory is
  visible even when it finds nothing.
- **23–30 s — trust + CTA.** “Writes need your approval. Memory stays local.
  Install from the GitHub release.” Show the release URL.

Optional second clip: **Deny** on a proposed memory write and show that a later
fresh-session recall does not contain it. Do not imply Deny was tested on a
production memory; use the synthetic demo workspace.

## Launch assets still needed

- **New 0.2.8 screenshots** of the recall receipt, no-match receipt, and
  approval card. The committed storefront screenshots show only Plugins pages
  from 0.2.2 and predate receipts. Capture them from a throwaway profile and
  synthetic workspace.
- **One unedited 25–35 s screen recording** following the storyboard.
- **Marketplace rebuild/listing merge**: upstream PR
  [#26690](https://github.com/awesome-dsh-plugin/awesome-dsh-plugin/pull/26690)
  points the entry at 0.2.8; the public Pages build still serves 0.2.2 and no
  screenshots until merged/rebuilt.
- **npm publication** by the account owner so Discover can index the package;
  currently apt/GitHub-release installation only.
- **A short “Known limits” section** copied from the README; do not hide it
  below the fold.

## Proof you can cite

- Plugin suite **21/21**; backend auth **7/7**; concurrency **2/2**.
- Live 0.2.8 recall: native receipt `Recalled 2 local memories · evidence
  only`, random boundary, 0 tools; no-match live: 220-char status note and
  `No relevant local memory found · answered without memory`.
- Live delegated write attempt: tool called once, returned “Delegated agents
  cannot approve Elefante memory writes. Nothing was saved.”; authenticated
  recall for its canary was `no_match`, `supplied_count: 0`.
- Auth probes: `/mcp` no/wrong token 401; valid token + evil Origin/Host 403;
  valid token + loopback 200; `/events/usage` no token 401; `/health` 200.
- 100-way shared-client burst: before 18/100 + restart; after three runs
  100/100, daemon PID unchanged, health ok.
- Earlier controlled answer reuse: 6/6 complete stored-policy answers vs 0/6
  when memory unavailable. Treat as mechanism evidence, not productivity ROI.

## Do not say

- “Best plugin ever,” “AI that never forgets,” “100% private,”
  “prompt-injection proof,” “fully audited,” “enterprise secure,”
  “saves $X per task,” “works everywhere,” or “one-click in Discover.”
- “Open source” without noting BSL 1.1 source-available terms.
- “Zero setup” without the local daemon, workspace registration, and approval
  UI prerequisites.
- “Measured productivity lift” from clean task pilots: applicability 2/2 vs
  1/2; metric and safe-save both 2/2 vs 2/2 (−/null; n=2 per arm).

## Next proof to earn broader claims

1. **Independent pilot** with paired tasks, predeclared outcome measures and
   external scoring; report null results too.
2. **Prompt-injection test matrix** including poisoned memories and benign
   triggers, evaluated by an independent party; until then report semantic
   injection as open.
3. **Daemon-level approval and shell containment** design/integration so
   approval is not only a plugin-tool gate.
4. **Receipt/approval UI screenshots and walkthrough** from a clean profile.
5. **Adoption/retention data** from real users; do not convert install counts
   into ROI claims.

## Recommended launch sequence

1. Merge/rebuild the listing and publish clean 0.2.8 screenshots.
2. Publish the 30-second synthetic demo and release notes.
3. Invite a small number of DSH users to a self-serve pilot with a feedback
   form; collect failures as first-class (no-match, approval deny, token setup,
   workspace registration).
4. Publish an evidence update only after independent results; keep “receipts,
   approval, local boundary” as the honest wedge.
