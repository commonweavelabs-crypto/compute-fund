# AGENT-REACH WIRING DESIGN - external listening rows into the CF-S11 report (CF-S27 step 2)

- Row: CF-S27 OUTREACH LISTENING (ledger docs/MILESTONES.md). Claim: 03a9288 (2026-12-24, Quinn, chain-runner fast resume).
- Step 1 artifact: docs/ops/AGENT-REACH-PILOT-1.md (lane proof + first listening pass + the byte lesson).
- Law of this lane (the row's own words): Agent Reach is a READ capability layer - the edge is ears, not a mouth. READ-only; never posts, comments, likes or messages anyone. POSTING stays on official APIs (YouTube Data API, Meta business graph) - never ToS-violating login scraping on brand accounts.
- This step is the DESIGN (design lane, offline): NO app code, NO server, NO DB writes. The CF-S11 generator scripts/llm-search-report.py is UNTOUCHED (proven by git - harness check). The production capture tool + the generator wiring = STEP 3, named in section 9, NOT built today.

## 0. The question this design answers

The pilot's open question (AGENT-REACH-PILOT-1.md section 6): external listening rows are REAL demand queries but are NOT platform search_signals. How do they wire into the CF-S11 search-signals report without corrupting either source?

The answer, in one paragraph: external captures live in their own timestamped JSONL files, never in the platform database; the report consumes them ONLY through a separate, source-labeled section that never counts toward the publishing gate; the D5 iron law (real rows only, never backfilled) governs both sources identically; and every capture carries the timestamp that makes rank drift readable as evidence instead of error.

## 1. The two sources (the source-distinction law)

| | Platform search signals | External listening rows |
|---|---|---|
| What they are | Real searches typed by visitors ON the platform (the D5.3 engine, CF-S01) | Real demand queries our agent runs on public lanes (YouTube today; Reddit/X when they land) |
| Where they live | The `search_queries` table (anonymous: query + result count only) | `docs/ops/listening/<YYYY-MM-DD>-<lane>.jsonl` capture files |
| Who consumes them | scripts/llm-search-report.py (the CF-S11 report) | The report's demand-listening section (step 3) + the CF-S37 creator/outreach research lane |
| Publish gate | The ONLY source that counts (40+ real rows over 7+ distinct days) | NEVER counts toward the gate |

The four laws:

1. The platform table NEVER receives external rows. Injecting an agent-run probe into `search_queries` would fabricate platform demand - a D5 violation, not a wiring shortcut. The two stores are separate by construction.
2. The report publishing gate counts PLATFORM rows ONLY. A month with 1,000 external captures and 0 platform searches is still a DRAFT. External volume never lifts the gate.
3. Every external row is labeled by source lane + capture timestamp wherever it is rendered or consumed. A reader must always be able to tell "a visitor searched this on our platform" from "our agent asked YouTube this at time T". No unlabeled mixing, ever.
4. The D5 iron law governs BOTH sources identically: real rows only, never backfilled, never synthesized. A missed capture window stays missed - nothing is retro-filled to make a report look complete.

## 2. Capture format (the timestamp capture law)

From the step-1 byte lesson (AGENT-REACH-PILOT-1.md section 2): rank is NOT stable between runs, and retyped titles lose bytes (the en dash U+2013 / curly apostrophe U+2019 deaths). The capture format answers both:

- One JSONL file per capture run: `docs/ops/listening/<YYYY-MM-DD>-<lane>.jsonl` (the sample of this step: 2026-12-24-youtube.jsonl).
- One line per query. Fields: `captured_at` (ISO-8601 UTC, Z suffix - the moment the probe ran, not when the file was written), `lane` (youtube/reddit/x), `tool` (the verbatim tool version string), `query` (the exact string run), `status` (ok|error), `results` ([{id, title}] verbatim, in returned order) or `error` (the verbatim error text).
- TIMESTAMP CAPTURE LAW: every capture carries `captured_at`; two captures of the same query are two evidence rows at two times - a shifted top-5 between them is DEMAND EVIDENCE (the ranking moved), never an error to reconcile. Step-1's dynamic-rank record is the precedent; section 7 of this doc adds a second, larger drift sample.
- TRANSCRIPTION LAW: the capture file is written by the probe DIRECTLY from the lane output (the probe parses `id|title` lines and serializes; nobody retypes a title from a display). Retype-from-display is where bytes die.
- HONEST ABSENCE: a failed query (429, network, lane down) is recorded as `status: "error"` with the verbatim error text - never retried to death, never dropped silently (the step-1 Y5kof8F7nJc 429 precedent).
- The schema is LANE-AGNOSTIC: when Reddit or X lands, its captures are new `<lane>.jsonl` files under the same schema. No schema change, no code change to the format.

## 3. Report wiring (the consumption contract - step 3 implements, nothing changes today)

- The CF-S11 generator (scripts/llm-search-report.py) stays byte-identical this step (the harness proves it by git). The wiring step adds, without touching the platform-rows code path:
  - A separate report section titled distinctly from the platform sections - e.g. "External demand listening (NOT platform search signals)" - placed after them, its header naming the source distinction in the section itself (law 3, at render time).
  - Input: the capture JSONL files whose `captured_at` falls in the report month's window. The platform rows keep their own window code path; the two never merge into one counter.
  - External metrics (all facts, verbatim): distinct queries captured, captures per lane, result ids per query (11-char ids, the permalink key), the top result titles as returned. Interpretation stays OUT of the facts table - the step-1 section-4 precedent: a labeled "first-pass read" section may follow, explicitly marked interpretation.
  - The DRAFT stamp law is unchanged: zero platform rows = DRAFT regardless of external volume (law 2).
- The capture home (`docs/ops/listening/`) is committed to the repo: captures are data of record, reviewable in git like every other artifact of this lane.

## 4. Second consumer: creator/outreach research (the CF-S37 lane)

The same captures feed the row's second pilot consumer - "creator/outreach research (find devs paying for compute, extract YT transcripts for competitive content)". Rules for that lane:

- Research artifacts (target lists, transcript extractions) cite the capture timestamps they rest on - a target list is a snapshot of a timestamped capture, never of a re-probed "current" list (law: rank drift is evidence).
- The CF-S37 target-list build ("Agent Reach reads of mod-showcase channels", CF-S37 row) consumes the captures through this same format when its queries run.
- POSTING stays on official APIs (the row's law). This lane is ears: reading public results and transcripts is in scope; contacting, posting, commenting from any brand account is not - that path waits for the official API rows.

## 5. Lane status + honest absence (as of 2026-12-24)

| Lane | Status | Verbatim evidence |
|---|---|---|
| YouTube | LIVE | yt-dlp 2026.10.26 at C:/Python313/Scripts/yt-dlp.exe; this step's capture: 4 queries, 5/5/5/5 real results (section 7) |
| Reddit | DEGRADED | anonymous Atom feed HTTP 404 on BOTH step-1 probes (doctor + live sub); OAuth app credentials absent; fix = Gui one-minute free script-app registration (section 6) |
| X | ABSENT | xurl skill archived; agent-reach twitter experimental + login-gated per its own docs; decision = Gui (section 6) |
| agent-reach binary | NOT INSTALLED | `command not found` (step-1 verbatim); official GitHub-release install path recorded, NOT taken (the PyPI same-name package is an UNRELATED project - never pip-install) |

The dead lanes are named absences, not silent holes: the design and the format carry them, and no capture file exists for a lane that cannot run today.

## 6. Gui action items (recorded, not agent acts)

1. Reddit: the one-minute free "script" app registration at reddit.com/prefs/apps + the two env values (REDDIT_CLIENT_ID / REDDIT_CLIENT_SECRET - the skill's documented upgrade path). Until then the Reddit lane stays DEGRADED and its absence is recorded in every capture run.
2. X: install agent-reach (official GitHub release ONLY - never the PyPI same-name package) + login with a secondary account per its README, or skip X. Until then the X lane stays ABSENT.

## 7. Sample capture (this step - real rows, real timestamps)

The 4 step-1 demand queries (unchanged set - continuity) re-run on the LIVE YouTube lane, 2026-12-24. Probe: one call per query, verbatim command shape:

```
yt-dlp --flat-playlist --print "%(id)s|%(title)s" "ytsearch5:<query>"
```

(yt-dlp 2026.10.26; the probe script parsed the `id|title` lines and serialized the JSONL directly - the transcription law; the probe itself is scratch, the production tool is step 3.)

Capture: docs/ops/listening/2026-12-24-youtube.jsonl - 4 lines, 20 results (5 per query), all status ok, `captured_at` 2026-12-24T06:06:50Z .. 06:06:55Z, tool 2026.10.26.

DYNAMIC-RANK EVIDENCE (this capture vs the step-1 first probe, both real - the comparison is the point):

- Q4 `GPU rental costs for hobby projects`: IDENTICAL top-5 to step-1 (egH5hKD913Y / 7ZJ_3Cn7_rY / Vdxco6XML1I / Hszuz46DFr8 / irRZF3KWI70) - the supply-side category is stable at the top.
- Q1 `compute costs for indie AI developers`: 4 of 5 repeat; exjhaHmZk8g ("99% of Developers Don't Understand AI Agents!") IN, kSIeIR8s1nM OUT - the same shift step-1's second probe first recorded.
- Q2 `how much does it cost to run an AI model`: substantially shifted - only lBGfKYDuEn8 repeats; the new top-5 is dominated by local-run-cost questions (Claude Opus 5 / GPT-6 Astra / Claude Fable 5.2 locally; memory-size tiers).
- Q3 `funding open source AI projects`: 0 of 5 repeat - the new set is money-monetization content (repo-investigation, $753k/3mo agent folder, open-source hedge fund, TradingAgents test, "kill AI slop, go viral, make money").

Reading (labeled interpretation, per the step-1 precedent - the rows above are the facts): the cost-of-run category (Q2) rotates fast but keeps its shape (run-cost questions dominate); the funding question (Q3) has drifted from "how does OSS make money" (step-1: Oliphant/Fridman) toward money-making-content formats - the demand is there but the supply side keeps repackaging it, which is exactly the gap the receipts law answers. Rank drift of this size is why law 1 (timestamp on every capture) exists: a single undated list would read these shifts as noise.

## 8. What this step does NOT do (honest scope)

- No change to scripts/llm-search-report.py (git-proven by the harness; the generator wiring is step 3).
- No production capture tool (named in section 9; this step's probe is scratch - the capture FILE is the artifact).
- No app code, no server, no DB writes (the tracked DB is os.stat-only in the harness).
- No posting anywhere (the row's law; ears, not a mouth).
- No Reddit/X capture (the lanes are absent until Gui acts - section 6).
- No query-set invention: the 4 queries are step-1's real set, re-run unchanged. Extending the set = a later step decision, recorded then.

## 9. Next (named, not claimed today)

- STEP 3 (this row, later claim): the production capture tool (a scripts/ probe family writing the section-2 schema, one lane module at a time) + the generator wiring per sections 2-3 (the separate report section, the window filter on `captured_at`, the facts/interpretation split) + an e2e harness on a throwaway copy.
- The claim-first queue after this row: CF-S41 (VERIFIED SPONSOR ACCOUNTS, open, owner agent pool, blocker CF-S24 DONE) is the next open candidate recorded at claim time - the in-progress row takes precedence per the resume law.