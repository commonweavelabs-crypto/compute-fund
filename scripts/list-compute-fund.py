"""Lists Compute Fund itself on the platform (Gui 2026-12-17: the platform's own project
page carries its roadmap as milestone cards). Idempotent. Owner = the CommonWeave Labs
account; roadmap cards read docs/MILESTONES.md."""
import json, secrets, sqlite3, urllib.request, datetime

DB = "C:/Users/Guilherme/AppData/Local/hermes/projects/compute-fund/app/compute-fund.db"
REPO = "commonweavelabs-crypto/compute-fund"
con = sqlite3.connect(DB, timeout=40)
cols = [c[1] for c in con.execute("pragma table_info(projects)")]
if "roadmap_source" not in cols:
    con.execute("ALTER TABLE projects ADD COLUMN roadmap_source TEXT")
    cols.append("roadmap_source")
tpl = dict(zip([c[1] for c in con.execute("pragma table_info(projects)")], con.execute("select * from projects where slug='raon-1-nano'").fetchone()))
owner = con.execute("select id from users where email='commonweavelabs@gmail.com'").fetchone()[0]
gh = json.loads(urllib.request.urlopen(urllib.request.Request("https://api.github.com/repos/" + REPO, headers={"User-Agent": "cf-self"}), timeout=30).read())
now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
if not con.execute("select 1 from projects where slug='compute-fund'").fetchone():
    nxt = max(int(r[0].rsplit("-", 1)[-1]) for r in con.execute("select cfq_id from projects where cfq_id like 'CFQ-2026-%'") if r[0].rsplit("-", 1)[-1].isdigit()) + 1
    row = dict(tpl)
    row.update(
        id="prj_" + secrets.token_hex(8), cfq_id=f"CFQ-2026-{nxt}", slug="compute-fund", owner_id=owner, claimed=1,
        name="Compute Fund", one_liner="Compute Fund itself: the patronage platform for open-source software, where every claim is verified, every run is receipted, and every milestone is on the record.",
        question="Keep Compute Fund honest and open: does each shipped milestone on this page carry proof a stranger can check, and does every open milestone say plainly what is missing?",
        data_inputs="This repository (code, docs/MILESTONES.md, commit history) + the live site",
        method=json.dumps(["repository-verification", "milestone-ledger"]),
        deliverable="a milestone record with proof for every piece of work (a commit, a live page, or a file), readable as cards on this page",
        done_criteria="every milestone row carries proof a stranger can open; no row marked done without it",
        falsified_by="a row marked done whose proof link is missing, broken, or does not show the work",
        created_at=now, repo_url="https://github.com/" + REPO,
        links=json.dumps([{"label": "milestone record (docs/MILESTONES.md)", "url": "https://github.com/" + REPO + "/blob/main/docs/MILESTONES.md"}, {"label": "roadmap (the vision)", "url": "https://github.com/" + REPO + "/blob/main/docs/ROADMAP.md"}]),
        category="infrastructure", subcategory=None,
        platforms=json.dumps(["web"]), tags=json.dumps(["infrastructure", "patronage", "receipts", "open-source", "self-hosted", "mit"]),
        cfr_seed=None, cfr_community=0.0, cfr_receipts=0.0, cfr_at=None, roadmap_source="docs/MILESTONES.md",
        story="Compute Fund is the platform this page runs on, built in the open by CommonWeave Labs. Its own work is tracked the same way it asks of every project: one milestone record, proof for everything marked done, and the unfinished parts listed plainly.",
        roadmap=None,
    )
    con.execute("insert into projects (" + ",".join(cols) + ") values (" + ",".join("?" * len(cols)) + ")", [row[c] for c in cols])
    if not con.execute("select 1 from project_github_meta where slug='compute-fund'").fetchone():
        con.execute("""INSERT INTO project_github_meta (slug, full_name, stars, forks, open_issues, license, language, topics, handle, owner_type, homepage, pushed_at, fetched_at, source, likes, downloads)
                       VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    ("compute-fund", gh["full_name"], gh["stargazers_count"], gh["forks_count"], gh["open_issues_count"],
                     ((gh.get("license") or {}).get("spdx_id") or "").lower(), gh.get("language") or "", json.dumps(gh.get("topics") or []),
                     gh["owner"]["login"], gh["owner"]["type"], gh.get("homepage") or "", (gh.get("pushed_at") or "")[:10], now, "github", None, None))
    print("listed compute-fund |", gh["stargazers_count"], "stars |", (gh.get("license") or {}).get("spdx_id"), "|", row["cfq_id"])
else:
    con.execute("update projects set roadmap_source='docs/MILESTONES.md', owner_id=?, claimed=1 where slug='compute-fund'", (owner,))
    print("already listed; owner + roadmap_source updated")
con.commit()
print("engine total:", con.execute("select count(*) from projects").fetchone()[0], "| wal:", con.execute("pragma wal_checkpoint(TRUNCATE)").fetchone())
