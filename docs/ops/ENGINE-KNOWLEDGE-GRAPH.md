# ENGINE KNOWLEDGE GRAPH (CF-S54, live 2026-12-27)

Tool: graphify (MIT, 165K stars) - agent-facing queryable graph of the engine.
Built: graphify-out/graph.json - 3,056 nodes (code + SQL + docs), 19s build, CPU-only.
SELF-UPDATE: scripts/graphify-regen step wired into the regen pipeline - after every
ledger/maker run, `graphify update <repo> --no-cluster` re-indexes changed files and
the graph stays current. (v2: `graphify watch` as a long-running watcher if wanted.)

## WHAT IT DOES FOR ME (the coordinator + any agent)
Instead of scanning files to answer "how does X connect to Y" (expensive, lossy),
I ask the graph:
- `path "app/lib/db.ts" "app/lib/engine-map.ts"` -> the exact connection chain, hops labeled.
- `explain "X"` -> what a node is + its neighbors, plain words.
- `section "file#heading"` -> pull exactly one doc section instead of the whole file.
EFFECT: faster navigation, fewer tokens burned re-reading, fewer wrong assumptions -
the graph is the agent's structural memory; SMC (CF-S47) is the human-facing memory.

## REGEN HOOK (wired)
make-milestones.py regen -> resolve-verify-states.py -> graphify update --no-cluster.
Verified: graph refreshed 12/26 (3056 nodes; no-drift check clean).

## MACHINES (Tailscale, checked 12/26)
- desktop-shn3hmj = THIS box (Windows, 100.91.132.24) - the workhorse.
- Guilherme's MacBook Air (M1) = ONLINE INTERMITTENTLY (was online 2 min prior; last-seen 2m).
  Path ready: tailscale + portable toolchains - model candidate: Loyal 6GB (6GB GGUF,
  Apache-2.0, 467K DLs) fits 8-12GB RAM; M1 unified memory fine via llama.cpp/vision-capable fork.
- SECOND WINDOWS BOX: NOT CONNECTED to Tailnet (only 2 peers). Needs Tailscale install
  to join; then same recipe as the Mac.


## CAVEATS (trust law, 12/26)
- TRUST: AST-extracted connections = strongest (confidence EXTRACTED shown per hop).
  Runtime behavior NOT visible (dynamic routing, reflection, string-built imports
  don't appear). Cross-check dynamic-suspect findings before acting.
- STALENESS: a snapshot, not live - hook re-indexes after regens; between regens a
  just-edited file is invisible. Rule: regen before deep architecture work.
- NO QUALITY SIGNAL: the graph sees structure, not style - slop detection stays a
  separate pass (antislop family). Never treat graph presence as code quality.
- RULE ADOPTED: graph-first navigation (path/explain/section before file scans) -
  recorded in the codebase-visualization workflow; regen-before-deep-work attached.
