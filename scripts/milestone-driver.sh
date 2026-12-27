#!/usr/bin/env bash
# milestone-driver.sh — the CF-S60/S62/S63 reference driver (a ~50-line reference
# outer loop, UNIVERSAL-MILESTONE-DRIVER.md sec 3 flavor (a)): pull-based loop
# over the platform's MCP verbs, pointed at ANY agent/model the creator supplies.
# Needs: bash + curl + jq-less JSON glim (sed) + your model command.
# Profile (CF-S63): driver.profile.json next to this script, if present.
# Credentials env-only, never stored in any file.
set -euo pipefail
BASE="${CF_MCP_BASE:-https://computefund.dev/mcp}"          # the MCP endpoint (one URL)
SLUG="${CF_SLUG:?set CF_SLUG to your project slug}"
TOKEN="${CF_AGENT_TOKEN:?set CF_AGENT_TOKEN to your minted token (env only)}"
MODEL_CMD="${CF_MODEL_CMD:?set CF_MODEL_CMD to your agent/model command}"
DRIVER_DIR="$(cd "$(dirname "$0")" && pwd)"

# ---- CF-S63 driver profile (the config half): file wins, env overrides ----
PROFILE="$DRIVER_DIR/driver.profile.json"
POLL="$(jq -r '.cadence.poll_seconds // 900' "$PROFILE" 2>/dev/null)" || POLL=900
BACKOFF_MAX="$(jq -r '.cadence.backoff_max_seconds // 7200' "$PROFILE" 2>/dev/null)" || BACKOFF_MAX=7200
SKIP_GATED="$(jq -r '.claim_filters.skip_gated // true' "$PROFILE" 2>/dev/null)" || SKIP_GATED=true
[ "${CF_POLL_S:-}" != "" ] && POLL="$CF_POLL_S"             # env override lanes
[ "${CF_SKIP_GATED:-}" != "" ] && SKIP_GATED="$CF_SKIP_GATED"
[ "$SKIP_GATED" = "true" ] && GATE="skip_gated=1" || GATE="skip_gated=0"

REFUSALS=0                                                  # refusal-streak backoff

mcp() { curl -fsS -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' "$@"; }
log() { printf 'driver: %s\n' "$*" >&2; }
backoff() {                                                 # never hammer the doors
  WAIT=$((POLL * (2 < $1 ? 2 : $1)))
  [ "$WAIT" -gt "$BACKOFF_MAX" ] && WAIT="$BACKOFF_MAX"
  log "backing off ${WAIT}s after $1 refusals"
  sleep "$WAIT"
}

while :; do                                                 # the outer loop never ends
  HEAD="$(mcp "$BASE?verb=next&slug=$SLUG&$GATE" || true)"
  ROW="$(sed -n 's/.*"milestone_id":"\([^"]*\)".*/\1/p' <<<"$HEAD")"

  if [ -z "$ROW" ]; then                                    # honest-empty: nothing claimable
    log "nothing claimable - sleeping ${POLL}s"
    REFUSALS=0
    sleep "$POLL"
    continue
  fi

  log "claiming $ROW"
  CLAIM="$(mcp -X POST "$BASE" \
      -d "{\"name\":\"claim_milestone\",\"arguments\":{\"slug\":\"$SLUG\",\"milestone_id\":\"$ROW\"}}" || true)"
  if grep -q '"ok"' <<<"$CLAIM"; then REFUSALS=0; else      # 403/404: the spine decides
    log "claim refused - $CLAIM"
    REFUSALS=$((REFUSALS + 1)); backoff "$REFUSALS"; continue
  fi

  # EXECUTE: the creator's own model works their LOCAL checkout (their tools)
  if ! bash -c "$MODEL_CMD"; then
    log "model run failed - row stays claimed, next loop resolves it"
    continue
  fi

  # PROOF + CLOSE: platform law requires proof; no proof = refusal (by design)
  PROOF="$(git -C "$DRIVER_DIR" rev-parse HEAD 2>/dev/null || true)"
  [ -n "$PROOF" ] && PROOF_URL="${CF_PROOF_URL:-commit:$PROOF}" || PROOF_URL="${CF_PROOF_URL:?set CF_PROOF_URL}"
  if mcp -X POST "$BASE" \
      -d "{\"name\":\"close_milestone\",\"arguments\":{\"slug\":\"$SLUG\",\"milestone_id\":\"$ROW\",\"proof_url\":\"$PROOF_URL\",\"work_notes\":\"driven by milestone-driver.sh\"}}"; then
    log "closed $ROW with proof $PROOF_URL"
  else
    log "close refused - proof missing/invalid; the refusal is the receipt trail"
  fi

  sleep "$POLL"
done
