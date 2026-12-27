#!/usr/bin/env python3
"""CF-S44 step 1 - THE ADMIN DOC LIBRARY (spec of record:
docs/SPECS/ADMIN-DOC-LIBRARY-SPEC.md).

Laws proven here (the family pattern):
  - The CF-S15 ONE gate (app/lib/admin.ts via requireAdmin): anon AND
    signed-in non-admin BOTH get notFound() on /admin/docs and on the view
    route - the spec zero-footprint law ('not a login tease').
  - The INDEXING law: X-Robots-Tag: noindex, nofollow on /admin/docs*
    (app/proxy.ts, scoped to the doc-library routes ONLY).
  - The EXCLUSION LAW: DENY-BY-LIST (founder-watchlist, token-distribution)
    + DENY-BY-PREFIX (everything under ops/ except PUBLIC-OFFICIAL names)
    + DENY-BY-NAME (secret/credential/key/token/password) - absent from the
    LISTING and refused at the VIEW route (an excluded file's opaque id 404s).
  - The OPAQUE-ID law: ids are sha256-16 of the relpath; NO raw file paths
    ever leave the server (raw filename as id = 404; traversal = 404).
  - The category law: the 7 spec categories render with real titles
    (first heading or filename stem), computed from the source files in
    this harness - never hardcoded.
  - The search-index law: titles + headings ride the in-memory index
    (client-side filter per the spec).
  - docs/ is READ-ONLY (file count + max mtime identical before/after).
  - The tracked DB is os.stat-only, never opened.
  - Collision law + ledger claim row + cleanup.

The harness MIRRORS the exclusion + id logic independently (the e2e point:
an independent implementation catches divergence from the TypeScript ONE
SOURCE). Scenario: A = the real corpus copy (dev :3164). Throwaway copy via
CF_DB_PATH; tree-kill-first cleanup + port-kill fallback.
Run AFTER the build gate (npm run build + npx tsc --noEmit).
"""
import hashlib
import hmac
import os
import re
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
DOCS = os.path.join(ROOT, "docs")
DB_REAL = os.path.join(APP, "compute-fund.db")
DB_COPY = os.path.join(APP, "cf-verify-cfs44.db")
LOGDIR = os.environ.get("TMPDIR") or ROOT
LOG_A = os.path.join(LOGDIR, "verify-3164-s44.log")
LEDGER = os.path.join(ROOT, "docs", "MILESTONES.md")
PORT_A = 3164
BASE_A = f"http://127.0.0.1:{PORT_A}"
SECRET = "***"

U_ADMIN = "u_e2e_cfs44_admin"
U_USER = "u_e2e_cfs44_user"

DENY_LIST = {"founder-watchlist.md", "token-distribution.md"}
DENY_NAME = re.compile(r"(secret|credential|key|token|password)", re.I)
HEAD_LINE = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")
ID_RE = re.compile(r"/admin/docs/view/([0-9a-f]{16})")

NOW = datetime.now(timezone.utc)
RESULTS = []


def iso(dt):
    return dt.strftime("%Y-%m-%dT%H:%M:%S.") + f"{dt.microsecond // 1000:03d}Z"


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok), detail))
    print(f"{'PASS' if ok else 'FAIL'}  {name}" + (f"  [{detail}]" if detail else ""))


def http_req(method, url, cookie=None, timeout=120):
    r = urllib.request.Request(url, method=method)
    if cookie:
        r.add_header("Cookie", cookie)
    try:
        with urllib.request.urlopen(r, timeout=timeout) as resp:
            return resp.status, resp.read().decode("utf-8", "replace"), {k.lower(): v for k, v in resp.headers.items()}
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace"), {k.lower(): v for k, v in e.headers.items()}


def cookie_for(user_id):
    expiry = int((datetime.now(timezone.utc) + timedelta(days=1)).timestamp() * 1000)
    payload = f"{user_id}.{expiry}"
    sig = hmac.new(SECRET.encode(), payload.encode(), hashlib.sha256).hexdigest()
    return f"cf_session={payload}.{sig}"


# ---- the independent mirror of the exclusion + id laws ----

def py_excluded(rel):
    base = rel.split("/")[-1]
    if base.lower() in DENY_LIST:
        return True
    if DENY_NAME.search(base):
        return True
    if base.startswith("."):
        return True
    if base.lower().endswith(".log"):
        return True
    if rel.startswith("ops/") and "public-official" not in base.lower():
        return True
    return False


