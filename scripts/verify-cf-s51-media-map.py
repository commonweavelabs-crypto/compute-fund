#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
verify-cf-s51-media-map.py - CF-S51 harness: MEDIA + MAP WIRING.

What the row ships (the delta under test):
  1. oEmbed WHITELIST (lib/oembed.ts): YouTube/Vimeo/Bilibili only - the iframe
     src is ALWAYS the derived embedUrl, never a stored/pasted url. Owner-only
     write rail POST /api/project-media validates on input (off-list = 400);
     pubproj re-filters at serve time (defense in depth).
  2. GALLERY: projects.gallery drift column (JSON [{path,caption}]) + the
     Kickstarter-pattern hero cycler on /p/[slug]; upload-rail path law
     (/u/...) + the 12-image cap (the CF-S50 field law).
  3. CREATOR STRIP: pubproj joins the owner (display_name + avatar_path);
     the strip renders avatar/name/OWNER badge/links row, or nothing.
  4. PROJECT-SCOPED TRANSIT MAP: <TransitMap slug> mounted on /p/[slug] (the
     component was already project-scoped; the gap was the /p/ page only).
  5. MEDIA section with provenance labels (CREATOR vs PLATFORM PRODUCTION).

Checks (0-12 = 13):
  0  static law: oembed.ts whitelist + derived embeds; the four components +
     the wiring imports exist in project-client.tsx (source level)
  1  server up + drift cols gallery/video_embeds on projects (the copy
     predates the columns - the addCol drift path under test)
  2  whitelist ACCEPT matrix: 4 provider urls -> 200, echoed entry field-by-
     field (provider/id/embedUrl derived + title/provenance kept)
  3  whitelist REJECT matrix: 9 hostile shapes (lookalike hosts, suffix
     tricks, javascript:, file:, bad ids) -> 400; stored count invariant
  4  owner gates: anon 401 / stranger 403 / unknown slug 404
  5  gallery law: /u/ path add ok (caption kept); rogue paths 400
  6  gallery cap: 12 max (13th -> 400 'full'); remove index law
  7  pubproj contract: gallery /u/ paths + served videos (derived embedUrl,
     provenance labels) + creator join (name + avatar_path)
  8  serve-time filter: hand-edited off-whitelist cell -> served [] (no
     iframe); garbled gallery cell -> [] (never 500)
  9  map data contract: test project (no roadmap_source) -> stations [];
     compute-fund (real ledger) -> stations non-empty
  10 page regressions: /p/<test> + /p/compute-fund 200 (client components -
      DOM rendering unverified by rule, recorded)
  11 tracked DB untouched (size + mtime)
  12 cleanup verified (copy + sidecars + server log deleted, no leftovers)

