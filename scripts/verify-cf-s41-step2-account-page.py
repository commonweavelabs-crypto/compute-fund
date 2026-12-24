#!/usr/bin/env python3
"""CF-S41 step 2 - THE ACCOUNT PAGE (/account/sponsors).

The page is a PURE CONSUMER of the step-1 doors (the modular law: never a
second implementation). This harness proves:
  1. the page route serves (200) on a dev server over a throwaway copy;
  2. the PRODUCTION BUILD chunks carry the page literals (the CF-S35
     step-2 card-surface precedent - the literals ship);
  3. the sign-in gate laws through the page's own fetch paths (anon 401s);
  4. register -> proof_token shown once (32-hex) + verify_hint names the
     domain + TXT (the minted-panel data);
  5. the 400 family NAMING itself (the page surfaces every rule verbatim);
  6. mine: holder sees OWN rows only + proof_token holder-visible (the
     list data);
  7. the verify door: already-verified 409 NAMING / non-holder 403 NAMING /
     unknown 404 / the DNS honest-error NAMING TXT (verbatim surfacing);
  8. the attribution toggle: 0<->1 with read-back + non-holder 403 (the
     revocable-for-FUTURE-events law; the money-lane proof stays with the
     step-1 harness - this step is the page);
  9. the logo /u/ law NAMING (the page's upload-then-PATCH path);
  10. the tracked DB os.stat-only, never opened;
  11. the collision law (tracked mods == the expected file set minus the
      known coordinator-lane WIP, which is observed and reported, not touched);
  12. the ledger claim row.

Scenario: A = the real corpus copy + fixtures (dev :3159). Throwaway copy via
CF_DB_PATH; tree-kill-first cleanup + port-kill fallback. Run AFTER the build
gate (npm run build) - the literal scan reads the production chunks.
"""
import hashlib
import hmac
import json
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
DB_REAL = os.path.join(APP, "compute-fund.db")
DB_COPY = os.path.join(APP, "cf-verify-cfs41s2.db")
LEDGER = os.path.join(ROOT, "docs", "MILESTONES.md")
LOG_A = os.path.join(ROOT, "verify-3159-s41s2.log")
PORT_A = 3159
BASE_A = f"http://127.0.0.1:{PORT_A}"
SECRET = "***"

# Fixtures (the step-1 family shapes).
U_HOLDER = "u_e2e_cfs41s2_h"        # the sponsor account holder
U_STRANGE = "u_e2e_cfs41s2_s"       # a stranger (non-holder laws)
S_VER_HOLDER = "spn_e2e_cfs41s2_v"  # verified, holder U_HOLDER (409 lane)
S_VER_STRANGE = "spn_e2e_cfs41s2_sv"  # verified, holder U_STRANGE (403 lane)
S_VER_HOLDER_SLUG = "e2e-cfs41s2-verified"
S_VER_STRANGE_SLUG = "e2e-cfs41s2-stranger"

# The page literals that must ship in the production chunks (the
# CF-S35 step-2 card-surface precedent). ASCII-stable substrings of the
# page source (em-dash text scanned by its ASCII part).
PAGE_LITERALS = [
    "Sponsor accounts",
    "REGISTER",
    "VERIFY DOMAIN",
    "attribute my funding by default",
    "store it now",
    "No sponsor accounts yet",
    "governs FUTURE events",
    "never render a badge or logo",
    "Not signed in.",
]

NOW = datetime.now(timezone.utc)
RESULTS = []


def iso(dt):
    return dt.strftime("%Y-%m-%dT%H:%M:%S.") + f"{dt.microsecond // 1000:03d}Z"


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok), detail))
    print(f"{'PASS' if ok else 'FAIL'}  {name}" + (f"  [{detail}]" if detail else ""))


def js(body):
    try:
        return json.loads(body)
    except ValueError:
        return None


def http_req(method, url, body=None, cookie=None, timeout=120):
    data = json.dumps(body).encode() if body is not None else None
    r = urllib.request.Request(url, data=data, method=method)
    if data is not None:
        r.add_header("Content-Type", "application/json")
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


