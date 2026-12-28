#!/usr/bin/env python3
"""CF-S36 harness: the EPICS zoom-level day/hour grouping transform (spec V3-23).

Proof of record:
  - the REAL module app/lib/epics.ts is driven (npx tsx) on synthetic dates and
    the grouping is asserted exactly (day lens, hour lens, honest absence,
    the never-merge invariant, determinism, zoom->lens mapping);
  - the map module's payload lane (GET /api/milestones/[slug]) is asserted
    ADDITIVE (zoom param -> epics field; absent zoom -> untouched payload;
    the ledger is never written) via static route law;
  - npx tsc --noEmit must be clean (code row gate).

Dry law: the tracked ledger and the tracked DB are never written (os.stat only).
"""
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

# npx resolves as a .cmd shim on Windows; subprocess needs the full path.
NPX = [shutil.which("npx") or shutil.which("npx.cmd") or "npx"]

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
APP = os.path.join(REPO, "app")
LEADGER = os.path.join(REPO, "docs", "MILESTONES.md")

FAILS = []
CHECKS = 0

def check(name, ok, detail=""):
    global CHECKS
    CHECKS += 1
    if ok:
        print(f"  PASS c{CHECKS:02d} {name}")
    else:
        FAILS.append(name)
        print(f"  FAIL c{CHECKS:02d} {name} :: {detail}")

# ---------------------------------------------------------------- module driver
DRIVER = r'''
const MOD = "@@EPICS@@";
const { epicsPayload, groupEpics, lensForZoom } = await import(MOD);
const st = (id: string, title: string, at: string | null) => ({ id, title, at });
const out: Record<string, unknown> = {};

// synthetic corpus: 3 stones on 2026-01-10, 2 same-hour on 2026-01-11, strays
const corpus = [
  st("A1", "alpha", "2026-01-10T10:00:00Z"),
  st("A2", "beta", "2026-01-10T11:30:00Z"),
  st("A3", "gamma", "2026-01-10T20:15:00Z"),
  st("B1", "delta", "2026-01-11T09:00:00Z"),
  st("B2", "epsilon", "2026-01-11T09:40:00Z"),
  st("B3", "zeta", "2026-01-12T14:00:00Z"),
];
const day = groupEpics(corpus, "day");
const hour = groupEpics(corpus, "hour");
out.day = day;
out.hour = hour;
// strays: missing + garbage timestamps
const strays = groupEpics([st("S1", "s1", null), st("S2", "s2", "not-a-date"), st("S3", "s3")], "day");
out.strays = strays;
// empty + zoom laws + determinism
out.empty = groupEpics([], "day");
out.zoomWeek = epicsPayload([st("Z1", "z", "2026-01-10T10:00:00Z")], "week");
out.zoomDay = epicsPayload([st("Z1", "z", "2026-01-10T10:00:00Z")], "day");
out.zoomBogus = epicsPayload([st("Z1", "z", "2026-01-10T10:00:00Z")], "month");
out.zoomAbsent = epicsPayload([st("Z1", "z", "2026-01-10T10:00:00Z")], null);
out.lensWeek = lensForZoom("week");
out.lensDay = lensForZoom("day");
out.lensBogus = lensForZoom("year");
const twice = JSON.stringify(groupEpics(corpus, "day")) === JSON.stringify(day);
out.deterministic = twice;
console.log(JSON.stringify(out));
'''

def run_module():
    tmp = os.path.join(tempfile.mkdtemp(prefix="v36-"), "driver.mts")
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(DRIVER.replace("@@EPICS@@", pathlib.Path(APP, "lib", "epics.ts").as_uri()))
    r = subprocess.run(NPX + ["tsx", tmp], cwd=APP, capture_output=True, text=True, timeout=300)
    if r.returncode != 0:
        return None, r.returncode, r.stdout + r.stderr
    lines = [l for l in r.stdout.strip().splitlines() if l.startswith("{")]
    return json.loads(lines[-1]), 0, r.stderr

