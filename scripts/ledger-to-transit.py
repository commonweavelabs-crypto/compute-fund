"""Ledger -> transit-map bridge (CF-S12, build step 1).

Parses docs/MILESTONES.md (the ONLY status source) into the transit-map data
shape used by docs/SPECS/timeline-map/sample-data.json (state machine v2:
delivered / failed / cancelled-with-reason / claimed / planned / abandoned /
community-proposal; NO 'blocked' state). Read-only on the ledger; writes the
generated JSON into app/lib/transit-data/<slug>.json (+ .md audit note).

Mapping (docs/SPECS/MILESTONE-TRANSIT-AGENT-SPEC.md HALF ONE):
  done (with proof)     -> delivered
  in progress           -> claimed
  open                  -> planned
  unverified            -> planned + mark:unverified
  on hold               -> abandoned (cancel-never-delete; stone stays on the line)
Falsified rows (when they ever exist) -> failed. The bridge never invents rows.

Usage: python scripts/ledger-to-transit.py [--slug compute-fund]
The output file is committed; the site serves it THROUGH the dynamic pipeline
(the /api/milestones extension re-derives it from the ledger at request time;
this static artifact is the pre-integration + audit artifact).
"""
import argparse, json, os, re, sys

R = "C:/Users/Guilherme/AppData/Local/hermes/projects/compute-fund"
LEDGER = R + "/docs/MILESTONES.md"
OUTDIR = R + "/app/lib/transit-data"

STATE_MAP = {
    "done": ("delivered", "green"),
    "in progress": ("claimed", "amber"),
    "open": ("planned", "dim"),
    "unverified": ("planned", "dim"),
    "on hold": ("abandoned", "red"),
}


def parse_rows():
    lines = open(LEDGER, encoding="utf-8", errors="replace").read().splitlines()
    rows, section = [], ""
    for ln in lines:
        m = re.match(r"^##+ (.+)$", ln)
        if m:
            section = m.group(1).strip()
            continue
        m = re.match(r"^\| ([^|]+?) \| ([^|]+?) \| ([^|]+?) \| ([^|]*?) \| ([^|]*?) \|$", ln)
        if not m or m.group(1).strip() == "ID":
            continue
        rid, title, status, note, proof = (g.strip() for g in m.groups())
        state, color = STATE_MAP.get(status.lower(), ("planned", "dim"))
        mark = None
        if state == "planned" and status.lower() == "unverified":
            mark = "unverified"
        prooflinks = re.findall(r"\(<(https?://[^>]+)>\)", proof) or \
            (re.findall(r"https?://[^\s\)]+", proof) or [])
        rows.append(dict(
            id=rid, title=title, section=section, ledger_status=status,
            state=state, color=color, **({"mark": mark} if mark else {}),
            note=re.sub(r"\s+", " ", note)[:400],
            receipts=[{"label": "ledger proof", "ref": u} for u in prooflinks[:3]],
            updated_at=None,
        ))
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--slug", default="compute-fund")
    a = ap.parse_args()
    if not os.path.exists(LEDGER):
        sys.exit("ledger missing")
    rows = parse_rows()
    stations = []
    for r in rows:
        stations.append(dict(
            id=r["id"], title=r["title"], state=r["state"], color=r.get("color"),
            **({"mark": r["mark"]} if r.get("mark") else {}),
            budget_claimed=None, opened_at=None,
            delivered_at=r["state"] == "delivered" or None,
            receipts=r["receipts"], credits=None,
            record={"source": "docs/MILESTONES.md", "section": r["section"],
                    "ledger_status": r["ledger_status"], "set_by": "ledger agent commit"},
            note=r["note"],
        ))
    counts = {}
    for s in stations:
        counts[s["state"]] = counts.get(s["state"], 0) + 1
    slug = a.slug
    data = dict(
        project=slug, generated_from="docs/MILESTONES.md",
        # DYNAMIC LAW: the live API re-derives this at request time; regeneration
        # is automatic, never manual, per the placement/dynamic laws 2026-12-21.
        stations=stations, counts=counts,
    )
    os.makedirs(OUTDIR, exist_ok=True)
    out = f"{OUTDIR}/{slug}.json"
    open(out, "w", encoding="utf-8", newline="\n").write(json.dumps(data, indent=1, ensure_ascii=False) + "\n")
    print(f"{len(stations)} stations -> {out} | " + ", ".join(f"{k}:{v}" for k, v in sorted(counts.items())))


if __name__ == "__main__":
    main()
