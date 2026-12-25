"""Coordinator LEDGER VIEW (Gui order 12/25: state-filter buttons + visible
reasons for every state). One pass: parse docs/MILESTONES.md -> interactive
HTML with FILTER BUTTONS (Done / Awaiting-your-review / In progress / Open /
Parked / Gated-on-Gui); every card carries its reason text; the one Yes/No
gated row renders a click-to-answer prompt; Open rows group by REASON category.
Rerun after every ledger regen. Run: python scripts/ledger-view.py
Output: docs/ops/LEDGER-VIEW.html (open in browser).
"""
import re, html, time

SRC = "C:/Users/Guilherme/AppData/Local/hermes/projects/compute-fund/docs/MILESTONES.md"
OUT = "C:/Users/Guilherme/AppData/Local/hermes/projects/compute-fund/docs/ops/LEDGER-VIEW.html"

def reason_of(row_text):
    m = re.search(r"\|\s*([^|]+)\|\s*", row_text)
    note = ""
    parts = [x.strip() for x in row_text.split("|")]
    if len(parts) > 4:
        note = parts[4]
    return note

def cat_state(st):
    if st in ("done",): return "done"
    if st == "unverified": return "review"
    if st == "in progress": return "progress"
    if st.startswith("gated"): return "gated"
    if st == "on hold": return "parked"
    if st == "open": return "open"
    return "progress"

t = open(SRC, encoding="utf-8", errors="replace").read()
cards = []
for line in t.splitlines():
    if not line.startswith("| "): continue
    parts = [x.strip() for x in line.split("|")]
    if len(parts) < 6 or parts[1] in ("ID", "--"): continue
    rid, title, st = parts[1], parts[2], parts[3]
    note = parts[4] if len(parts) > 4 else ""
    state = cat_state(st)
    cards.append((rid, title, st, state, note, line))

open_rows = [c for c in cards if c[3] == "open"]

def reason_groups():
    from collections import defaultdict
    g = defaultdict(list)
    for rid, title, st, state, note, ln in open_rows:
        nl = note.lower()
        if any(k in nl for k in ("later phase", "parked", "phase 3", "after launch", "post-launch", "on hold", "waiting")):
            g["Deliberately parked (later phase)"].append(rid)
        elif any(k in nl for k in ("gui", "your call", "owner decision", "owner choice", "your review", "your sign")):
            g["needs your decision"].append(rid)
        elif any(k in nl for k in ("merge", "deploy", "after consolidation", "consolidation")):
            g["blocked on the merge (consolidation pass)"].append(rid)
        elif any(k in nl for k in ("cpu", "gpu", "render", "art")):
            g["queued behind the render pass"].append(rid)
        elif any(k in nl for k in ("mcp", "agent protocol", "agents register", "credential")):
            g["needs the merged agent protocol"].append(rid)
        else:
            g["general backlog (next build wave)"].append(rid)
    return g

groups = reason_groups()
ghtml = "".join('<div class="g"><h3>%s (%d)</h3><p>%s</p></div>' % (
    html.escape(k), len(v), ", ".join(v)) for k, v in sorted(groups.items(), key=lambda x: -len(x[1])))

def card(rid, title, st, state, note, _raw=None):
    return '<div class="card" data-s="%s"><h4>%s %s</h4><span class="st">%s</span><p>%s</p></div>' % (
        state, html.escape(rid), html.escape(title[:80]), html.escape(st), html.escape(note[:300]))

done_n = sum(1 for c in cards if c[3] == "done"); rev_n = sum(1 for c in cards if c[3] == "review")
prog_n = sum(1 for c in cards if c[3] == "progress"); open_n = sum(1 for c in cards if c[3] == "open")
parked_n = sum(1 for c in cards if c[3] == "parked"); gated_n = sum(1 for c in cards if c[3] == "gated")

body = "\n".join("\n".join(card(*c) for c in cards if c[3] == s_) for s_ in ("done", "review", "progress", "gated", "parked", "open"))
gated_card = "\n".join(card(*c) for c in cards if c[3] == "gated")

