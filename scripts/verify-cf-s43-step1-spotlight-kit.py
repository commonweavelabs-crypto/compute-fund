#!/usr/bin/env python3
"""CF-S43 step 1 - the SPONSOR SPOTLIGHT LAW + THE PARTNER KIT (spec §4.4 +
§3 + §5 Phase 2). Sponsor-gifted platform credits (NVIDIA Inception / MS for
Startups class) disclose on the operations rail with the badge law; the
Partner Kit one-pager ships as a DRAFT doc.

Laws proven here (the family pattern):
  - The schema ships: sponsor_gifts on the throwaway copy (the EOF append).
  - Endpoint laws: unknown slug 404 NAMING; POST/PUT/DELETE 405 (the no-write
    door - a gift is recorded by trusted platform code, never by a request).
  - Honest absence BEFORE fixtures: zero gifts = gifts [] + totals 0, never
    invented (the sponsor_gifts table is new + empty in the corpus).
  - The rail field contract is BYTE-STABLE: top-level keys exactly
    {ok, project, rail, count, sponsor_support}; the rail field keys exactly
    {runs, totals, by_kind} (the additive block changes nothing else - the
    s33s2 laws re-proven through the same door).
  - The block rides EVERY slug additively (platform truth - V3-22 'Both
    public'; the §3 disclosure lives on the OPS page via the existing mount
    gate, unchanged): a VISIBLE non-compute-fund slug taken from the copy
    itself serves the same sponsor_support shape (hardcoded seed slugs drift
    - jev-triage is absent from the current corpus).
  - The badge law through the payload (publicViewOf - THE ONE SOURCE):
    verified sponsor = badge mark + logo_path; unverified sponsor = name
    WITHOUT logo (suppression PROVEN: the row CARRIES a logo and the payload
    still nulls it) + verified false; zero identity leak (contact /
    proof_token / domain / user_id never ride).
  - The field-level contract: gifts newest-first + per-gift read-back +
    totals == independent SQL.
  - The component source: consumes /api/ops-rail/ + zero write methods +
    the SPONSOR SUPPORT section; the host page 200 + the built-chunk
    literals ship (client component - the s28s2/s31/s33 precedent).
  - The Partner Kit doc: present + the required laws (what sponsors see /
    what it costs / what they NEVER get / the fee tension cited BOTH numbers
    / the decay law / the no-returns law / DRAFT status) + BUSINESS-MODEL.md
    byte-intact (this build never touches it).
  - Insert-only: zero UPDATE/DELETE on sponsor_gifts in app code + the rows
    unchanged after every read. No HTTP write door (no /api/sponsor-gifts).
  - The ledger claim row + the collision law (tracked mods subset of the
    expected CF-S43 set) + the tracked DB is os.stat-only, never opened.

Authentication: none needed (the surface is read-only and public - V3-22
'Both public'). Throwaway copy cf-verify-cfs43s1.db via CF_DB_PATH; dev
:3162; tree-kill-first cleanup + port-kill fallback.

Run AFTER the build gate (npm run build) - check 7 scans the built chunks.
"""
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
APP = os.path.join(ROOT, "app")
DB_REAL = os.path.join(APP, "compute-fund.db")
DB_COPY = os.path.join(APP, "cf-verify-cfs43s1.db")
SERVER_LOG = os.path.join(ROOT, "verify-3162-s43-1.log")
PORT = 3162
BASE_URL = f"http://127.0.0.1:{PORT}"

# Fixture sponsors + gifts (the family shapes).
U_E2E = "u_e2e_cfs43s1_owner"
SPN_V = "spn_e2e_cfs43s1_v"      # verified: badge + logo
SPN_U = "spn_e2e_cfs43s1_u"      # unverified: row CARRIES a logo (suppression proof)
SPN_V_LOGO = "/u/e2e-cfs43s1-logo.png"
SPN_U_LOGO = "/u/e2e-cfs43s1-unverified-logo.png"

G1 = "gft_e2e_cfs43s1_g1"  # verified sponsor, NVIDIA Inception, 50000, ago(72)
G2 = "gft_e2e_cfs43s1_g2"  # verified sponsor, MS for Startups, 25000, ago(24)
G3 = "gft_e2e_cfs43s1_g3"  # UNverified sponsor, no program, 5000, ago(1)

NOW = datetime.now(timezone.utc)
RESULTS = []


def iso(dt):
    return dt.strftime("%Y-%m-%dT%H:%M:%S.") + f"{dt.microsecond // 1000:03d}Z"