def py_scan():
    """Independent scan: rel -> (id, title, headings). Mirrors doc-library.ts."""
    rels = []
    for dirpath, _dirnames, filenames in os.walk(DOCS):
        for fn in filenames:
            if fn.lower().endswith(".md"):
                rel = os.path.relpath(os.path.join(dirpath, fn), DOCS).replace(os.sep, "/")
                rels.append(rel)
    rels.sort()
    out = {}
    for rel in rels:
        if py_excluded(rel):
            continue
        rid = hashlib.sha256(rel.lower().encode("utf-8")).hexdigest()[:16]
        try:
            text = open(os.path.join(DOCS, *rel.split("/")), encoding="utf-8").read()
        except OSError:
            continue
        headings, in_fence = [], False
        for line in text.replace("\r\n", "\n").split("\n"):
            if line.strip().startswith("```"):
                in_fence = not in_fence
                continue
            if in_fence:
                continue
            m = HEAD_LINE.match(line)
            if m:
                headings.append(m.group(2))
        title = headings[0] if headings else rel.split("/")[-1][:-3]
        out[rid] = (rel, title, headings)
    return out


def docs_baseline():
    count, max_mtime = 0, 0.0
    for dirpath, _dirnames, filenames in os.walk(DOCS):
        for fn in filenames:
            p = os.path.join(dirpath, fn)
            count += 1
            try:
                max_mtime = max(max_mtime, os.stat(p).st_mtime)
            except OSError:
                pass
    return count, max_mtime


def esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def seed_a(db):
    db.execute("DELETE FROM users WHERE id IN (?, ?)", (U_ADMIN, U_USER))
    db.execute("INSERT INTO users (id, email, pw_hash, display_name, role) VALUES (?, ?, ?, ?, 'admin')",
               (U_ADMIN, f"{U_ADMIN}@example.com", "scrypt$placeholder", "E2E s44 admin"))
    db.execute("INSERT INTO users (id, email, pw_hash, display_name) VALUES (?, ?, ?, ?)",
               (U_USER, f"{U_USER}@example.com", "scrypt$placeholder", "E2E s44 user"))
    db.commit()


def start_server(port, db_path, log):
    env = {**os.environ, "CF_DB_PATH": db_path, "CF_AUTH_SECRET": SECRET}
    # @next/env law: an EMPTY STRING blocks a .env file value (the s41
    # precedent - demo mode, no real stripe key in a test run).
    env["STRIPE_SECRET_KEY"] = ""
    return subprocess.Popen(
        f"npm run dev -- -p {port}",
        shell=True, cwd=APP, env=env,
        stdout=open(log, "w"), stderr=subprocess.STDOUT,
    )


def kill_server(server, port):
    subprocess.run(["taskkill", "/F", "/T", "/PID", str(server.pid)], capture_output=True)
    try:
        out = subprocess.run(["netstat", "-ano"], capture_output=True, text=True, timeout=10).stdout
        for line in out.splitlines():
            if f":{port} " in line and "LISTENING" in line:
                pid = line.strip().split()[-1]
                subprocess.run(["taskkill", "/F", "/T", "/PID", pid], capture_output=True)
    except Exception:
        pass


def wait_up(base, timeout_s=240):
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        try:
            s, _, _ = http_req("GET", base + "/", timeout=5)
            if s == 200:
                return True
        except OSError:
            pass
        time.sleep(2)
    return False


