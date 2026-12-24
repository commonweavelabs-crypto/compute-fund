# AGENT-REACH PILOT 1 - lane proof + first listening pass (CF-S27 step 1)

- Row: CF-S27 OUTREACH LISTENING (ledger docs/MILESTONES.md). Claim: c70c74d (2026-12-24, Quinn, chain-runner fast resume).
- Law of this lane (the row's own words): Agent Reach is a READ capability layer - the edge is ears, not a mouth. READ-only; never posts, comments, likes or messages anyone. POSTING stays on official APIs (YouTube Data API, Meta business graph) - never ToS-violating login scraping on brand accounts.
- D5 iron law: real rows only, never backfilled. Every query below was really run; every result below was really returned. Nothing synthesized, nothing invented.

## 1. LANE PROOF (verbatim probe results, 2026-12-24)

| Lane | Status | Verbatim evidence |
|---|---|---|
| agent-reach binary | NOT INSTALLED | `agent-reach --version` -> `agent-reach: command not found` (bash). Official install path recorded, NOT taken: the official GitHub Release zip (`uv tool install .../releases/latest/download/agent-reach.zip`) or the hosted MCP at agent-reach.ai. Official README disambiguation recorded: the PyPI package `agent-reach` is a separately maintained, UNRELATED project - never pip-install it. Its Reddit/X channels are login-gated anyway, so installing it does not remove the Gui login acts below. |
| YouTube (yt-dlp) | LIVE | `yt-dlp --version` -> `2026.10.26` (C:/Python313/Scripts/yt-dlp.exe). Search probe `ytsearch5:compute costs for indie AI developers` returned 3 real videos (bavwSZmpWb8 / CQlSvr-VP98 / nfnWt7WkTUI). Meta + auto-sub extraction proven on two videos (sections 2-3). |
| Reddit | DEGRADED (HTTP 404) | `reddit.py doctor` -> `active_backend: anonymous-atom`, `anonymous_feed: HTTP 404`. Live call -> `HTTP 404 for https://www.reddit.com/r/announcements/hot.rss?limit=1`. Both probes 404 from this machine today. OAuth app-credential upgrade absent (`REDDIT_CLIENT_ID` / `REDDIT_CLIENT_SECRET` not in ~/.hermes/.env - key NAMES checked only, never values). Fix path (the skill's own documented upgrade): a free one-minute "script" app registration at reddit.com/prefs/apps + the two env values - a Gui act, not an agent act. |
| X (Twitter) | ABSENT | The xurl skill is archived (skills/.archive/xurl). agent-reach's twitter channel is experimental + login-gated per its own docs. No X lane exists on this machine today. |
| JS runtime (yt-dlp note) | WARNING, lane works | `WARNING: [youtube] No supported JavaScript runtime could be found. Only deno is enabled by default...` - search, meta and subtitles still work; "some formats may be missing" per the warning. Recorded, not fixed (out of scope). |

## 2. FIRST LISTENING PASS - real queries, real results (YouTube lane)

Queries really run via `ytsearch5` (4 queries, 20 real results, verbatim `id|title`):

Q1 `compute costs for indie AI developers`:
```
nfnWt7WkTUI|The $25/Month AI Stack Every Indie Dev Needs
bavwSZmpWb8|The Hidden Cost of Being an Indie Developer
CQlSvr-VP98|How much it costs to make an indie game
euVg4Jstj3k|Track costs and profit for your indie apps on Mac | MarginDeck 1.6 + Claude (MCP)
kSIeIR8s1nM|My strategy to survive the generative AI era as an indie developer
```
Q2 `how much does it cost to run an AI model`:
```
Y5kof8F7nJc|How Much Does an AI Agent Cost to Run? Real Numbers
ph_DeAEFmnw|How much does it actually cost to run an AI company like OpenAI or Anthropic?
2duUm8_kHWk|What Would It Cost to Run Claude Opus 5.5 Locally? ($38K–$200K+)
lBGfKYDuEn8|What Would it Cost to Run Claude Opus 5.5 Locally?
yOkf7odIW-Q|How Much Does It Actually Cost to Run AI for Your Business?
```
Q3 `funding open source AI projects`:
```
sXVbWkoCVaA|You NEED to try these open-source AI projects right now...
Y5rSSvXfL4g|5 open source tools that replaced my $320/mo AI stack...
17ngZtwwgE8|How do open source projects make money? | Travis Oliphant and Lex Fridman
CML6vfKjQss|Contributing to Open Source Can Change Your Life - Here’s How to Do It
1uCE0uoKXL8|Open Source AI In 17 Minutes
```
Q4 `GPU rental costs for hobby projects`:
```
egH5hKD913Y|I Spent $10,000 Testing AI GPU Rentals - Here's What I Learned
7ZJ_3Cn7_rY|Don't Buy a Local AI GPU Until You See What's Coming
Vdxco6XML1I|Best Budget Local Ai GPU
Hszuz46DFr8|I Ran 5x RTX 5090s on Solar for Vast.ai | Real Earnings
irRZF3KWI70|My RTX 5090 is PRINTING MONEY on Salad | $100/Month
```

Dynamic-rank record (honest): a SECOND probe of the same four queries minutes later returned a shifted top-5 set (Q1 gained exjhaHmZk8g|99% of Developers Don't Understand AI Agents!; Q4 gained JFL9Lv-wNhQ|Which GPU to Rent for Gemma 4 31B on Vast.ai (The RTX 3090 Wins) and BIpbfthsYWw|I built an $8,500 AI Computer for Profit in 2026; Q2/Q3 order swaps). Rank is NOT stable between runs - the blocks above are the FIRST probe's return; two title characters were byte-verified against the second capture (the en dash U+2013 in the Q2 Opus line, the curly apostrophe U+2019 in the Q3 Lex Fridman line - first typed as hyphen/straight, caught by the byte-diff, corrected not hidden). Step 2's wiring must capture queries WITH A TIMESTAMP and never assume a stable list.

Meta extractions (verbatim `title|channel|upload_date|duration_s|views`):
```
How Much Does an AI Agent Cost to Run? Real Numbers|Code With Stein|20261221|589|237
I Spent $10,000 Testing AI GPU Rentals - Here's What I Learned|BearMarketMiner|20251109|1419|24167
```

## 3. COMPETITIVE TRANSCRIPT EXTRACTION (egH5hKD913Y)

Auto-subs (en) downloaded: 207 KB vtt -> 22,600 chars flattened. Per-video rate limits are REAL: the same call on Y5kof8F7nJc returned `HTTP Error 429: Too Many Requests` twice (immediate + after a 45s pause) - recorded as honest absence, not retried to death.

Real quotes from the transcript (words verbatim; the `[music]` auto-caption markers stripped for readability):
- "I have spent over $10,000 in the last three months building and testing AI GPU rental rigs and various different platforms."
- "this has got a high-end GPU, a high-end CPU under there, a 7950X, and it's basically altogether about a $4,000 build" (RTX 5090 rig)
- "this is about $1,000 build" (RTX 4060 Ti rig; card ~$500, 5900X CPU, 64 GB RAM)
- "this was rented out for about $5 a day" / "it was making about $56 a day, which was absolutely fantastic" (Salad jobs; Salad is the only platform named - 20 mentions in the transcript)
- "whether or not you want to spend $4,000 just to get rented at 25 cents an hour is obviously a question you're going to have to answer yourself because it is a gamble"

## 4. FIRST-PASS READ (interpretation, labeled as such - the rows above are the facts)

1. "What does it cost to run AI/agents" is a LIVE content category: all 5 Q2 results are cost-of-run videos; the freshest is 3 days old at probe time (2026-12-21, Code With Stein, 237 views). CF's thesis ("AI made output infinite; the scarce half is provenance, trust, and care") is being asked about in the wild in nearly this exact wording.
2. The indie-dev cost pain is real and already monetized as content (Q1: hidden costs, $25/mo stack, survival strategy) - CF's demand-side audience exists and is reachable through this content shape.
3. The OSS funding question is canonical at scale (Q3: Travis Oliphant + Lex Fridman, "How do open source projects make money?") - that is the question CF answers with receipts instead of promises.
4. The SUPPLY side already exists as rental/monetization content (Q4): $10k/3-month GPU-rental testing at 24,167 views, Salad earnings, solar-powered Vast.ai rigs. The CF-S25 donated-compute donor demographic is already active in this market; the transcript's own numbers show hardware owners weighing exactly the economics CF-S25 proposes to redirect toward funded projects ($4,000 build vs "25 cents an hour... a gamble" vs "$56 a day" peaks).
5. The winning format in this niche is first-person honest cost transparency ("I Spent $10,000", "Real Numbers", "$320/mo stack") - that is CF's receipts law in video form; outreach content should carry real numbers, never promises.

## 5. HONEST ABSENCES (recorded, none invented)

- Reddit lane 404 today (both probes verbatim above). Fix = Gui: the one-minute free app registration (section 1).
- X lane absent. Fix = Gui decision: install agent-reach (official release only, never PyPI) + login with a secondary account per its own README, or skip X.
- agent-reach binary not installed (decision recorded; the native yt-dlp + reddit-reading lanes cover YouTube + Reddit without it once the Reddit credentials land).
- Per-video subtitle 429s (Y5kof8F7nJc, twice verbatim).
- No JS runtime for yt-dlp (warning verbatim in section 1).

## 6. NEXT (step 2 design, recorded not decided)

Wiring these readers into the CF-S11 search-signals report generator (scripts/llm-search-report.py - UNTOUCHED this step) is STEP 2. The design question it must answer: external listening rows are REAL demand queries but are NOT platform search_signals - the report must keep the two sources distinct and the D5 iron law (real rows only, never backfilled) governs both. Gui action items above; the Reddit fix unblocks the row's Reddit half, the agent-reach decision unblocks X.