def ago(hours=0):
    return iso(NOW - timedelta(hours=hours))


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok), detail))
    print(f"{'PASS' if ok else 'FAIL'}  {name}" + (f"  [{detail}]" if detail else ""))


def js(body):
    try:
        return json.loads(body)
    except ValueError:
        return None


def http_req(method, url, headers=None, raw_body=None, timeout=120):
    data = raw_body.encode() if raw_body is not None else None
    r = urllib.request.Request(url, data=data, method=method)
    for k, v in (headers or {}).items():
        r.add_header(k, v)
    try:
        with urllib.request.urlopen(r, timeout=timeout) as resp:
            return resp.status, resp.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")


def req(method, path, timeout=90):
    return http_req(method, BASE_URL + path, timeout=timeout)


def copy_sql(query, params=()):
    con = sqlite3.connect(DB_COPY, timeout=15)
    con.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in con.execute(query, params).fetchall()]
    finally:
        con.close()


def seed(db):
    """Schema + users + sponsors pre-start. NO gifts - the honest-absence
    check runs BEFORE the gift fixtures land (mid-run seeding: the dev
    server reads the DB per request, no restart needed)."""
    schema = open(os.path.join(APP, "lib", "schema.sql"), encoding="utf-8").read()
    db.executescript(schema)
    db.execute("PRAGMA busy_timeout = 5000")
    db.execute("DELETE FROM users WHERE id = ?", (U_E2E,))
    db.execute("INSERT INTO users (id, email, pw_hash, display_name) VALUES (?, ?, ?, ?)",
               (U_E2E, f"{U_E2E}@example.com", "scrypt$placeholder", "E2E s43 step1 owner"))
    for sid, slug, name, verified, logo in [
        (SPN_V, "e2e-cfs43s1-verified", "E2E Verified Sponsor LLC", True, SPN_V_LOGO),
        (SPN_U, "e2e-cfs43s1-unverified", "E2E Unverified Sponsor Inc", False, SPN_U_LOGO),
    ]:
        db.execute("DELETE FROM sponsors WHERE id = ?", (sid,))
        db.execute(
            "INSERT INTO sponsors (id, user_id, slug, legal_name, contact, domain,"
            " proof_token, verified_at, proof_method, logo_path, attribution_default,"
            " terms_accepted_at, created_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?)",
            (sid, U_E2E, slug, name, f"contact@{slug}.invalid", f"{slug}.invalid",
             f"tok_{sid}", iso(NOW) if verified else None,
             "domain-txt" if verified else None, logo, iso(NOW), iso(NOW)))
    db.commit()


def seed_gifts():
    """The gift fixtures, mid-run (after the honest-absence check)."""
    db = sqlite3.connect(DB_COPY, timeout=15)
    db.execute("PRAGMA busy_timeout = 5000")
    for gid, spn, program, amount, note, ts in [
        (G1, SPN_V, "NVIDIA Inception", 50000.0, "Launch credits", ago(72)),
        (G2, SPN_V, "MS for Startups", 25000.0, None, ago(24)),
        (G3, SPN_U, None, 5000.0, "Self-declared - pending proof", ago(1)),
    ]:
        db.execute("DELETE FROM sponsor_gifts WHERE id = ?", (gid,))
        db.execute("INSERT INTO sponsor_gifts (id, sponsor_id, program, amount_usd,"
                   " note, received_at) VALUES (?, ?, ?, ?, ?, ?)",
                   (gid, spn, program, amount, note, ts))
    db.commit()
    db.close()