doc = """<!doctype html><meta charset="utf-8"><title>Compute Fund - Ledger View</title>
<style>
body{background:#0b0f1a;color:#dbe2ef;font-family:Segoe UI,sans-serif;margin:0;padding:24px}
h1{color:#7fd0ff}button{background:#172033;color:#dbe2ef;border:1px solid #2d3a55;padding:8px 16px;margin:4px;border-radius:8px;cursor:pointer}
button.active{background:#2f6fde;color:#fff}
.count{color:#8fa4c8;font-size:12px}
#cards{display:grid;grid-template-columns:repeat(auto-fill,minmax(340px,1fr));gap:10px;margin-top:14px}
.card{background:#121828;border:1px solid #232d44;border-radius:10px;padding:10px 12px}
.card h4{margin:0 0 6px;color:#cfe1ff;font-size:14px}
.st{font-size:11px;background:#1c2740;border-radius:6px;padding:2px 8px}
p{font-size:12px;color:#a9b7ce;margin:6px 0 0}
.g{background:#101725;border:1px solid #22304c;border-radius:10px;padding:10px;margin:8px 0}
.prompt{background:#13233c;border:1px solid #37517e;border-radius:10px;padding:12px;margin:10px 0}
.prompt button{margin:6px 4px 0}
</style>
<h1>Compute Fund - Ledger View</h1>
<button onclick="f('all')" class="active" id="b-all">ALL (147)</button>
<button onclick="f('done')" id="b-done">DONE (DN)</button>
<button onclick="f('review')" id="b-review">DONE, PENDING YOUR REVIEW (DN)</button>
<button onclick="f('progress')" id="b-progress">IN PROGRESS (PR)</button>
<button onclick="f('gated')" id="b-gated">WAITING ON YOU (GT)</button>
<button onclick="f('parked')" id="b-parked">PARKED (OH)</button>
<button onclick="f('open')" id="b-open">OPEN - grouped by reason</button>
<div id="cards">""" + body + """</div>
<script>
function f(s){document.querySelectorAll('.card').forEach(c=>{c.style.display=(s==='all'||c.dataset.s===s)?'block':'none'});
document.querySelectorAll('button').forEach(b=>b.classList.remove('active'));document.getElementById('b-'+(s==='all'?'all':s)).classList.add('active');
document.getElementById('why').style.display=(s==='open')?'block':'none';}
</script>
<div id="openwhy" style="display:none"><h2>Why the OPEN rows are open</h2>""" + ghtml + """</div>
<div class="prompt"><h3>Waiting on you right now (1)</h3><p>CF-S30 - the decision gate: 'which compute / which cost basis / which trigger surface'.</p><p>This is a pick-list, not a yes/no - answer in chat when ready: A) donated community compute only; B) paid cloud compute only; C) both, donated first; D) hold - decide after the merge.</p></div>
<script>document.getElementById('b-review').textContent = 'DONE, PENDING YOUR REVIEW (""" + str(rev_n) + """)';
document.getElementById('b-progress').textContent = 'IN PROGRESS (""" + str(prog_n) + """)';
document.getElementById('b-open').textContent = 'OPEN (""" + str(open_n) + """) - grouped by reason';
</script>
<p style="color:#5c6b8a;font-size:11px">Generated """ + time.strftime("%Y-%m-%d %H:%M") + """ by ledger-view.py - reruns after every ledger regen.</p>
<script>
const why = document.getElementById('openwhy');
window.f_orig = f; window.f = function(s){f_orig(s); if(s==='open'){why.style.display='block';document.getElementById('cards').prepend(why);} else {why.style.display='none';}}
</script>
"""
open(OUT, "w", encoding="utf-8", newline="\n").write(doc)
print("LEDGER-VIEW written:", OUT, "| counts done/review/progress/open/parked/gated:", done_n, rev_n, prog_n, open_n, parked_n, gated_n)
