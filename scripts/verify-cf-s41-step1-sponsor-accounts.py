#!/usr/bin/env python3
"""CF-S41 step 1 - THE SPONSOR-ACCOUNT SPINE (SPONSOR-LEDGER-SPEC.md §4.1 + §4.2).
sponsors table + donations.sponsor_id carrier + lib/sponsors.ts ONE SOURCE +
the doors (register/verify/PATCH/mine/public-read) + the additive checkout
wiring (attribution resolved BEFORE any money write, both paths).

Laws proven here (the family pattern):
  - Registration: 401 anon; every rule NAMING itself (legal name / one contact
    / domain / terms accepted); UNVERIFIED at registration; proof_token 32-hex
    returned once; duplicate legal_name+domain 409 NAMING (global law).
  - The badge law (§4.1 verbatim): unverified org names render WITHOUT
    logo/badge/attribution styling - contact/domain/proof_token NEVER public;
    a seeded logo on an UNVERIFIED row is SUPPRESSED in the public view.
  - The verify door: holder-only (403 NAMING); unknown 404; already-verified
    409 NAMING; the DNS TXT lane against the row's OWN domain - an unresolvable
    domain = honest error NAMING (never a silent pass); a real domain without
    the token = 400 NAMING the TXT rule. DNS-POSITIVE live stamping = RECORDED
    honest absence (needs a domain the sponsor controls).
  - Holder laws: mine 401 anon + own-rows-only + proof_token holder-visible;
    PATCH non-holder 403 NAMING + invalid-value 400 NAMING + the /u/ logo law.
  - Checkout attribution (resolved BEFORE any money write): unknown 404
    NAMING / unverified 400 NAMING the verified law / non-holder 403 NAMING /
    verified+opt-in -> sponsor_id ON the donation row / default-off -> NULL /
    per-event attribution:true override / the toggle governs FUTURE events /
    PAST rows never rewritten / plain path byte-identical (pre-existing keys).
  - Money laws untouched: sumFundedCents counts attributed donations like any
    patron (demo != 2); the D5 fund event fires per demo checkout.
  - Insert-only: donations mutations == the webhook demo flip ONLY; sponsors
    mutations == the account-state fields ONLY (verify stamp + PATCH).
  - The tracked DB is os.stat-only, never opened.

Scenario: A = the real corpus copy + fixtures (dev :3157). Throwaway copy via
CF_DB_PATH; tree-kill-first cleanup + port-kill fallback. Run AFTER the build
gate (npm run build).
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
DB_COPY = os.path.join(APP, "cf-verify-cfs41.db")
LEDGER = os.path.join(ROOT, "docs", "MILESTONES.md")
LOG_A = os.path.join(ROOT, "verify-3157-s41.log")
PORT_A = 3157
BASE_A = f"http://127.0.0.1:{PORT_A}"
SECRET = "e2e-cfs41-secret"

# Fixtures (the s38 family shapes).
U_SPON = "u_e2e_cfs41_spon"
U_STRANGE = "u_e2e_cfs41_strange"
P_ID, P_SLUG = "prj_e2e_cfs41_p", "e2e-cfs41-p"
S_VER_OPT = "spn_e2e_cfs41_v1"      # verified, attribution_default=1, holder U_SPON
S_VER_OFF = "spn_e2e_cfs41_v2"      # verified, attribution_default=0, holder U_SPON
S_STRANGE = "spn_e2e_cfs41_s1"      # verified, holder U_STRANGE (non-holder test)
S_UNVER_LOGO = "spn_e2e_cfs41_ul"   # UNVERIFIED with a logo set (suppression law)
S_VER_OPT_SLUG = "e2e-cfs41-verified-opt"
CONTACT = "reg-one-contact@example.com"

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


CK_SPON = None   # set in main
CK_STRANGE = None


def copy_sql(query, params=()):
    con = sqlite3.connect(DB_COPY, timeout=15)
    con.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in con.execute(query, params).fetchall()]
    finally:
        con.close()


def seed_a(db):
    """Real corpus + fixtures: two users, one fixture project (s38-style
    generic fill), four seeded sponsor rows (verified opt-in / verified
    opt-off / stranger-holder verified / UNVERIFIED-with-logo)."""
    schema = open(os.path.join(APP, "lib", "schema.sql"), encoding="utf-8").read()
    db.executescript(schema)
    db.execute("PRAGMA busy_timeout = 5000")
    for uid, name in [(U_SPON, "E2E s41 sponsor holder"), (U_STRANGE, "E2E s41 stranger")]:
        db.execute("DELETE FROM users WHERE id = ?", (uid,))
        db.execute("INSERT INTO users (id, email, pw_hash, display_name) VALUES (?, ?, ?, ?)",
                   (uid, f"{uid}@example.com", "scrypt$placeholder", name))
    cols = {c[1] for c in db.execute("PRAGMA table_info(projects)").fetchall()}
    values = {"id": P_ID, "cfq_id": "CFQ-2026-99999", "owner_id": U_SPON,
              "slug": P_SLUG, "name": "E2E s41 fixture", "status": "active"}
    for row in db.execute("PRAGMA table_info(projects)").fetchall():
        cname, ctype, notnull, dflt, pk = row[1], row[2], row[3], row[4], row[5]
        if cname in values or cname not in cols:
            continue
        if notnull and not dflt and not pk:
            values[cname] = 0 if "INT" in ctype.upper() or "REAL" in ctype.upper() else "e2e placeholder"
    if "claimed" in cols:
        values["claimed"] = 1
    names = list(values)
    db.execute(f"DELETE FROM projects WHERE id = ?", (P_ID,))
    db.execute(f"INSERT INTO projects ({', '.join(names)}) VALUES ({', '.join('?' for _ in names)})",
               [values[n] for n in names])
    verified = iso(NOW - timedelta(days=1))
    created = iso(NOW - timedelta(days=2))
    sponsors = [
        (S_VER_OPT, U_SPON, S_VER_OPT_SLUG, "E2E CFS41 Verified Opt", "v-opt@example.com",
         "verified-opt-e2e.example", "tok0000000000000000000000000001", verified, "domain-txt",
         "/u/e2e-logo.png", 1),
        (S_VER_OFF, U_SPON, "e2e-cfs41-verified-off", "E2E CFS41 Verified Off", "v-off@example.com",
         "verified-off-e2e.example", "tok0000000000000000000000000002", verified, "domain-txt",
         None, 0),
        (S_STRANGE, U_STRANGE, "e2e-cfs41-stranger", "E2E CFS41 Stranger Co", "str@example.com",
         "stranger-e2e.example", "tok0000000000000000000000000003", verified, "domain-txt",
         None, 1),
        (S_UNVER_LOGO, U_SPON, "e2e-cfs41-unverified-logo", "E2E CFS41 Unverified Logo", "ul@example.com",
         "unverified-e2e.example", "tok0000000000000000000000000004", None, None,
         "/u/e2e-logo.png", 1),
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
    # Deterministic demo mode: the app dir may carry an .env file with a real
    # STRIPE_SECRET_KEY (Next auto-loads .env*). @next/env law (verified in
    # node_modules/@next/env source): a .env value is applied ONLY when the key
    # is undefined in the initial process env - so an EMPTY STRING here blocks
    # the file value, and stripeMode() reads "" as falsy -> "off".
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
            s, _, _ = http_req("GET", base + f"/api/sponsors/{S_VER_OPT_SLUG}", timeout=5)
            if s == 200:
                return True
        except OSError:
            time.sleep(2)
    return False


def main():
    global CK_SPON, CK_STRANGE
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

    CK_SPON = cookie_for(U_SPON)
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

        # -- 2: registration laws --------------------------------------------
        # anon first (the sign-in law), then the holder happy path
        s_anon, b_anon, _ = http_req("POST", BASE_A + "/api/sponsors",
                                     {"legal_name": "E2E CFS41 Reg One", "contact": CONTACT,
                                      "domain": "reg-one-e2e.example", "terms_accepted": True})
        s, b, _ = http_req("POST", BASE_A + "/api/sponsors",
                           {"legal_name": "E2E CFS41 Reg One", "contact": CONTACT,
                            "domain": "reg-one-e2e.example", "terms_accepted": True},
                           cookie=CK_SPON)
        fam_ok = s_anon == 401 and "Sign in" in b_anon
        reg = js(b) or {}
        sp = reg.get("sponsor") or {}
        token = reg.get("proof_token") or ""
        hint = reg.get("verify_hint") or ""
        check("2 registration: anon 401; happy path 200 UNVERIFIED + proof_token 32-hex + verify_hint names the domain",
              fam_ok and s == 200 and sp.get("verified") is False
              and re.fullmatch(r"[0-9a-f]{32}", token) and "reg-one-e2e.example" in hint and "TXT" in hint,
              f"anon {s_anon}, reg {s}, verified={sp.get('verified')}, token_hex={bool(re.fullmatch(r'[0-9a-f]{32}', token))}")
        REG_SLUG = sp.get("slug") or ""
        REG_ID = None
        rows = copy_sql("SELECT id FROM sponsors WHERE slug = ?", (REG_SLUG,))
        REG_ID = rows[0]["id"] if rows else None

        # 400 family - every rule NAMING itself (holder-authenticated: the
        # sign-in law fires first, so the family tests carry a cookie)
        def reg400(body):
            s_x, b_x, _ = http_req("POST", BASE_A + "/api/sponsors", body, cookie=CK_SPON)
            return s_x, (js(b_x) or {}).get("error", "")

        s_x, e_x = reg400({"contact": CONTACT, "domain": "x.com", "terms_accepted": True})
        fam1 = s_x == 400 and "Legal name" in e_x
        s_x, e_x = reg400({"legal_name": "Ok Name", "domain": "x.com", "terms_accepted": True})
        fam2 = s_x == 400 and "contact" in e_x.lower()
        s_x, e_x = reg400({"legal_name": "Ok Name", "contact": "a@b.com", "domain": "not a domain", "terms_accepted": True})
        fam3 = s_x == 400 and "Domain" in e_x
        s_x, e_x = reg400({"legal_name": "Ok Name", "contact": "a@b.com", "domain": "x.com"})
        fam4 = s_x == 400 and "Terms" in e_x
        check("3 registration 400 family: each rule NAMING itself (legal name / contact / domain / terms)",
              fam1 and fam2 and fam3 and fam4, f"{fam1}/{fam2}/{fam3}/{fam4}")

        # duplicate legal_name+domain (global law) - stranger, same name+domain
        s_dup, b_dup, _ = http_req("POST", BASE_A + "/api/sponsors",
                                   {"legal_name": "E2E CFS41 Reg One", "contact": "other@example.com",
                                    "domain": "reg-one-e2e.example", "terms_accepted": True},
                                   cookie=CK_STRANGE)
        check("4 duplicate registration 409 NAMING (legal_name+domain is a global law)",
              s_dup == 409 and "already exists" in (js(b_dup) or {}).get("error", ""),
              f"http {s_dup}")

        # -- 5: the verify door (holder-only + DNS lanes, REAL network) --------
        s, _, _ = http_req("POST", BASE_A + "/api/sponsors/verify", {"slug": REG_SLUG})
        v_anon = s == 401
        s, _, _ = http_req("POST", BASE_A + "/api/sponsors/verify", {"slug": "e2e-cfs41-nope"}, cookie=CK_SPON)
        v_unknown = s == 404
        s, b, _ = http_req("POST", BASE_A + "/api/sponsors/verify", {"slug": S_VER_OPT_SLUG}, cookie=CK_STRANGE)
        v_holder = s == 403 and "holder" in (js(b) or {}).get("error", "").lower()
        s, b, _ = http_req("POST", BASE_A + "/api/sponsors/verify", {"slug": S_VER_OPT_SLUG}, cookie=CK_SPON)
        v_done = s == 409 and "Already verified" in (js(b) or {}).get("error", "")
        check("5 verify door: anon 401 / unknown 404 / non-holder 403 NAMING / already-verified 409 NAMING",
              v_anon and v_unknown and v_holder and v_done,
              f"{v_anon}/{v_unknown}/{v_holder}/{v_done}")

        # DNS lane A: an UNRESOLVABLE domain = honest error NAMING (never a silent pass)
        s_bad, b_bad, _ = http_req("POST", BASE_A + "/api/sponsors",
                                   {"legal_name": "E2E CFS41 Dns Bad", "contact": "dnsbad@example.com",
                                    "domain": "e2e-cfs41-nonexistent-xyz.invalid", "terms_accepted": True},
                                   cookie=CK_SPON)
        bad = js(b_bad) or {}
        bad_slug = (bad.get("sponsor") or {}).get("slug") or ""
        s2, b2, _ = http_req("POST", BASE_A + "/api/sponsors/verify", {"slug": bad_slug}, cookie=CK_SPON)
        dns_bad = s2 == 400 and "TXT" in (js(b2) or {}).get("error", "")
        # DNS lane B: a REAL domain without the token = 400 NAMING the TXT rule
        s_real, b_real, _ = http_req("POST", BASE_A + "/api/sponsors",
                                     {"legal_name": "E2E CFS41 Dns Real", "contact": "dnsreal@example.com",
                                      "domain": "example.com", "terms_accepted": True},
                                     cookie=CK_SPON)
        real_slug = (js(b_real) or {}).get("sponsor", {}).get("slug") or ""
        s3, b3, _ = http_req("POST", BASE_A + "/api/sponsors/verify", {"slug": real_slug}, cookie=CK_SPON, timeout=150)
        dns_real = s3 == 400 and "TXT" in (js(b3) or {}).get("error", "")
        check("6 verify DNS lanes (REAL network): unresolvable domain = honest error NAMING; real domain without the token = 400 NAMING the TXT rule",
              dns_bad and dns_real,
              f"bad {s2}:{(js(b2) or {}).get('error', '')[:60]!r} real {s3}:{(js(b3) or {}).get('error', '')[:60]!r}")

        # -- 7: the public-read badge law (§4.1 verbatim) ----------------------
        s, b, h = http_req("GET", BASE_A + f"/api/sponsors/{REG_SLUG}")
        d = js(b) or {}
        pub_unver = d.get("sponsor") or {}
        leak = any(x in b for x in (CONTACT, "reg-one-e2e.example"))
        s_v, b_v, h_v = http_req("GET", BASE_A + f"/api/sponsors/{S_VER_OPT_SLUG}")
        dv = js(b_v) or {}
        pub_ver = dv.get("sponsor") or {}
        s_ul, b_ul, _ = http_req("GET", BASE_A + f"/api/sponsors/e2e-cfs41-unverified-logo")
        d_ul = js(b_ul) or {}
        pub_ul = d_ul.get("sponsor") or {}
        s_unk, _, _ = http_req("GET", BASE_A + "/api/sponsors/e2e-cfs41-nope")
        s_put, _, _ = http_req("PUT", BASE_A + f"/api/sponsors/{REG_SLUG}")
        s_del, _, _ = http_req("DELETE", BASE_A + f"/api/sponsors/{REG_SLUG}")
        check("7 public-read badge law: unverified = verified:false + NO logo/contact/domain/proof_token leak;"
              " verified = badge data incl logo; unknown 404; PUT/DELETE 405; no-store",
              pub_unver.get("verified") is False and not leak and REG_SLUG in b
              and pub_ver.get("verified") is True and pub_ver.get("logo_path") == "/u/e2e-logo.png"
              and pub_ver.get("verified_at") and s_unk == 404 and s_put == 405 and s_del == 405
              and "no-store" in (h_v.get("cache-control") or ""),
              f"unver {pub_unver.get('verified')}, leak={leak}, ver logo={pub_ver.get('logo_path')}, "
              f"{s_unk}/{s_put}/{s_del}, cc={h_v.get('cache-control')}")
        check("8 logo suppression: an UNVERIFIED row WITH a logo_path renders logo_path:null (the badge law)",
              pub_ul.get("verified") is False and pub_ul.get("logo_path") is None,
              f"{pub_ul}")

        # -- 9: holder laws ----------------------------------------------------
        s_mine_anon, _, _ = http_req("GET", BASE_A + "/api/sponsors")
        s_mine, b_mine, _ = http_req("GET", BASE_A + "/api/sponsors", cookie=CK_SPON)
        mine = (js(b_mine) or {}).get("sponsors") or []
        mine_ids = {r["id"] for r in mine}
        holder_ok = (s_mine_anon == 401 and s_mine == 200
                     and {S_VER_OPT, S_VER_OFF, S_UNVER_LOGO, REG_ID} <= mine_ids
                     and S_STRANGE not in mine_ids
                     and all(r.get("proof_token") for r in mine))
        check("9 mine: anon 401; holder sees OWN rows only + proof_token holder-visible",
              holder_ok, f"anon {s_mine_anon}, mine {sorted(mine_ids)}")

        # PATCH laws
        s, b, _ = http_req("PATCH", BASE_A + "/api/sponsors", {"slug": S_VER_OPT_SLUG, "attribution_default": 0}, cookie=CK_STRANGE)
        p_holder = s == 403 and "Not your" in (js(b) or {}).get("error", "")
        s, _, _ = http_req("PATCH", BASE_A + "/api/sponsors", {"slug": "e2e-cfs41-nope", "attribution_default": 0}, cookie=CK_SPON)
        p_unk = s == 404
        s, b, _ = http_req("PATCH", BASE_A + "/api/sponsors", {"slug": "e2e-cfs41-verified-off", "attribution_default": 5}, cookie=CK_SPON)
        p_bad = s == 400 and "0 or 1" in (js(b) or {}).get("error", "")
        s, b, _ = http_req("PATCH", BASE_A + "/api/sponsors", {"slug": "e2e-cfs41-verified-off", "logo_path": "/elsewhere/x.png"}, cookie=CK_SPON)
        p_logo = s == 400 and "/u/" in (js(b) or {}).get("error", "")
        check("10 PATCH laws: non-holder 403 NAMING / unknown 404 / attribution_default 0-or-1 400 NAMING / logo /u/ law 400 NAMING",
              p_holder and p_unk and p_bad and p_logo,
              f"{p_holder}/{p_unk}/{p_bad}/{p_logo}")

        # -- 11: checkout attribution (resolved BEFORE any money write) --------
        funded_before = copy_sql("SELECT COALESCE(SUM(amount_cents),0) AS t FROM donations WHERE project_id = ? AND demo != 2", (P_ID,))[0]["t"]
        events_before = copy_sql("SELECT COUNT(*) AS n FROM events WHERE kind = 'fund' AND project_id = ?", (P_ID,))[0]["n"]

        s_c, b_c, _ = http_req("POST", BASE_A + "/api/checkout", {"projectId": P_ID, "tier": "25"})
        c_anon = s_c == 401

        s_c, b_c, _ = http_req("POST", BASE_A + "/api/checkout",
                               {"projectId": P_ID, "tier": "25", "sponsor_id": "spn_e2e_cfs41_nope"}, cookie=CK_SPON)
        c_unknown = s_c == 404 and "Unknown sponsor" in (js(b_c) or {}).get("error", "")

        s_c, b_c, _ = http_req("POST", BASE_A + "/api/checkout",
                               {"projectId": P_ID, "tier": "25", "sponsor_id": REG_ID}, cookie=CK_SPON)
        c_unver = s_c == 400 and "VERIFIED" in (js(b_c) or {}).get("error", "")

        s_c, b_c, _ = http_req("POST", BASE_A + "/api/checkout",
                               {"projectId": P_ID, "tier": "25", "sponsor_id": S_STRANGE}, cookie=CK_SPON)
        c_holder = s_c == 403 and "holder" in (js(b_c) or {}).get("error", "").lower()

        s_c, b_c, _ = http_req("POST", BASE_A + "/api/checkout",
                               {"projectId": P_ID, "tier": "25", "sponsor_id": S_VER_OPT}, cookie=CK_SPON)
        d_c = js(b_c) or {}
        c_optin = s_c == 200 and d_c.get("attributed") is True
        row_opt = copy_sql("SELECT sponsor_id FROM donations WHERE id = ?", (d_c.get("donationId"),))
        c_optin_row = row_opt and row_opt[0]["sponsor_id"] == S_VER_OPT

        s_c, b_c, _ = http_req("POST", BASE_A + "/api/checkout",
                               {"projectId": P_ID, "tier": "25", "sponsor_id": S_VER_OFF}, cookie=CK_SPON)
        d_c = js(b_c) or {}
        DON_OFF1 = d_c.get("donationId")
        row_off1 = copy_sql("SELECT sponsor_id FROM donations WHERE id = ?", (DON_OFF1,))
        c_defaultoff = s_c == 200 and d_c.get("attributed") is False and row_off1 and row_off1[0]["sponsor_id"] is None

        s_c, b_c, _ = http_req("POST", BASE_A + "/api/checkout",
                               {"projectId": P_ID, "tier": "25", "sponsor_id": S_VER_OFF, "attribution": True}, cookie=CK_SPON)
        d_c = js(b_c) or {}
        row_ovr = copy_sql("SELECT sponsor_id FROM donations WHERE id = ?", (d_c.get("donationId"),))
        c_override = s_c == 200 and d_c.get("attributed") is True and row_ovr and row_ovr[0]["sponsor_id"] == S_VER_OFF

        s_c, b_c, _ = http_req("PATCH", BASE_A + "/api/sponsors",
                               {"slug": "e2e-cfs41-verified-off", "attribution_default": 1}, cookie=CK_SPON)
        toggle_ok = s_c == 200
        s_c, b_c, _ = http_req("POST", BASE_A + "/api/checkout",
                               {"projectId": P_ID, "tier": "25", "sponsor_id": S_VER_OFF}, cookie=CK_SPON)
        d_c = js(b_c) or {}
        c_toggle = toggle_ok and s_c == 200 and d_c.get("attributed") is True

        row_past = copy_sql("SELECT sponsor_id FROM donations WHERE id = ?", (DON_OFF1,))
        c_past = row_past and row_past[0]["sponsor_id"] is None  # past rows never rewritten

        s_c, b_c, _ = http_req("POST", BASE_A + "/api/checkout", {"projectId": P_ID, "tier": "25"}, cookie=CK_SPON)
        d_c = js(b_c) or {}
        row_plain = copy_sql("SELECT sponsor_id FROM donations WHERE id = ?", (d_c.get("donationId"),))
        c_plain = (s_c == 200 and d_c.get("ok") is True and d_c.get("demo") is True
                   and d_c.get("donationId") and row_plain and row_plain[0]["sponsor_id"] is None)

        funded_after = copy_sql("SELECT COALESCE(SUM(amount_cents),0) AS t FROM donations WHERE project_id = ? AND demo != 2", (P_ID,))[0]["t"]
        events_after = copy_sql("SELECT COUNT(*) AS n FROM events WHERE kind = 'fund' AND project_id = ?", (P_ID,))[0]["n"]
        c_money = (funded_after - funded_before == 5 * 2500 and events_after - events_before == 5)

        check("11 checkout attribution: anon 401 / unknown 404 NAMING / unverified 400 NAMING the VERIFIED law / non-holder 403 NAMING",
              c_anon and c_unknown and c_unver and c_holder,
              f"{c_anon}/{c_unknown}/{c_unver}/{c_holder}")
        check("12 checkout attribution: verified+opt-in -> sponsor_id ON the donation row; default-off -> NULL; per-event attribution:true override",
              c_optin and c_optin_row and c_defaultoff and c_override,
              f"optin {c_optin}/{c_optin_row}, off {c_defaultoff}, override {c_override}")
        check("13 the revocable-for-FUTURE-events law: the toggle governs future events; PAST rows are never rewritten",
              c_toggle and c_past, f"toggle {c_toggle}, past-intact {c_past}")
        check("14 plain path byte-identical: pre-existing keys (ok/demo/donationId) + sponsor_id NULL; money laws untouched"
              " (5 demo checkouts = +12500 cents funded, +5 D5 fund events)",
              c_plain and c_money, f"plain {c_plain}, money {c_money} "
              f"(delta {funded_after - funded_before}, events {events_after - events_before})")

        # -- 15: insert-only greps ---------------------------------------------
        updat_d, dele_d, updat_s, dele_s = [], [], [], []
        for base_dir in (os.path.join(APP, "lib"), os.path.join(APP, "app")):
            for dirpath, dirnames, filenames in os.walk(base_dir):
                dirnames[:] = [d for d in dirnames if d not in ("node_modules", ".next")]
                for fn in filenames:
                    if not fn.endswith(".ts"):
                        continue
                    p = os.path.join(dirpath, fn)
                    txt = open(p, encoding="utf-8", errors="replace").read()
                    rel = os.path.relpath(p, APP).replace("\\", "/")
                    for m in re.finditer(r"UPDATE donations[^\"'`]*", txt):
                        updat_d.append((rel, m.group(0)[:80]))
                    for m in re.finditer(r"(?i)DELETE\s+FROM donations", txt):
                        dele_d.append(rel)
                    for m in re.finditer(r"UPDATE sponsors[^\"'`]*", txt):
                        updat_s.append((rel, m.group(0)[:80]))
                    for m in re.finditer(r"(?i)DELETE\s+FROM sponsors", txt):
                        dele_s.append(rel)
        io_ok = (len(updat_d) == 1 and "demo = 0" in updat_d[0][1] and updat_d[0][0].endswith("webhook/stripe/route.ts")
                 and not dele_d and len(updat_s) == 2 and all(r[0] == "lib/sponsors.ts" for r in updat_s) and not dele_s)
        check("15 insert-only: donations mutations == the webhook demo flip ONLY; sponsors mutations == lib/sponsors.ts account-state ONLY; zero DELETEs",
              io_ok, f"donations UPDATE={updat_d} DELETE={dele_d}; sponsors UPDATE={len(updat_s)} DELETE={dele_s}")

        # -- 16: tracked DB os.stat-only --------------------------------------
        real_stat_after = os.stat(DB_REAL)
        check("16 tracked DB os.stat-only untouched (size + mtime identical)",
              (real_stat_after.st_size, real_stat_after.st_mtime) == (real_stat_before.st_size, real_stat_before.st_mtime),
              f"{real_stat_before.st_size}/{real_stat_before.st_mtime} -> {real_stat_after.st_size}/{real_stat_after.st_mtime}")

        # -- 17: collision law --------------------------------------------------
        gs = subprocess.run(["git", "status", "--porcelain"], capture_output=True, text=True, cwd=ROOT).stdout
        tracked_mods = sorted({ln[3:].strip() for ln in gs.splitlines() if ln[:2].strip() and not ln.startswith("??")})
        expected = {"app/lib/schema.sql", "app/lib/db.ts", "app/lib/sponsors.ts",
                    "app/app/api/checkout/route.ts", "app/app/api/sponsors/route.ts",
                    "app/app/api/sponsors/verify/route.ts", "app/app/api/sponsors/[slug]/route.ts",
                    "scripts/make-milestones.py", "docs/MILESTONES.md",
                    "scripts/verify-cf-s41-step1-sponsor-accounts.py"}
        wip = [p for p in ("app/app/admin", "app/app/api/admin", "app/app/api/takedown-request")
               if not os.path.exists(os.path.join(APP, p.replace("app/", "", 1)))]
        check("17 collision law: tracked mods == the expected CF-S41 file set; untracked admin/takedown WIP untouched",
              set(tracked_mods) <= expected and not wip,
              f"mods={tracked_mods}, wip_missing={wip}")

        # -- 18: ledger claim row ----------------------------------------------
        led = open(LEDGER, encoding="utf-8").read()
        check("18 ledger: the CF-S41 row carries BUILD STEP 1 CLAIMED 2026-12-24",
              "BUILD STEP 1 CLAIMED 2026-12-24 by Quinn" in led and "CF-S41" in led)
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