def main():
    if not os.path.exists(DB_REAL):
        print("FATAL: tracked DB not found at", DB_REAL)
        return 1
    real_stat_before = os.stat(DB_REAL)   # stat ONLY - never open the tracked DB
    base_count, base_mtime = docs_baseline()
    scan = py_scan()

    out = subprocess.run(["netstat", "-ano"], capture_output=True, text=True, timeout=10).stdout
    busy = [p for p in (PORT_A,)
            if any(f":{p} " in ln and "LISTENING" in ln for ln in out.splitlines())]
    if busy:
        print(f"FATAL: port {PORT_A} busy")
        return 1

    shutil.copyfile(DB_REAL, DB_COPY)
    con = sqlite3.connect(DB_COPY, timeout=15)
    try:
        seed_a(con)
    finally:
        con.close()

    server = start_server(PORT_A, DB_COPY, LOG_A)
    try:
        if not wait_up(BASE_A):
            print("FATAL: server did not come up; log tail:")
            print(open(LOG_A, encoding="utf-8", errors="replace").read()[-2000:])
            return 1

        CK_ADMIN = cookie_for(U_ADMIN)
        CK_USER = cookie_for(U_USER)

        # --- 1. baselines
        check("1 baselines recorded", base_count > 0 and real_stat_before.st_size > 0,
              f"docs files={base_count}, db={real_stat_before.st_size}@{int(real_stat_before.st_mtime)}")

        # --- 2/3. anon + non-admin listing: 404 zero footprint
        sample_titles = [scan[rid][1] for rid in list(scan)[:4]]
        s, body, _ = http_req("GET", BASE_A + "/admin/docs")
        leak = [t for t in sample_titles if esc(t) in body or t in body]
        check("2 anon listing 404 + zero footprint", s == 404 and not leak, f"status={s} leak={leak}")
        s, body, _ = http_req("GET", BASE_A + "/admin/docs", cookie=CK_USER)
        leak = [t for t in sample_titles if esc(t) in body or t in body]
        check("3 non-admin listing 404 + zero footprint", s == 404 and not leak, f"status={s} leak={leak}")

        # --- 4/5. admin listing: 200 + the noindex header
        s, body, hdr = http_req("GET", BASE_A + "/admin/docs", cookie=CK_ADMIN)
        check("4 admin listing 200", s == 200, f"status={s}")
        check("5 noindex header on listing", hdr.get("x-robots-tag", "") == "noindex, nofollow",
              f"x-robots-tag={hdr.get('x-robots-tag')!r}")

        # --- 6. the 7 spec category headers
        cats = ["Laws &amp; Specs", "Operations", "Rules &amp; Mechanisms", "Roadmap &amp; Ledger",
                "Creative", "Reports", "Reference"]
        missing = [c for c in cats if c not in body]
        check("6 all 7 category headers present", s == 200 and not missing, f"missing={missing}")

        # --- 7. id-set equality: served HTML == the independent scan
        served_ids = set(ID_RE.findall(body))
        check("7 id-set equality (served == independent scan)", served_ids == set(scan),
              f"served={len(served_ids)} scan={len(scan)} served-only={sorted(served_ids - set(scan))[:3]} "
              f"scan-only={sorted(set(scan) - served_ids)[:3]}")

        # --- 8. the exclusion law at the listing level
        excluded_ids = {rid: rel for rid, (rel, _t, _h) in scan.items()}  # sanity: scan excludes
        deny_rels = ["founder-watchlist.md", "token-distribution.md", "ops/POSITIONING-ACTIONS.md",
                     "ops/STRATEGY-AUDIT-2026-12-24.md"]
        deny_ids = {hashlib.sha256(r.lower().encode()).hexdigest()[:16] for r in deny_rels}
        check("8 excluded ids absent from listing", not (deny_ids & served_ids),
              f"deny_ids_in_html={sorted(deny_ids & served_ids)}")

        # --- 9. real titles present (computed from the source files)
        title_rels = ["milestones.md", "roadmap.md", "mission.md", "specs/mcp-spec-compute-fund.md"]
        titles = []
        for r in title_rels:
            rid = hashlib.sha256(r.encode()).hexdigest()[:16]
            titles.append(scan[rid][1])
        miss = [t for t in titles if esc(t) not in body and t not in body]
        check("9 real titles present (4 computed)", s == 200 and not miss, f"missing={miss}")

        # --- 10. the search index rides (a MILESTONES.md heading, not a title)
        ms_id = hashlib.sha256(b"milestones.md").hexdigest()[:16]
        ms_headings = scan[ms_id][2]
        probe = next((h for h in ms_headings if h != scan[ms_id][1] and len(h) > 8), None)
        check("10 search index carries headings", probe is not None and (probe in body or esc(probe) in body),
              f"probe={probe!r}")

        # --- 11. view happy path: 200 + noindex + h1 + body
        s, body, hdr = http_req("GET", BASE_A + f"/admin/docs/view/{ms_id}", cookie=CK_ADMIN)
        ms_title = scan[ms_id][1]
        body_probe = "reads this file before choosing work"
        check("11 view happy path (200 + noindex + h1 + body)",
              s == 200 and hdr.get("x-robots-tag", "") == "noindex, nofollow"
              and f"<h1>{esc(ms_title)}</h1>" in body and body_probe in body,
              f"status={s} robots={hdr.get('x-robots-tag')!r}")

        # --- 12. unknown id 404
        s, _, _ = http_req("GET", BASE_A + "/admin/docs/view/0000000000000000", cookie=CK_ADMIN)
        check("12 unknown id 404", s == 404, f"status={s}")

        # --- 13. excluded-file ids refused AT THE ROUTE (not just the list)
        refused = []
        for r in deny_rels:
            rid = hashlib.sha256(r.lower().encode()).hexdigest()[:16]
            s, _, _ = http_req("GET", BASE_A + f"/admin/docs/view/{rid}", cookie=CK_ADMIN)
            if s != 404:
                refused.append((r, s))
        check("13 excluded ids refused at the view route", not refused, f"refused={refused}")

        # --- 14. raw filename as id 404 (ids are opaque hex)
        s, _, _ = http_req("GET", BASE_A + "/admin/docs/view/FOUNDER-WATCHLIST", cookie=CK_ADMIN)
        check("14 raw filename as id 404", s == 404, f"status={s}")

        # --- 15. traversal attempt refused, no content
        s, body, _ = http_req("GET", BASE_A + "/admin/docs/view/..%2F..%2Fdocs%2FMILESTONES.md", cookie=CK_ADMIN)
        check("15 traversal attempt refused + no content", s == 404 and esc(ms_title) not in body,
              f"status={s}")

        # --- 16. anon + non-admin view 404 zero footprint
        s1, b1, _ = http_req("GET", BASE_A + f"/admin/docs/view/{ms_id}")
        s2, b2, _ = http_req("GET", BASE_A + f"/admin/docs/view/{ms_id}", cookie=CK_USER)
        leak = (esc(ms_title) in b1 or ms_title in b1) or (esc(ms_title) in b2 or ms_title in b2)
        check("16 anon + non-admin view 404 zero footprint", s1 == 404 and s2 == 404 and not leak,
              f"anon={s1} user={s2} leak={leak}")

        # --- 17. docs/ READ-ONLY
        after_count, after_mtime = docs_baseline()
        check("17 docs/ read-only (count + max mtime identical)",
              after_count == base_count and after_mtime == base_mtime,
              f"before={base_count}/{base_mtime} after={after_count}/{after_mtime}")

        # --- 18. tracked DB stat-only + ledger claim row + collision law
        real_stat_after = os.stat(DB_REAL)
        db_ok = (real_stat_after.st_size == real_stat_before.st_size
                 and real_stat_after.st_mtime == real_stat_before.st_mtime)
        ledger_row = [ln for ln in open(LEDGER, encoding="utf-8").read().splitlines()
                      if ln.startswith("| CF-S44 ")]
        ledger_ok = len(ledger_row) == 1 and "BUILD STEP 1 CLAIMED" in ledger_row[0]
        porcelain = subprocess.run(["git", "status", "--porcelain", "-uall"], cwd=ROOT,
                                   capture_output=True, text=True).stdout.splitlines()
        allowed = {
            "app/lib/doc-library.ts", "app/proxy.ts",
            "app/app/admin/docs/page.tsx", "app/app/admin/docs/doc-library-view.tsx",
            "app/app/admin/docs/view/[id]/page.tsx", "scripts/verify-cf-s44-doc-library.py",
            "app/public/engine/manifest.json", "docs/MILESTONES.md", "scripts/make-milestones.py",
            # the harness's OWN throwaway artifacts (present mid-run; check 19
            # proves they are gone after cleanup):
            "app/cf-verify-cfs44.db", "app/cf-verify-cfs44.db-shm", "app/cf-verify-cfs44.db-wal",
        }
        mods = {ln[3:].strip() for ln in porcelain if ln.strip()}
        stray = mods - allowed
        check("18 tracked DB untouched + ledger claim row + collision law",
              db_ok and ledger_ok and not stray,
              f"db={db_ok} ledger={ledger_ok} stray={sorted(stray)}")
    finally:
        kill_server(server, PORT_A)
        time.sleep(1)
        # SQLite WAL/SHM sidecars ride the copy - all three go (the CF-S23
        # handle lesson's sibling: the sidecar files outlive os.remove of the
        # main copy when the tree-kill races the connection close).
        for suffix in ("", "-shm", "-wal"):
            for _attempt in range(3):
                try:
                    os.remove(DB_COPY + suffix)
                    break
                except OSError:
                    time.sleep(1)

    leftover = any(os.path.exists(DB_COPY + s) for s in ("", "-shm", "-wal"))
    port_free = not any(f":{PORT_A} " in ln and "LISTENING" in ln
                        for ln in subprocess.run(["netstat", "-ano"], capture_output=True, text=True,
                                                 timeout=10).stdout.splitlines())
    check("19 cleanup verified (copy + sidecars gone, port free)", not leftover and port_free,
          f"leftover={leftover} port_free={port_free}")

    passed = sum(1 for _n, ok, _d in RESULTS if ok)
    total = len(RESULTS)
    print(f"\n{passed}/{total} passed")
    if passed != total:
        for n, ok, d in RESULTS:
            if not ok:
                print(f"  FAILED: {n}  [{d}]")
    return 0 if passed == total else 1


if __name__ == "__main__":
    sys.exit(main())