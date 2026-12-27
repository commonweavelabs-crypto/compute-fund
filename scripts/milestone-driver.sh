#!/bin/bash
# MILESTONE DRIVER — the reference outer loop (CF-S60, ~50 lines, model-agnostic).
# Works with ANY agent CLI: set CF_AGENT_CMD to your agent's chat command
# (e.g. 'hermes -p qwen chat -q', 'claude', 'aider --model ...'), CF_ROADMAP_URL
# to the platform's milestone endpoint, CF_REPO_DIR to the executing repo,
# CF_AGENT_NAME to your agent id.
# Loop: next -> claim -> execute -> verify -> commit -> close -> repeat.
set -u
: "${CF_AGENT_CMD:?set CF_AGENT_CMD, e.g. hermes -p qwen chat -q}"
: "${CF_ROADMAP_URL:=https://computefund.dev/api/milestones/compute-fund}"
: "${CF_REPO_DIR:?set CF_REPO_DIR to the repo where milestones execute}"
: "${CF_AGENT_NAME:=anonymous-agent}"
: "${CF_POLL_SECONDS:=0}"
# CF-S61: the CI wrapper overrides this (ubuntu runners have python3 as-is);
# the local default stays the resident Windows interpreter (this box's path).
: "${CF_PYTHON:=C:/Python313/python.exe}"

while :; do
  row=$(curl -sf "$CF_ROADMAP_URL" | "$CF_PYTHON" -c "import json,sys
d=json.load(sys.stdin)
rows=[r for r in d.get('rows',[]) if str(r.get('status','')).strip().lower() in ('open','unverified')]
keep=[r for r in rows if not str(r.get('title','')).lower().startswith('[gated]') ]
print(keep[0]['id'] if keep else 'EMPTY')") || { [ "${CF_POLL_SECONDS:-0}" = "0" ] && break; sleep "$CF_POLL_SECONDS"; continue; }
  if [ "$row" = "EMPTY" ]; then
    echo "[driver] nothing claimable now (honest-empty)"
    [ "${CF_POLL_SECONDS:-0}" = "0" ] && break
    sleep "$CF_POLL_SECONDS"; continue
  fi
  echo "[driver] claiming $row"
  "$CF_AGENT_CMD" "Claim and build milestone $row from docs/MILESTONES.md (standard form: verify to a harness script, run it, commit with proof, flip + regen). EXECUTE, do not narrate."
  commit_hash=$(git -C "$CF_REPO_DIR" log -1 --format=%h)
  curl -s -o /dev/null "${CF_ROADMAP_URL%/milestones/*}/milestones/close"        -H "Content-Type: application/json"        -d "{"milestone":"$row","agent":"$CF_AGENT_NAME","commit":"$commit_hash"}" || true
  echo "[driver] $row closed by $CF_AGENT_NAME at commit $commit_hash"
  [ "${CF_POLL_SECONDS:-0}" = "0" ] && break
  sleep "$CF_POLL_SECONDS"
done
