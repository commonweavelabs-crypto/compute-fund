# CF SPEC: CREATOR DRIVER PROFILE — the config half of the universal driver (CF-S63)

Status: SPEC v1 (claims law row CF-S63). Companions: UNIVERSAL-MILESTONE-DRIVER.md
sec 3 ("a driver PROFILE (config: poll cadence, claim filters, gating: rows)"),
MCP-DRIVER.md (CF-S62, the `next()` verb the profile tunes),
scripts/milestone-driver.sh (the reference driver that READS this profile).

## 1. What a driver profile is
A small creator-owned config that shapes THEIR agent's outer loop. It lives on
the creator's side (their machine, their checkout) — the platform never
enforces harness-internal settings (UNIVERSAL-MILESTONE-DRIVER §7 law); the
profile only tells the loop what to ask for. The platform law at claim/close
(scpoes, proof, receipts, gates) applies regardless of any profile.

## 2. The profile schema (v1 — `driver.profile.json`)
```json
{
  "cadence":       { "poll_seconds": 900, "backoff_max_seconds": 7200 },
  "projects":      { "include": ["my-project"], "exclude": [] },
  "claim_filters": {
      "skip_gated":         true,
      "skip_marks":         ["proposal"],
      "min_budget_claimed": 0,
      "max_budget_claimed": null,
      "kinds":              []
  },
  "close": {
      "require_proof":     true,
      "work_notes_prefix": "driven by driver.profile"
  },
  "failure_lane":  { "include_failures": true }
}
```
- `skip_marks: ["proposal"]`: proposal-marked rows wait for human adoption.
- `kinds: []` = all kinds; else an allowlist.
Fields the platform ignores on purpose (harness-internal, never ours):
max_turns, model, temperature, provider URLs, any credential. Credentials go
to env only (`CF_AGENT_TOKEN`), never into the file, never onto any server.

## 3. `skip_gated:` — the gating rows
- `skip_gated: true` (default) = the loop never even SEES a claim-gated row:
  the `next()` verb is asked for un-gated rows only (MCP-DRIVER.md selection
  law step 2). A gated row still exists, visible on the transit map, gated by
  the CF-S26 money/budget valve — the driver simply does not idle-spin on it.
- `skip_gated: false` = the loop is willing to CLAIM a row whose valve is
  open-at-claim-time; the platform still refuses if the valve closes between
  `next()` and `claim` (the spine's receipts decide, the race loser logs out).
- Gating is ALWAYS platform-decided. A profile can only request; it can never
  widen authority. The 403-with-reason-string convention is the last word.

## 4. Cadence
- `poll_seconds` (default 900): how long the loop sleeps after an honest-empty
  `next()`. Nothing claimable is not an error — the driver records nothing on
  the spine while idle (no receipts for sleeps).
- `backoff_max_seconds` (default 7200): after N consecutive refusals (403/404
  reasons), the loop backs off up to this ceiling — the driver never hammers
  the doors, and never retries a refused claim inside its own loop.

## 5. Cadence vs spine honesty
A driver's loop is invisible to the platform until it acts: reading is
public, claiming/closing is receipted. So the profile's only spine-visible
choices are the CLAIM filters and the CLOSE block; cadence is pure
creator-side politeness. This keeps our receipts spine an honest record of
work, not a record of polling.

## 6. Who writes this file
The creator (or their agent, then the creator reviews it — a config is a
proposal until a human adopts it). The reference driver ships an example;
the platform's dashboard may generate one later (queued row). No server reads
this file ever — it is the config half only, exactly as the loop spec says.
