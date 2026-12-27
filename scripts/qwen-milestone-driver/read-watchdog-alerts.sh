#!/bin/bash
# WATCHDOG ALERT READER (script-only cron: empty stdout = silent delivery).
# Moves any new alert files into consumed/ and prints them -> delivered to origin chat.
D="C:/Users/Guilherme/vox_work/qwen4/watchdog-ALERTS"
DONE="$D/consumed"
mkdir -p "$DONE"
out=""
for f in "$D"/alert-*.txt; do
  [ -f "$f" ] || continue
  content=$(cat "$f")
  mv "$f" "$DONE/"
  case "$content" in
    *QWEN_IDLE_WARM_RESUMED*) : ;; # log-only; never chat
    *HANDOFF*|*QWEN_STALL*|*QWEN_SPIN*|*QWEN_RESUME_SPAWN_DIED*) out+="$content"$'\n' ;;
    *) : ;;
  esac
done
[ -n "$out" ] && printf "WATCHDOG ALERT:\n%s" "$out"
# exit 0 always; empty stdout = silent
exit 0