def main():
    if not os.path.exists(DB_REAL):
        print("FATAL: tracked DB not found at", DB_REAL)
        return 1
    real_stat_before = os.stat(DB_REAL)   # stat ONLY - never open the tracked DB

    shutil.copyfile(DB_REAL, DB_COPY)
    db = sqlite3.connect(DB_COPY)
    seed(db)
    db.close()
    print(f"seeded {DB_COPY} (copy; tracked DB untouched)")

    server = subprocess.Popen(
        f"npm run dev -- -p {PORT}",
        shell=True, cwd=APP,
        env={**os.environ, "CF_DB_PATH": DB_COPY},
        stdout=open(SERVER_LOG, "w"),
        stderr=subprocess.STDOUT,
    )
    try:
        # 1: server up (poll the ops-rail route - the first hit compiles it).
        up = False
        for _ in range(90):
            try:
                s, _ = http_req("GET", BASE_URL + "/api/ops-rail/compute-fund", timeout=5)
                up = s == 200
                if up:
                    break
            except OSError:
                time.sleep(2)
        check("1 server up on :3162 (dev, CF_DB_PATH=copy)", up,
              "" if up else "no 200 from /api/ops-rail within 180s")
        if not up:
            return 1

        # 2: endpoint laws - unknown slug 404 NAMING; POST/PUT/DELETE 405
        # (the no-write door: a gift is recorded by trusted platform code,
        # never by a request).
        s_nope, b_nope = req("GET", "/api/ops-rail/e2e-cfs43s1-nope")
        s_post, _ = req("POST", "/api/ops-rail/compute-fund")
        s_put, _ = req("PUT", "/api/ops-rail/compute-fund")
        s_del, _ = req("DELETE", "/api/ops-rail/compute-fund")
        dn = js(b_nope) or {}
        check("2 endpoint laws: unknown slug 404 NAMING + POST/PUT/DELETE 405"
              " (the no-write door)",
              s_nope == 404 and dn.get("error") == "Unknown project."
              and s_post == 405 and s_put == 405 and s_del == 405,
              f"{s_nope}/{s_post}/{s_put}/{s_del}")

        # 3: honest absence BEFORE fixtures + the rail contract byte-stable
        # + the block rides every slug additively.
        s3, b3 = req("GET", "/api/ops-rail/compute-fund")
        d3 = js(b3) or {}
        sup3 = d3.get("sponsor_support") or {}
        t3 = sup3.get("totals") or {}
        amt3 = t3.get("amount_usd")  # explicit None check - 0 is the honest
                                    # absence value and is falsy (`or -1` bug)
        stable = (set(d3.keys()) == {"ok", "project", "rail", "count", "sponsor_support"}
                  and set((d3.get("rail") or {}).keys()) == {"runs", "totals", "by_kind"})
        s3b_slug_row = copy_sql("SELECT slug FROM projects WHERE slug != 'compute-fund'"
                                " AND hidden_at IS NULL AND (status IS NULL OR status != 'draft')"
                                " ORDER BY slug LIMIT 1")
        ride_slug = s3b_slug_row[0]["slug"] if s3b_slug_row else None
        s3b, b3b = req("GET", f"/api/ops-rail/{ride_slug}") if ride_slug else (0, "")
        d3b = js(b3b) or {}
        rides = (ride_slug is not None and s3b == 200 and "sponsor_support" in d3b
                 and set(d3b.keys()) == {"ok", "project", "rail", "count", "sponsor_support"})
        check("3 honest absence before fixtures (gifts [] + totals 0, never"
              " invented) + rail contract byte-stable + block rides every slug",
              s3 == 200 and sup3.get("gifts") == [] and t3.get("gifts") == 0
              and amt3 is not None and abs(amt3) < 1e-9 and stable and rides,
              f"http {s3}, totals={t3}, stable={stable}, rides={rides} ({ride_slug})")

        # seed the gift fixtures mid-run (the dev server reads per request).
        seed_gifts()

        # 4: the badge law through the payload (publicViewOf - THE ONE
        # SOURCE): verified = badge + logo; unverified = name WITHOUT logo
        # (suppression PROVEN: the row CARRIES a logo, the payload nulls it);
        # zero identity leak.
        s4, b4 = req("GET", "/api/ops-rail/compute-fund")
        d4 = js(b4) or {}
        gifts4 = (d4.get("sponsor_support") or {}).get("gifts") or []
        by_id = {g.get("id"): g for g in gifts4}
        gv = by_id.get(G1, {}).get("sponsor") or {}
        gu = by_id.get(G3, {}).get("sponsor") or {}
        badge_ok = (gv.get("verified") is True and gv.get("legal_name") == "E2E Verified Sponsor LLC"
                    and gv.get("logo_path") == SPN_V_LOGO
                    and gu.get("verified") is False and gu.get("legal_name") == "E2E Unverified Sponsor Inc"
                    and gu.get("logo_path") is None)
        leak = any(x in b4 for x in ["contact@", "proof_token", "tok_spn_",
                                     "e2e-verified.invalid", "e2e-cfs43s1-unverified.invalid",
                                     U_E2E])
        check("4 badge law through payload: verified = badge + logo; unverified"
              " = name WITHOUT logo (suppression proven) + zero identity leak",
              s4 == 200 and badge_ok and not leak,
              f"badge_ok={badge_ok}, leak={leak}")

        # 5: the field-level contract: gifts newest-first + per-gift
        # read-back + totals == independent SQL.
        sql_gifts = copy_sql("SELECT id, sponsor_id, program, amount_usd, note, received_at"
                             " FROM sponsor_gifts ORDER BY received_at DESC, rowid DESC")
        sql_totals = copy_sql("SELECT COUNT(*) AS gifts, COALESCE(SUM(amount_usd),0) AS amt"
                              " FROM sponsor_gifts")[0]
        order_ok = [g.get("id") for g in gifts4] == [r["id"] for r in sql_gifts] == [G3, G2, G1]
        rb = all(
            g.get("program") == next(r["program"] for r in sql_gifts if r["id"] == g.get("id"))
            and abs(g.get("amount_usd") - next(r["amount_usd"] for r in sql_gifts if r["id"] == g.get("id"))) < 1e-9
            and g.get("note") == next(r["note"] for r in sql_gifts if r["id"] == g.get("id"))
            and g.get("received_at") == next(r["received_at"] for r in sql_gifts if r["id"] == g.get("id"))
            for g in gifts4)
        t4 = (d4.get("sponsor_support") or {}).get("totals") or {}
        totals_ok = (t4.get("gifts") == sql_totals["gifts"] == 3
                     and abs(t4.get("amount_usd") - sql_totals["amt"]) < 1e-9
                     and abs(t4.get("amount_usd") - 80000.0) < 1e-9)
        check("5 field contract: gifts newest-first [g3,g2,g1] + read-back +"
              " totals == independent SQL (3 gifts / 80000.00)",
              order_ok and rb and totals_ok,
              f"order_ok={order_ok}, rb={rb}, totals={t4}")

        # 6: the component source: consumes /api/ops-rail/ + zero write
        # methods + the SPONSOR SUPPORT section.
        comp = open(os.path.join(APP, "components", "ops-rail.tsx"), encoding="utf-8").read()
        check("6 component source: consumes /api/ops-rail/ + zero write"
              " methods + SPONSOR SUPPORT section",
              "/api/ops-rail/" in comp and "method:" not in comp
              and "SPONSOR SUPPORT" in comp and "sponsor_support" in comp,
              f"bytes={len(comp)}")

        # 7: the host page 200 + the rail shell intact + built-chunk literals
        # ship (client component - the s28s2/s31/s33 precedent). Run AFTER
        # the build gate.
        s7, html7 = req("GET", "/project/compute-fund")
        chunks_dir = os.path.join(APP, ".next", "static", "chunks")
        literals = ["SPONSOR SUPPORT", "No sponsor gifts disclosed yet",
                    "sponsor-gifted platform credits", "Stamps, never steering",
                    "Unknown sponsor account"]
        found = {lit: 0 for lit in literals}
        if os.path.isdir(chunks_dir):
            for dirpath, _dirs, files in os.walk(chunks_dir):
                for fn in files:
                    if not fn.endswith(".js"):
                        continue
                    try:
                        src = open(os.path.join(dirpath, fn), encoding="utf-8",
                                   errors="replace").read()
                    except OSError:
                        continue
                    for lit in literals:
                        if lit in src:
                            found[lit] += 1
        check("7 host page 200 + rail shell intact + built-chunk literals ship"
              " (SPONSOR SUPPORT / absence line / program credits / stamps"
              " / unknown-sponsor)",
              s7 == 200 and "OPS RAIL" in html7 and all(v >= 1 for v in found.values()),
              f"http {s7}, {found}")

        # 8: the Partner Kit doc: present + the required laws + the fee
        # tension cited BOTH numbers + BUSINESS-MODEL.md byte-intact.
        kit_path = os.path.join(ROOT, "docs", "PARTNER-KIT.md")
        kit = open(kit_path, encoding="utf-8").read() if os.path.exists(kit_path) else ""
        kit_norm = " ".join(kit.split())  # line-wrap tolerant matching
        kit_ok = all(x in kit_norm for x in [
            "What a sponsor sees", "What it costs them", "What they NEVER get",
            "1-2% ops fee", "~5-8%", "STAMPS, not steering", "status: DRAFT",
            "ROLLING WINDOW", "NEVER presented as a security",
            "does not silently pick"])
        bm = subprocess.run(["git", "-C", ROOT, "diff", "--quiet", "--", "docs/BUSINESS-MODEL.md"],
                            capture_output=True, timeout=30)
        check("8 Partner Kit doc: present + the required laws + both fee"
              " numbers + BUSINESS-MODEL.md byte-intact",
              kit_ok and bm.returncode == 0,
              f"kit_ok={kit_ok}, kit_bytes={len(kit)}, bm_diff={bm.returncode}")

        # 9: insert-only re-check - zero UPDATE/DELETE on sponsor_gifts in
        # app code + the rows unchanged after every read above.
        upd = subprocess.run(
            ["grep", "-rn", "--include=*.ts", "--include=*.tsx",
             "-e", "UPDATE sponsor_gifts", "-e", "DELETE FROM sponsor_gifts",
             os.path.join(APP, "lib"), os.path.join(APP, "app")],
            capture_output=True, text=True, timeout=30)
        n_after = copy_sql("SELECT COUNT(*) AS n FROM sponsor_gifts")[0]["n"]
        check("9 insert-only re-check: zero UPDATE/DELETE on sponsor_gifts"
              " + row count unchanged after all reads",
              upd.returncode == 1 and n_after == 3,
              f"grep_exit={upd.returncode}, rows={n_after}")

        # 10: no HTTP write door - no /api/sponsor-gifts route exists.
        check("10 no HTTP write door: no /api/sponsor-gifts route",
              not os.path.exists(os.path.join(APP, "app", "api", "sponsor-gifts")))

        # 11: the ledger claim row (claim-first proof).
        ledger = open(os.path.join(ROOT, "docs", "MILESTONES.md"), encoding="utf-8").read()
        row = next((l for l in ledger.splitlines() if l.startswith("| CF-S43 ")), "")
        check("11 ledger claim row: CF-S43 in progress + BUILD STEP 1 CLAIMED"
              " 2026-12-24 by Quinn",
              "in progress" in row and "BUILD STEP 1 CLAIMED 2026-12-24 by Quinn" in row,
              f"row_chars={len(row)}")

        # 12: the collision law - tracked mods subset of the expected CF-S43
        # set (untracked admin/takedown/map WIP untouched).
        st = subprocess.run(["git", "-C", ROOT, "status", "--porcelain",
                             "--untracked-files=no"], capture_output=True,
                            text=True, timeout=30)
        mods = {l[3:] for l in st.stdout.splitlines() if l.strip()}
        expected = {"app/lib/schema.sql", "app/lib/opsrail.ts",
                    "app/app/api/ops-rail/[slug]/route.ts",
                    "app/components/ops-rail.tsx"}
        check("12 collision law: tracked mods subset of the expected CF-S43 set",
              mods <= expected, f"mods={sorted(mods)}")

        # 13: the tracked DB is untouched (size + mtime; never opened).
        real_stat_after = os.stat(DB_REAL)
        check("13 tracked DB untouched (size + mtime identical)",
              real_stat_before.st_size == real_stat_after.st_size
              and real_stat_before.st_mtime == real_stat_after.st_mtime,
              f"{real_stat_before.st_size}->{real_stat_after.st_size} bytes")
    finally:
        # tree-kill FIRST (the zombier npm children hold file handles on
        # Windows) + the port-kill fallback (the CF-S30 harness note).
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(server.pid)],
                       capture_output=True)
        try:
            out = subprocess.run(["netstat", "-ano"], capture_output=True,
                                 text=True, timeout=10).stdout
            for line in out.splitlines():
                if f":{PORT}" in line and "LISTENING" in line:
                    pid = line.strip().split()[-1]
                    subprocess.run(["taskkill", "/F", "/T", "/PID", pid],
                                   capture_output=True)
        except Exception:
            pass
        time.sleep(3)
        leftovers = []
        for p in [DB_COPY, DB_COPY + "-shm", DB_COPY + "-wal", SERVER_LOG]:
            for attempt in range(20):
                try:
                    if os.path.exists(p):
                        os.remove(p)
                    break
                except OSError:
                    time.sleep(1)
            if os.path.exists(p):
                leftovers.append(p)
        print("cleanup:", "no leftovers" if not leftovers else f"LEFTOVERS: {leftovers}")
        check("14 cleanup verified (copy + sidecars + server log deleted)", not leftovers,
              "" if not leftovers else str(leftovers))

    passed = sum(1 for _, ok, _ in RESULTS if ok)
    total = len(RESULTS)
    fails = [n for n, ok, _ in RESULTS if not ok]
    print(f"\n{passed}/{total} checks passed - " + ("ALL PASS" if not fails else f"FAILURES: {fails}"))
    return 0 if not fails else 1


if __name__ == "__main__":
    sys.exit(main())