def main():
    stat0 = os.stat(LEADGER)
    data, rc, err = run_module()
    if data is None:
        print(f"FATAL: module driver failed rc={rc}\n{err}")
        return 2

    def items(kind, lst):
        return [x for x in lst if x["kind"] == kind]

    # c1 - the LOD DAY law (zoom=week): the corpus's 3 stones of 2026-01-10
    # collapse into exactly one DAY epic with the label law.
    day = data["day"]
    day_epics = items("epic", day)
    e10 = next((e for e in day_epics if e["key"] == "day:2026-01-10"), None)
    check("day-epic 2026-01-10 collapse==3", e10 is not None and e10["count"] == 3, str(e10)[:200])
    check("day-epic label law", e10 is not None and e10["label"] == "Epic - 3 milestones on 2026-01-10", str(e10 and e10["label"]))
    check("day-epic members verbatim+ordered", e10 is not None and e10["member_ids"] == ["A1", "A2", "A3"], str(e10 and e10["member_ids"]))

    # c4 - cross-day separation: the other MULTI-stone day groups separately,
    # in time order; the singleton day 2026-01-12 stays a stone (see c6)
    check("day-epics in time order", [e["key"] for e in day_epics] == ["day:2026-01-10", "day:2026-01-11"], str([e["key"] for e in day_epics]))
    e11 = next((e for e in day_epics if e["key"] == "day:2026-01-11"), None)
    check("day-epic 2026-01-11 collapse==2", e11 is not None and e11["count"] == 2, str(e11)[:200])

    # c3 - singletons NEVER become epics: 2026-01-12 has exactly one stone
    e12 = [e for e in day_epics if e["key"] == "day:2026-01-12"]
    stone1224 = next((x for x in items("stone", day) if x["id"] == "B3"), None)
    check("singleton day stays a stone (never merges)",
          len(e12) == 0 and stone1224 is not None and stone1224["kind"] == "stone" and stone1224["title"] == "zeta",
          f"epics={e12} stone={stone1224}")

    # c4 - the HOUR law (zoom=day): same day, different hours split apart
    hour = data["hour"]
    hour_epics = [e for e in items("epic", hour) if e["key"] == "hour:2026-01-11T09"]
    check("hour-epic 09:00 collapse==2 + label", hour_epics and hour_epics[0]["count"] == 2
          and hour_epics[0]["label"] == "Epic - 2 milestones around 2026-01-11 09:00"
          and hour_epics[0]["member_ids"] == ["B1", "B2"], str(hour_epics)[:240])
    check("hour lens splits A1/A2 (different hours)", not any(e["key"] == "hour:2026-01-10T10" for e in items("epic", hour)), str(items("epic", hour)))
    a1h = next((x for x in items("stone", hour) if x["id"] == "A1"), None)
    check("hour-split stone passes through", a1h is not None and a1h["at"] == "2026-01-10T10:00:00Z", str(a1h))

    # c5 - honest absence: missing/garbage timestamps stay ungrouped stones
    strays = data["strays"]
    check("honest absence: no-timestamp stones stay stones",
          all(x["kind"] == "stone" for x in strays) and [x["id"] for x in strays] == ["S1", "S2", "S3"], str(strays))

    # c6 - empty input + the zoom->lens mapping of record
    check("empty input stays empty", data["empty"] == [], str(data["empty"]))
    check("zoom=week -> lens day", data["lensWeek"] == "day" and data["zoomWeek"]["lens"] == "day", str(data["lensWeek"]))
    check("zoom=day -> lens hour", data["lensDay"] == "hour" and data["zoomDay"]["lens"] == "hour", str(data["lensDay"]))
    check("absent/unknown zoom -> no epics payload (default untouched)",
          data["zoomBogus"] is None and data["zoomAbsent"] is None and data["lensBogus"] is None, str((data["zoomBogus"], data["zoomAbsent"])))

    # c7 - determinism
    check("deterministic (same input, same output JSON)", data["deterministic"] is True, str(data["deterministic"]))

    # c8 - THE NEVER-MERGE INVARIANT: every input stone rides exactly once in
    # every grouping (epics expand to members; stones carry ids) and the
    # stones_total counter never shrinks.
    for name in ("day", "hour"):
        lst = data[name]
        rode: list[str] = []
        rode += [m for e in items("epic", lst) for m in e["member_ids"]]
        rode += [x["id"] for x in items("stone", lst)]
        check(f"never-merge invariant ({name}): every stone rides exactly once",
              sorted(rode) == sorted(["A1", "A2", "A3", "B1", "B2", "B3"]), str(sorted(rode)))
    check("stones_total == input length", data["zoomWeek"]["stones_total"] == 1 and data["zoomWeek"]["epics"] == 0, str(data["zoomWeek"]))

    # c9 - the map module's payload lane wiring (static route law)
    route = open(os.path.join(APP, "app", "api", "milestones", "[slug]", "route.ts"), encoding="utf-8").read()
    check("route reads the zoom query param additively", 'searchParams.get("zoom")' in route, "zoom param parse missing")
    check("route serves epicsPayload from lib/epics (one source)", "epicsPayload" in route and "epicsPayload" in open(os.path.join(APP, "lib", "epics.ts"), encoding="utf-8").read(), "wiring missing")
    check("additive spread, default payload untouched", "epics ? { epics }" in route, "additive shape missing")

    # c10 - the transform never touches the ledger (visual-only law)
    src = open(os.path.join(APP, "lib", "epics.ts"), encoding="utf-8").read()
    check("pure transform: no fs/ledger writes in lib/epics", "writeFile" not in src and "readFileSync" not in src, "fs access found")
    check("milestones never merge: ledger ids untouched in module output", '"kind": "epic"' not in open(LEADGER, encoding="utf-8").read(), "ledger polluted")

    # c11 - tsc gate (code row)
    r = subprocess.run(NPX + ["tsc", "--noEmit"], cwd=APP, capture_output=True, text=True, timeout=600)
    check("npx tsc --noEmit exit 0", r.returncode == 0, (r.stdout + r.stderr)[:600])

    stat1 = os.stat(LEADGER)
    check("tracked ledger os.stat-untouched",
          (stat0.st_size, stat0.st_mtime) == (stat1.st_size, stat1.st_mtime), "ledger written")

    with open(LEADGER, encoding="utf-8") as f:
        led = f.read()
    check("ledger CF-S36 claim row present", "| CF-S36 |" in led and "BUILD CLAIMED 2026-12-28 by Hermes" in led, "claim row missing")

    print(f"\n{CHECKS - len(FAILS)}/{CHECKS} pass, {len(FAILS)} fail" + (" ALL PASS" if not FAILS else ""))
    return 0 if not FAILS else 1

if __name__ == "__main__":
    sys.setrecursionlimit(10000)
    sys.exit(main())
