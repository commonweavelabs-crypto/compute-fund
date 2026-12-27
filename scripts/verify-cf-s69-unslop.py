#!/usr/bin/env python3
"""CF-S69 harness: unslop polish — token drift, emoji glyph, narrating copy.
Checks the exact findings D1-D5 fix surface (CONSOLIDATION-PASS-2026-12-27 sec D)."""
import re, sys, pathlib
ROOT = pathlib.Path(__file__).resolve().parent.parent / "app" / "app"
fails = []
def chk(name, ok, detail=""):
    if not ok: fails.append(f"{name} {detail}")

# D1: zero hardcoded hex/rgba in the three CF-S51 components + style moved to globals
for comp in ["components/project-gallery.tsx", "components/video-embeds.tsx", "components/creator-strip.tsx"]:
    p = ROOT / comp
    chk(f"{comp} exists", p.exists())
    txt = p.read_text(encoding="utf-8")
    hexes = re.findall(r"#[0-9a-fA-F]{3,8}\b", txt)
    rgbas = re.findall(r"rgba?\(", txt)
    chk(f"{comp}: no hardcoded hex", not hexes, str(hexes))
    chk(f"{comp}: no literal rgba()", not rgbas, str(rgbas))
    chk(f"{comp}: no inline <style> block", "<style>" not in txt)
    base = pathlib.Path(comp).stem  # project-gallery / video-embeds / creator-strip
    chk(f"{comp}: cf0- furniture class present", "cf0-" in txt)
g = (ROOT / "globals.css").read_text(encoding="utf-8")
for cls in [".cf0-pgal", ".cf0-media", ".cf0-cstrip"]:
    chk(f"globals carries {cls} furniture", cls in g)
# the globals cf0- section must itself be token-clean (no hardcoded hex in the moved block)
blk = g.split("CF-S69 UNSLOP POLISH", 1)
if len(blk) == 2:
    moved = blk[1]
    chk("moved cf0- furniture block is token-only", not re.findall(r"#[0-9a-fA-F]{6}\b", moved),
        str(re.findall(r"#[0-9a-fA-F]{6}\b", moved)[:5]))
    for tok in ["--phos", "--tx-dim", "--panel", "--line"]:
        chk(f"moved block uses {tok}", tok in moved)

# D2: NO-EMOJI law on the dashboard page (sanctioned set: ✓ ⟳ ▸ ★ ▲)
dash = (ROOT / "dashboard" / "[slug]" / "page.tsx").read_text(encoding="utf-8")
chk("dashboard GLYPH has no 💬", "💬" not in dash)
chk("dashboard GLYPH uses ✓", '"comment": "✓"' in dash or 'comment: "✓"' in dash)
for e in ["😀", "🎉", "🚀", "✨", "❤️"]:
    chk(f"dashboard page free of {e!r}", e not in dash)

# D3: copy states, does not narrate the law
ag = (ROOT / "dashboard" / "[slug]" / "agents" / "page.tsx").read_text(encoding="utf-8")
chk("agents mint copy narrates once only", ag.count("shown exactly once") == 0 and "Token shown once" in ag)
chk("agents revoke copy stripped", "revoked tokens never direct work" not in ag)
adm = (ROOT / "admin" / "admin-dashboard.tsx").read_text(encoding="utf-8")
chk("admin copy: law parenthetical gone", "leave the DB. The owner door" in adm and "(the CF-S13 law)" not in adm.split("//", 1)[0] + "".join(l for l in adm.splitlines() if not l.strip().startswith("//")))
chk("admin copy: freshness parenthetical gone", "proves freshness" not in adm)
chk("admin copy: honest-absence narration gone", "no feature-flag surface exists in the codebase" not in adm)

# D4: CLS dimension attrs on gallery img + hero aspect box
chk("gallery img carries width attrs", re.search(r"<img\s+src=\{cur\.path\}[\s\S]{0,200}width=\{1280\}\s+height=\{720\}", (ROOT / "components" / "project-gallery.tsx").read_text(encoding="utf-8")) is not None)
pc = (ROOT / "p" / "[slug]" / "project-client.tsx").read_text(encoding="utf-8")
chk("hero uses cf0-hero-box aspect frame", 'className="cf0-hero-box"' in pc and "maxHeight: 420" not in pc)
chk("cf0-hero-box has aspect-ratio", "aspect-ratio" in g)

# D5: editor inline-style sprawl normalized to token classes
chk("agents page uses cf0-editwrap", 'className="cf0-editwrap"' in ag)
chk("agents page gray rgba gone", "rgba(128,128,128" not in ag)
pg = dash
chk("PageEditor/MediaEditor gray rgba gone", "rgba(128,128,128" not in pg)
chk("PageEditor uses cf0-editbtn", 'className="cf0-editbtn"' in pg)
chk("amber warnbox tokenized", "rgba(180,120,40" not in ag and "var(--accent-signal)" in g)

print(f"CF-S69 verify: {len(fails)} failures")
for f in fails:
    print(f"  FAIL: {f}")
sys.exit(1 if fails else 0)