CK_HOLDER = None   # set in main
CK_STRANGE = None


def copy_sql(query, params=()):
    con = sqlite3.connect(DB_COPY, timeout=15)
    con.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in con.execute(query, params).fetchall()]
    finally:
        con.close()


def seed_a(db):
    """Real corpus + fixtures: two users + two verified sponsor rows
    (holder-owned for the 409 lane, stranger-owned for the 403 lane)."""
    schema = open(os.path.join(APP, "lib", "schema.sql"), encoding="utf-8").read()
    db.executescript(schema)
    db.execute("PRAGMA busy_timeout = 5000")
    for uid, name in [(U_HOLDER, "E2E s41s2 holder"), (U_STRANGE, "E2E s41s2 stranger")]:
        db.execute("DELETE FROM users WHERE id = ?", (uid,))
        db.execute("INSERT INTO users (id, email, pw_hash, display_name) VALUES (?, ?, ?, ?)",
                   (uid, f"{uid}@example.com", "scrypt$placeholder", name))
    created = iso(NOW - timedelta(days=2))
    verified = iso(NOW - timedelta(days=1))
    sponsors = [
        (S_VER_HOLDER, U_HOLDER, S_VER_HOLDER_SLUG, "E2E CFS41S2 Verified Holder", "vh@example.com",
         "vh-e2e.example", "tok000000000000000000000000s201", verified, "domain-txt", "/u/e2e-logo.png", 1),
        (S_VER_STRANGE, U_STRANGE, S_VER_STRANGE_SLUG, "E2E CFS41S2 Verified Stranger", "vs@example.com",
         "vs-e2e.example", "tok000000000000000000000000s202", verified, "domain-txt", None, 0),
    ]
    for (sid, uid, slug, legal, contact, domain, token, v_at, p_method, logo, a_def) in sponsors:
        db.execute("DELETE FROM sponsors WHERE id = ?", (sid,))
        db.execute(
            "INSERT INTO sponsors (id, user_id, slug, legal_name, contact, domain, proof_token,"
            " verified_at, proof_method, logo_path, attribution_default, terms_accepted_at, created_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (sid, uid, slug, legal, contact, domain, token, v_at, p_method, logo, a_def, created, created))
    db.commit()


def start_server(port, db_path, log):
    env = {**os.environ, "CF_DB_PATH": db_path, "CF_AUTH_SECRET": SECRET}
    # Deterministic demo mode (the step-1 @next/env law): the app dir may
    # carry an .env with a real STRIPE_SECRET_KEY; an EMPTY STRING in the
    # initial process env blocks the file value.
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
            if f":{port}" in line and "LISTENING" in line:
                pid = line.strip().split()[-1]
                subprocess.run(["taskkill", "/F", "/T", "/PID", pid], capture_output=True)
    except Exception:
        pass


def wait_up(base, timeout_s=240):
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        try:
            s, _, _ = http_req("GET", base + f"/api/sponsors/{S_VER_HOLDER_SLUG}", timeout=5)
            if s == 200:
                return True
        except OSError:
            time.sleep(2)
    return False


def main():
    global CK_HOLDER, CK_STRANGE
    if not os.path.exists(DB_REAL):
        print("FATAL: tracked DB not found at", DB_REAL)
        return 1
    real_stat_before = os.stat(DB_REAL)   # stat ONLY - never open the tracked DB

    out = subprocess.run(["netstat", "-ano"], capture_output=True, text=True, timeout=10).stdout
    busy = [p for p in (PORT_A,)
            if any(f":{p} " in ln and "LISTENING" in ln for ln in out.splitlines())]
    if busy:
        print(f"FATAL: ports already LISTENING: {busy}")
        return 1

    CK_HOLDER = cookie_for(U_HOLDER)
    CK_STRANGE = cookie_for(U_STRANGE)

    shutil.copyfile(DB_REAL, DB_COPY)
    db = sqlite3.connect(DB_COPY)
    seed_a(db)
    db.close()
    print(f"seeded {DB_COPY} (corpus + fixtures; tracked DB untouched)")

    server_a = start_server(PORT_A, DB_COPY, LOG_A)
    try:
        up = wait_up(BASE_A)
        check(f"1 server A up on :{PORT_A} (dev, CF_DB_PATH=corpus+fixtures copy)", up,
              "" if up else "no 200 from /api/sponsors within 240s")
        if not up:
            return 1

        # -- 2: the page route serves ----------------------------------------
        s_page, b_page, _ = http_req("GET", BASE_A + "/account/sponsors")
        check("2 the page route serves: GET /account/sponsors 200 (the shell)",
              s_page == 200 and len(b_page) > 0, f"http {s_page}, {len(b_page)} bytes")

        # -- 3: the production build chunks carry the page literals ----------
        chunks_dir = os.path.join(APP, ".next", "static", "chunks")
        blob = ""
        n_chunks = 0
        for dirpath, dirnames, filenames in os.walk(chunks_dir):
            for fn in filenames:
                if fn.endswith(".js"):
                    n_chunks += 1
                    blob += open(os.path.join(dirpath, fn), encoding="utf-8", errors="replace").read()
        missing = [lit for lit in PAGE_LITERALS if lit not in blob]
        check("3 built chunks carry the page literals (the CF-S35 step-2 precedent)",
              not missing and n_chunks > 0, f"{n_chunks} chunks scanned, missing={missing}")

        # -- 4: the sign-in gate laws (the page's own fetch paths) -----------
        s1, b1, _ = http_req("POST", BASE_A + "/api/sponsors",
                             {"legal_name": "Anon Co", "contact": "a@b.com", "domain": "anon.com", "terms_accepted": True})
        s2, _, _ = http_req("GET", BASE_A + "/api/sponsors")
        s3, _, _ = http_req("POST", BASE_A + "/api/sponsors/verify", {"slug": S_VER_HOLDER_SLUG})
        gate_ok = (s1 == 401 and "Sign in" in b1 and s2 == 401 and s3 == 401)
        check("4 sign-in gate: anon register 401 / anon mine 401 / anon verify 401",
              gate_ok, f"{s1}/{s2}/{s3}")

        # -- 5: register -> the minted-panel data (the page's register()) ----
        s, b, _ = http_req("POST", BASE_A + "/api/sponsors",
                           {"legal_name": "E2E CFS41S2 Reg One", "contact": "reg@example.com",
                            "domain": "reg-one-s41s2.example", "terms_accepted": True},
                           cookie=CK_HOLDER)
        d = js(b) or {}
        sp = d.get("sponsor") or {}
        token = d.get("proof_token") or ""
        hint = d.get("verify_hint") or ""
        reg_ok = (s == 200 and sp.get("verified") is False
                  and re.fullmatch(r"[0-9a-f]{32}", token)
                  and "reg-one-s41s2.example" in hint and "TXT" in hint and sp.get("slug"))
        REG_SLUG = sp.get("slug") or ""
        check("5 register (the page's form): 200 UNVERIFIED + proof_token 32-hex + verify_hint names the domain + TXT",
              reg_ok, f"http {s}, verified={sp.get('verified')}, token_hex={bool(re.fullmatch(r'[0-9a-f]{32}', token))}")

        # -- 6: the 400 family NAMING itself (surfaced verbatim on the page) --
        def reg400(body):
            s_x, b_x, _ = http_req("POST", BASE_A + "/api/sponsors", body, cookie=CK_HOLDER)
            return s_x, (js(b_x) or {}).get("error", "")

        s_x, e_x = reg400({"contact": "a@b.com", "domain": "x.com", "terms_accepted": True})
        fam1 = s_x == 400 and "Legal name" in e_x
        s_x, e_x = reg400({"legal_name": "Ok Name", "domain": "x.com", "terms_accepted": True})
        fam2 = s_x == 400 and "contact" in e_x.lower()
        s_x, e_x = reg400({"legal_name": "Ok Name", "contact": "a@b.com", "domain": "not a domain", "terms_accepted": True})
        fam3 = s_x == 400 and "Domain" in e_x
        s_x, e_x = reg400({"legal_name": "Ok Name", "contact": "a@b.com", "domain": "x.com"})
        fam4 = s_x == 400 and "Terms" in e_x
        check("6 registration 400 family: each rule NAMING itself (the page surfaces every one verbatim)",
              fam1 and fam2 and fam3 and fam4, f"{fam1}/{fam2}/{fam3}/{fam4}")

        # -- 7: mine (the page's list data) ----------------------------------
        s, b, _ = http_req("GET", BASE_A + "/api/sponsors", cookie=CK_HOLDER)
        mine = (js(b) or {}).get("sponsors") or []
        mine_slugs = {r["slug"] for r in mine}
        mine_ok = (s == 200 and REG_SLUG in mine_slugs
                   and S_VER_HOLDER_SLUG in mine_slugs
                   and S_VER_STRANGE_SLUG not in mine_slugs
                   and all(r.get("proof_token") for r in mine))
        check("7 mine: holder sees OWN rows only (the registered row + the seeded holder row; the stranger row absent) + proof_token holder-visible",
              mine_ok, f"http {s}, slugs={sorted(mine_slugs)}")

        # -- 8: the verify door laws ------------------------------------------
        s, b, _ = http_req("POST", BASE_A + "/api/sponsors/verify", {"slug": S_VER_HOLDER_SLUG}, cookie=CK_HOLDER)
        v_done = s == 409 and "Already verified" in (js(b) or {}).get("error", "")
        s, b, _ = http_req("POST", BASE_A + "/api/sponsors/verify", {"slug": S_VER_HOLDER_SLUG}, cookie=CK_STRANGE)
        v_holder = s == 403 and "holder" in (js(b) or {}).get("error", "").lower()
        s, _, _ = http_req("POST", BASE_A + "/api/sponsors/verify", {"slug": "e2e-cfs41s2-nope"}, cookie=CK_HOLDER)
        v_unknown = s == 404
        check("8 verify door: already-verified 409 NAMING / non-holder 403 NAMING / unknown 404",
              v_done and v_holder and v_unknown, f"{v_done}/{v_holder}/{v_unknown}")

        # -- 9: the DNS honest-error lane (the page surfaces it verbatim) -----
        s, b, _ = http_req("POST", BASE_A + "/api/sponsors",
                           {"legal_name": "E2E CFS41S2 Dns Bad", "contact": "dnsbad@example.com",
                            "domain": "e2e-cfs41s2-nonexistent-xyz.invalid", "terms_accepted": True},
                           cookie=CK_HOLDER)
        bad_slug = (js(b) or {}).get("sponsor", {}).get("slug") or ""
        s2, b2, _ = http_req("POST", BASE_A + "/api/sponsors/verify", {"slug": bad_slug}, cookie=CK_HOLDER, timeout=150)
        dns_ok = s2 == 400 and "TXT" in (js(b2) or {}).get("error", "")
        check("9 verify DNS honest error: unresolvable domain = 400 NAMING the TXT rule (verbatim surfacing, never a silent pass)",
              dns_ok, f"http {s2}: {(js(b2) or {}).get('error', '')[:70]!r}")

        # -- 10: the attribution toggle (the page's toggleAttribution) --------
        s, b, _ = http_req("PATCH", BASE_A + "/api/sponsors",
                           {"slug": REG_SLUG, "attribution_default": 1}, cookie=CK_HOLDER)
        t1 = s == 200 and (js(b) or {}).get("sponsor", {}).get("attribution_default") == 1
        s, b, _ = http_req("PATCH", BASE_A + "/api/sponsors",
                           {"slug": REG_SLUG, "attribution_default": 0}, cookie=CK_HOLDER)
        t2 = s == 200 and (js(b) or {}).get("sponsor", {}).get("attribution_default") == 0
        s, b, _ = http_req("PATCH", BASE_A + "/api/sponsors",
                           {"slug": S_VER_HOLDER_SLUG, "attribution_default": 0}, cookie=CK_STRANGE)
        t3 = s == 403 and "Not your" in (js(b) or {}).get("error", "")
        check("10 attribution toggle: 0->1 + 1->0 with read-back + non-holder 403 NAMING (the revocable-for-FUTURE-events law; the money-lane proof stays with the step-1 harness)",
              t1 and t2 and t3, f"{t1}/{t2}/{t3}")

        # -- 11: the logo /u/ law (the page's upload-then-PATCH path) ---------
        s, b, _ = http_req("PATCH", BASE_A + "/api/sponsors",
                           {"slug": REG_SLUG, "logo_path": "/elsewhere/x.png"}, cookie=CK_HOLDER)
        l_bad = s == 400 and "/u/" in (js(b) or {}).get("error", "")
        s, b, _ = http_req("PATCH", BASE_A + "/api/sponsors",
                           {"slug": REG_SLUG, "logo_path": "/u/e2e-logo.png"}, cookie=CK_HOLDER)
        l_ok = s == 200 and (js(b) or {}).get("sponsor", {}).get("logo_path") == "/u/e2e-logo.png"
        check("11 logo law: non-/u/ path 400 NAMING the /api/upload rail; a valid /u/ path lands with read-back",
              l_bad and l_ok, f"{l_bad}/{l_ok}")

        # -- 12: tracked DB os.stat-only --------------------------------------
        real_stat_after = os.stat(DB_REAL)
        check("12 tracked DB os.stat-only untouched (size + mtime identical)",
              (real_stat_after.st_size, real_stat_after.st_mtime) == (real_stat_before.st_size, real_stat_before.st_mtime),
              f"{real_stat_before.st_size}/{real_stat_before.st_mtime} -> {real_stat_after.st_size}/{real_stat_after.st_mtime}")

        # -- 13: collision law --------------------------------------------------
        gs = subprocess.run(["git", "status", "--porcelain"], capture_output=True, text=True, cwd=ROOT).stdout
        tracked_mods = sorted({ln[3:].strip() for ln in gs.splitlines() if ln[:2].strip() and not ln.startswith("??")})
        expected = {"app/app/account/sponsors/page.tsx",
                    "scripts/make-milestones.py", "docs/MILESTONES.md",
                    "scripts/verify-cf-s41-step2-account-page.py"}
        # The known coordinator-lane WIP (observed at claim time, V3-25 lane):
        # reported, never touched. Anything ELSE outside the expected set fails.
        known_foreign = {"docs/SPECS/MILESTONE-TRANSIT-AGENT-SPEC.md"}
        unexpected = [p for p in tracked_mods if p not in expected and p not in known_foreign]
        wip = [p for p in ("app/app/admin", "app/app/api/admin", "app/app/api/takedown-request")
               if not os.path.exists(os.path.join(APP, p.replace("app/", "", 1)))]
        check("13 collision law: tracked mods within the expected set + the known coordinator WIP (reported, untouched); untracked admin/takedown WIP present",
              not unexpected and not wip,
              f"mods={tracked_mods}, unexpected={unexpected}, wip_missing={wip}")

        # -- 14: ledger claim row ----------------------------------------------
        led = open(LEDGER, encoding="utf-8").read()
        check("14 ledger: the CF-S41 row carries BUILD STEP 2 CLAIMED 2026-12-24",
              "BUILD STEP 2 CLAIMED 2026-12-24 by Quinn" in led and "CF-S41" in led)
    finally:
        kill_server(server_a, PORT_A)
        time.sleep(2)
        try:
            os.remove(DB_COPY)
        except OSError:
            pass
        for suffix in ("-wal", "-shm"):
            try:
                os.remove(DB_COPY + suffix)
            except OSError:
                pass
        try:
            os.remove(LOG_A)
        except OSError:
            pass

    npass = sum(1 for _, ok, _ in RESULTS if ok)
    print(f"\n{npass}/{len(RESULTS)} checks passed" + (" - ALL PASS" if npass == len(RESULTS) else " - FAILURES PRESENT"))
    return 0 if npass == len(RESULTS) else 1


if __name__ == "__main__":
    sys.exit(main())