Discipline (the family pattern): throwaway DB copy (CF_DB_PATH), dev server
on a swept free port, forged cf_session cookies via CF_AUTH_SECRET (read
programmatically, never printed), tracked DB os.stat only, tree-kill +
precise sweep + patient deletion cleanup. NOT deployed - deploy = coordinator.
"""

import hashlib
import hmac
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import time
import urllib.request
import urllib.error

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP = os.path.join(ROOT, "app")
DB_TRACKED = os.path.join(APP, "compute-fund.db")
DB_COPY = os.path.join(APP, "cf-verify-cfs51.db")
SERVER_LOG = os.path.join(ROOT, f"verify-s51-{int(time.time())}.log")

OEMBED_TS = os.path.join(APP, "lib", "oembed.ts")
CLIENT_TSX = os.path.join(APP, "app", "p", "[slug]", "project-client.tsx")
MEDIA_ROUTE = os.path.join(APP, "app", "api", "project-media", "route.ts")

CF_SLUG = "compute-fund"
U_OWNER = "u_e2e_cfs51_owner"
U_STRANGER = "u_e2e_cfs51_stranger"
OWNER_NAME = "E2E Cfs51 Owner"
OWNER_AVATAR = "/u/cfs51-e2e-avatar.png"
P1_ID = "prj_e2e_cfs51_p1"
P1_SLUG = "e2e-cfs51-p1"

# the derived embed URLs (lib/oembed.ts is the ONE source; these literals are
# the harness's independent restatement of the law)
YT_EMBED = "https://www.youtube-nocookie.com/embed/"
VIMEO_EMBED = "https://player.vimeo.com/video/"
BILI_EMBED = "https://player.bilibili.com/player.html?bvid="

ACCEPT_MATRIX = [
    # (stored url, provider, id, derived embedUrl)
    ("https://www.youtube.com/watch?v=dQw4w9WgXcQ", "youtube", "dQw4w9WgXcQ", YT_EMBED + "dQw4w9WgXcQ"),
    ("https://youtu.be/dQw4w9WgXcQ", "youtube", "dQw4w9WgXcQ", YT_EMBED + "dQw4w9WgXcQ"),
    ("https://vimeo.com/76979871", "vimeo", "76979871", VIMEO_EMBED + "76979871"),
    ("https://www.bilibili.com/video/BV1xx411c7mu", "bilibili", "BV1xx411c7mu", BILI_EMBED + "BV1xx411c7mu"),
]
REJECT_MATRIX = [
    "https://evil.com/watch?v=dQw4w9WgXcQ",
    "https://youtube.com.evil.com/watch?v=dQw4w9WgXcQ",   # suffix trick
    "https://notyoutube.com/watch?v=dQw4w9WgXcQ",          # lookalike host
    "javascript:alert(1)",
    "file:///etc/passwd",
    "https://vimeo.com/abcdef",                            # non-numeric id
    "https://www.youtube.com/watch",                       # no v param
    "https://youtu.be/short",                              # id too short
    "https://www.youtube.com/embed/notan11cha",            # 10-char id
]

CHECKS = []


def check(name, ok, detail=""):
    CHECKS.append((name, bool(ok), detail))
    print(("PASS " if ok else "FAIL ") + name + (("  | " + detail) if detail else ""))


def pick_port(lo=3260, hi=3320):
    for p in range(lo, hi):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.settimeout(0.3)
            if s.connect_ex(("127.0.0.1", p)) != 0:
                return p
    raise SystemExit("no free port in sweep")


PORT = pick_port()
BASE_URL = f"http://127.0.0.1:{PORT}"


def http_req(method, url, headers=None, raw_body=None, timeout=120):
    data = raw_body.encode() if raw_body is not None else None
    r = urllib.request.Request(url, data=data, method=method, headers=headers or {})
    try:
        with urllib.request.urlopen(r, timeout=timeout) as resp:
            return resp.status, resp.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")
    except Exception as e:  # connection refused etc.
        return 0, str(e)


def js(body):
    try:
        return json.loads(body)
    except Exception:
        return None


def req(method, path, cookie=None, payload=None, timeout=90):
    headers = {"Content-Type": "application/json"}
    if cookie:
        headers["Cookie"] = f"cf_session={cookie}"
    raw = json.dumps(payload) if payload is not None else None
    return http_req(method, BASE_URL + path, headers=headers, raw_body=raw, timeout=timeout)


def auth_secret():
    """CF_AUTH_SECRET from app/.env.local if present, else the dev default
    (the family's proven functions, verbatim from verify-cf-s49)."""
    env_file = os.path.join(APP, ".env.local")
    try:
        with open(env_file, "r", encoding="utf-8") as f:
            for line in f:
                m = re.match(r"^CF_AUTH_SECRET=(.*)$", line.strip())
                if m:
                    v = m.group(1).strip().strip('"').strip("'")
                    if v:
                        return v
    except OSError:
        pass
    return "dev-only-rotate-me"


def token_for(uid, secret):
    expiry = int(time.time() * 1000) + 30 * 86400 * 1000
    payload = f"{uid}.{expiry}"
    sig = hmac.new(secret.encode(), payload.encode(), hashlib.sha256).hexdigest()
    return f"{payload}.{sig}"


def insert_fill(db, table, row):
    """INSERT with the generic NOT NULL fill (PRAGMA table_info; NOT NULL, no
    default, not supplied -> '0'). The family's seed pattern."""
    cols = db.execute(f"PRAGMA table_info({table})").fetchall()
    for c in cols:
        name, notnull, dflt, pk = c[1], c[3], c[4], c[5]
        if notnull and not pk and name not in row and dflt is None:
            row[name] = "0"
    keys = list(row.keys())
    db.execute(
        f"INSERT INTO {table} ({','.join(keys)}) VALUES ({','.join('?' * len(keys))})",
        [row[k] for k in keys],
    )


def main():
    import sqlite3

    tracked_before = os.stat(DB_TRACKED)
    snap_before = (tracked_before.st_size, tracked_before.st_mtime_ns)

    # ------------------------------------------------- 0: static law (source)
    try:
        with open(OEMBED_TS, "r", encoding="utf-8") as f:
            oembed_src = f.read()
    except OSError:
        oembed_src = ""
    try:
        with open(CLIENT_TSX, "r", encoding="utf-8") as f:
            client_src = f.read()
    except OSError:
        client_src = ""
    static_ok = (
        "youtube-nocookie.com/embed/" in oembed_src
        and "player.vimeo.com/video/" in oembed_src
        and "player.bilibili.com/player.html?bvid=" in oembed_src
        and "GALLERY_CAP = 12" in oembed_src
        and os.path.exists(MEDIA_ROUTE)
        and all(imp in client_src for imp in (
            'import TransitMap from "../../components/transit-map"',
            "ProjectGallery", "CreatorStrip", "VideoEmbeds",
        ))
    )
    check("0 static law: oembed whitelist + 4 components wired in /p/[slug]",
          static_ok, f"oembed={len(oembed_src)}b client={len(client_src)}b")

    # ------------------------------------------- throwaway copy + seed
    shutil.copy2(DB_TRACKED, DB_COPY)
    db = sqlite3.connect(DB_COPY)
    db.row_factory = sqlite3.Row

    db.execute("DELETE FROM users WHERE id IN (?, ?)", (U_OWNER, U_STRANGER))
    db.execute("INSERT INTO users (id, email, pw_hash, display_name, avatar_path) VALUES (?, ?, ?, ?, ?)",
               (U_OWNER, f"{U_OWNER}@example.com", "scrypt$placeholder", OWNER_NAME, OWNER_AVATAR))
    db.execute("INSERT INTO users (id, email, pw_hash, display_name) VALUES (?, ?, ?, ?)",
               (U_STRANGER, f"{U_STRANGER}@example.com", "scrypt$placeholder", "E2E Cfs51 Stranger"))
    db.execute("DELETE FROM projects WHERE id = ?", (P1_ID,))
    insert_fill(db, "projects", {
        "id": P1_ID, "slug": P1_SLUG, "name": "E2E s51 media project", "status": "active",
        "owner_id": U_OWNER, "claimed": 1, "cfq_id": "CFQ-2026-99951",
        "repo_url": "https://example.com/repo",
        "links": json.dumps([{"label": "site", "url": "https://example.com"}]),
    })
    db.commit()

    secret = auth_secret()
    cookie_owner = token_for(U_OWNER, secret)
    cookie_stranger = token_for(U_STRANGER, secret)

    # ----------------------------------------------------- start server
    server = subprocess.Popen(
        f"npm run dev -- -p {PORT}",
        shell=True, cwd=APP,
        env={**os.environ, "CF_DB_PATH": DB_COPY},
        stdout=open(SERVER_LOG, "w"),
        stderr=subprocess.STDOUT,
    )
    leftovers = ["server-never-verified"]
    try:
        # 1: server up + the drift cols landed (the copy predates the columns;
        #    the app's startup addCol drift adds them - the drift path under test)
        up = False
        for _ in range(120):
            try:
                s, _ = http_req("GET", BASE_URL + f"/api/pubproj/{P1_SLUG}", timeout=10)
                if s in (200, 404):
                    up = True
                    break
            except Exception:
                pass
            time.sleep(1)
        cols = set()
        if up:
            # EXPLICIT CLOSE discipline: one bound connection, closed at cleanup
            cols = {r[1] for r in db.execute("PRAGMA table_info(projects)").fetchall()}
        check("1 server up + drift cols gallery/video_embeds on projects",
              up and {"gallery", "video_embeds"} <= cols,
              f"up={up} cols={'gallery' in cols and 'video_embeds' in cols}")
        if not up:
            print("server never came up - aborting remaining checks")
            with open(SERVER_LOG, "r", encoding="utf-8", errors="replace") as f:
                print("".join(f.readlines()[-15:]))
            raise SystemExit(1)

        # 2: whitelist ACCEPT matrix (owner cookie, field-by-field echo)
        accept_ok, accept_detail = True, []
        for url, provider, vid, embed in ACCEPT_MATRIX:
            payload = {"slug": P1_SLUG, "action": "add_video", "url": url}
            if url.endswith("BV1xx411c7mu"):
                payload["title"] = "CF-S51 e2e platform reel"
                payload["provenance"] = "platform"
            s, body = req("POST", "/api/project-media", cookie=cookie_owner, payload=payload)
            d = js(body) or {}
            vids = d.get("video_embeds") or []
            last = vids[-1] if vids else {}
            ok = (s == 200 and d.get("ok") is True
                  and last.get("provider") == provider
                  and last.get("id") == vid
                  and last.get("embedUrl") == embed)
            if url.endswith("BV1xx411c7mu"):
                ok = ok and last.get("provenance") == "platform" and last.get("title") == "CF-S51 e2e platform reel"
            if not ok:
                accept_ok = False
                accept_detail.append(f"{url[:40]}->{s}:{last.get('embedUrl')}")
        check("2 whitelist ACCEPT matrix: 4 providers, derived embedUrl field-by-field",
              accept_ok, "; ".join(accept_detail) if accept_detail else "4/4 derived == law")

        # 3: whitelist REJECT matrix + stored count invariant
        reject_ok, reject_detail = True, []
        s0, b0 = req("GET", f"/api/pubproj/{P1_SLUG}")
        n_before = len((js(b0) or {}).get("video_embeds") or [])
        for url in REJECT_MATRIX:
            s, body = req("POST", "/api/project-media", cookie=cookie_owner,
                          payload={"slug": P1_SLUG, "action": "add_video", "url": url})
            if s != 400:
                reject_ok = False
                reject_detail.append(f"{url[:44]}->{s}")
        s1, b1 = req("GET", f"/api/pubproj/{P1_SLUG}")
        n_after = len((js(b1) or {}).get("video_embeds") or [])
        check("3 whitelist REJECT matrix: 9 hostile shapes 400 + count invariant",
              reject_ok and n_after == n_before,
              "; ".join(reject_detail) if reject_detail else f"9/9 400, videos {n_before}=={n_after}")

        # 4: owner gates
        s_anon, _ = req("POST", "/api/project-media",
                        payload={"slug": P1_SLUG, "action": "add_video", "url": ACCEPT_MATRIX[0][0]})
        s_str, _ = req("POST", "/api/project-media", cookie=cookie_stranger,
                       payload={"slug": P1_SLUG, "action": "add_video", "url": ACCEPT_MATRIX[0][0]})
        s_unk, _ = req("POST", "/api/project-media", cookie=cookie_owner,
                       payload={"slug": "e2e-cfs51-nope", "action": "add_video", "url": ACCEPT_MATRIX[0][0]})
        check("4 owner gates: anon 401 / stranger 403 / unknown slug 404",
              s_anon == 401 and s_str == 403 and s_unk == 404,
              f"anon={s_anon} stranger={s_str} unknown={s_unk}")

        # 5: gallery law
        s, body = req("POST", "/api/project-media", cookie=cookie_owner,
                      payload={"slug": P1_SLUG, "action": "add_gallery",
                               "path": "/u/cfs51-e2e-a.png", "caption": "first plate"})
        d = js(body) or {}
        gal = d.get("gallery") or []
        add_ok = (s == 200 and len(gal) == 1 and gal[0].get("path") == "/u/cfs51-e2e-a.png"
                  and gal[0].get("caption") == "first plate")
        rogue_ok = True
        rogue_detail = []
        for bad in ("https://evil.com/x.png", "/u/../secret.png", "/assets/x.png"):
            sb, _ = req("POST", "/api/project-media", cookie=cookie_owner,
                        payload={"slug": P1_SLUG, "action": "add_gallery", "path": bad})
            if sb != 400:
                rogue_ok = False
                rogue_detail.append(f"{bad}->{sb}")
        check("5 gallery law: /u/ add (caption kept) + rogue paths 400",
              add_ok and rogue_ok, "; ".join(rogue_detail) if rogue_detail else "add ok, 3/3 rogue 400")

        # 6: gallery cap + remove law
        for i in range(11):
            req("POST", "/api/project-media", cookie=cookie_owner,
                payload={"slug": P1_SLUG, "action": "add_gallery", "path": f"/u/cfs51-e2e-{i}.png"})
        s_full, body_full = req("POST", "/api/project-media", cookie=cookie_owner,
                                payload={"slug": P1_SLUG, "action": "add_gallery", "path": "/u/cfs51-e2e-overflow.png"})
        d_full = js(body_full) or {}
        cap_ok = s_full == 400 and "full" in (d_full.get("error") or "").lower()
        s_oob, _ = req("POST", "/api/project-media", cookie=cookie_owner,
                       payload={"slug": P1_SLUG, "action": "remove_gallery", "index": 999})
        s_rm, body_rm = req("POST", "/api/project-media", cookie=cookie_owner,
                            payload={"slug": P1_SLUG, "action": "remove_gallery", "index": 0})
        d_rm = js(body_rm) or {}
        rm_ok = s_oob == 400 and s_rm == 200 and len(d_rm.get("gallery") or []) == 11
        check("6 gallery cap 12 (13th 400 'full') + remove index law",
              cap_ok and rm_ok, f"cap={cap_ok} oob={s_oob} remove={s_rm} len={len(d_rm.get('gallery') or [])}")

        # 7: pubproj contract (gallery /u/ paths + served videos + creator join)
        s, body = req("GET", f"/api/pubproj/{P1_SLUG}")
        d = js(body) or {}
        gal = d.get("gallery") or []
        vids = d.get("video_embeds") or []
        creator = d.get("creator") or {}
        gal_ok = len(gal) == 11 and all(g.get("path", "").startswith("/u/") for g in gal)
        vid_ok = (len(vids) == 4
                  and all(v.get("embedUrl", "").startswith(("https://www.youtube-nocookie.com/embed/",
                       "https://player.vimeo.com/video/", "https://player.bilibili.com/player.html?bvid="))
                          for v in vids)
                  and any(v.get("provenance") == "platform" and v.get("title") == "CF-S51 e2e platform reel"
                          for v in vids))
        # the derived law: the youtu.be stored url never appears as an embedUrl
        derived_ok = not any(v.get("embedUrl") == "https://youtu.be/dQw4w9WgXcQ" for v in vids)
        creator_ok = creator.get("name") == OWNER_NAME and creator.get("avatar_path") == OWNER_AVATAR
        check("7 pubproj contract: gallery paths + derived embeds + provenance + creator join",
              s == 200 and gal_ok and vid_ok and derived_ok and creator_ok,
              f"s={s} gal={len(gal)} vids={len(vids)} derived={derived_ok} creator={creator.get('name')!r}")

        # 8: serve-time filter (defense in depth)
        db.execute("UPDATE projects SET video_embeds = ? WHERE id = ?",
                   (json.dumps([{"url": "https://evil.com/x", "title": "evil"}]), P1_ID))
        db.commit()
        s, body = req("GET", f"/api/pubproj/{P1_SLUG}")
        d_evil = js(body) or {}
        evil_ok = s == 200 and (d_evil.get("video_embeds") or []) == []
        db.execute("UPDATE projects SET gallery = ? WHERE id = ?", ("{garbage", P1_ID))
        db.commit()
        s, body = req("GET", f"/api/pubproj/{P1_SLUG}")
        d_gar = js(body) or {}
        garbled_ok = s == 200 and (d_gar.get("gallery") or []) == []
        check("8 serve-time filter: off-whitelist cell -> [] + garbled gallery -> [] (no 500)",
              evil_ok and garbled_ok, f"evil={evil_ok} garbled={garbled_ok}")

        # 9: map data contract (project-scoped, request-time)
        s, body = req("GET", f"/api/milestones/{P1_SLUG}")
        d_test = js(body) or {}
        s2, body2 = req("GET", f"/api/milestones/{CF_SLUG}")
        d_cf = js(body2) or {}
        map_ok = (s == 200 and (d_test.get("stations") or []) == []
                  and s2 == 200 and len(d_cf.get("stations") or []) > 0)
        check("9 map data contract: test project stations [] + compute-fund stations > 0",
              map_ok, f"test={len(d_test.get('stations') or [])} cf={len(d_cf.get('stations') or [])}")

        # 10: page regressions
        s_p1, _ = req("GET", f"/p/{P1_SLUG}")
        s_cf, _ = req("GET", f"/p/{CF_SLUG}")
        check("10 page regressions: /p/<test> + /p/compute-fund 200",
              s_p1 == 200 and s_cf == 200, f"test={s_p1} cf={s_cf}")

    finally:
        # ------------------------------------------------- 12: cleanup
        try:
            db.close()
        except Exception:
            pass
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
        # precise sweep: any node process whose command line names OUR copy
        try:
            ps = ("Get-CimInstance Win32_Process -Filter \"name='node.exe'\" | "
                  "Where-Object { $_.CommandLine -like '*cf-verify-cfs51*' } | "
                  "ForEach-Object { $_.ProcessId }")
            out = subprocess.run(["powershell.exe", "-NoProfile", "-Command", ps],
                                 capture_output=True, text=True, timeout=30).stdout
            for tok in out.split():
                if tok.isdigit():
                    subprocess.run(["taskkill", "/F", "/T", "/PID", tok],
                                   capture_output=True)
        except Exception:
            pass
        for _ in range(30):
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                s.settimeout(0.5)
                if s.connect_ex(("127.0.0.1", PORT)) != 0:
                    break
            time.sleep(1)
        time.sleep(2)
        # PATIENT DELETION (the family's recorded lag - up to 60s of retries)
        pending = [DB_COPY, DB_COPY + "-shm", DB_COPY + "-wal", SERVER_LOG]
        for _ in range(120):
            still = []
            for p in pending:
                try:
                    if os.path.exists(p):
                        os.remove(p)
                except OSError:
                    still.append(p)
            pending = still
            if not pending:
                break
            time.sleep(0.5)
        leftovers = pending

    check("12 cleanup verified (copy + sidecars + server log deleted)", not leftovers,
          "" if not leftovers else str(leftovers))

    # -------------------------------------- 11: tracked DB untouched
    tracked_after = os.stat(DB_TRACKED)
    check("11 tracked DB untouched (size + mtime)",
          (tracked_after.st_size, tracked_after.st_mtime_ns) == snap_before,
          f"{snap_before} -> {(tracked_after.st_size, tracked_after.st_mtime_ns)}")

    n_fail = sum(1 for _, ok, _ in CHECKS if not ok)
    fails = [n for n, ok, _ in CHECKS if not ok]
    print(f"\nRESULT: {len(CHECKS) - n_fail}/{len(CHECKS)} checks pass"
          + (" - ALL PASS" if not fails else f" FAILURES: {fails}"))
    return 0 if not fails else 1


if __name__ == "__main__":
    sys.exit(main())
