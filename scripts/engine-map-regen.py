#!/usr/bin/env python3
"""CF-S49 engine-map regeneration hook - the post-regen companion to
make-milestones.py. The row's law: "regenerate the map on every engine-state
change (post-regen hook alongside make-milestones.py) and commit artifacts".

Modes
  --smc         full regeneration: run the show-my-code toolchain in WSL
                (build.mjs against the repo, seeded with the recorded
                codemap.json), copy the fresh artifacts into
                app/public/engine/, rewrite the manifest. produced_at = build
                time, source_git = HEAD at build time. On ANY toolchain
                failure: honest fallback to copy mode (never silent).
  --copy-only   explicit re-copy from the source dir (default .show-my-code/,
                the recorded SMC pilot artifacts). produced_at = the max mtime
                of the source artifacts (their true production time - never
                invented); source_git = null (the pilot git is unknown).
  --refresh     (default; what make-milestones.py calls) no copying: re-hash
                the committed artifacts, update copied_at, warn honestly if
                artifacts or manifest are missing. Never destroys artifacts.

Palette law (CF-S49 item 4): keep SMC's dark look; the ONLY refinement is the
connecting edges recolored to the Compute Fund palette. The hook applies it as
a post-process string replacement on the copied viewer - the generated file is
never hand-edited, and the replacement is idempotent.

Manifest (app/public/engine/manifest.json): tool, mode, produced_at,
copied_at, source_git, palette, and per-artifact sha256/bytes. insertMilestone
Transition's CF-S49 stamp reads this manifest (lib/engine-map.ts ONE SOURCE);
absent manifest = honest NULL, never invented.
"""
import argparse
import datetime
import hashlib
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "app" / "public" / "engine"
DEFAULT_SRC = ROOT / ".show-my-code"
BUILD_DIR = ROOT / ".engine-map-regen"
MANIFEST = OUT / "manifest.json"

# (source artifact name, published name) - the showpiece set. codemap.json /
# scan.json / map-light.png / report.png stay in .show-my-code/ (tool working
# files, not published artifacts).
ARTIFACT_MAP = [
    ("index.html", "map-viewer.html"),
    ("map.png", "map.png"),
    ("map.svg", "map.svg"),
    ("report.pdf", "report.pdf"),
    ("video.mp4", "video.mp4"),
    ("video.jpg", "video.jpg"),
]

# CF-S49 item 4: connecting edges in the Compute Fund palette (green-family,
# derived from the globals.css tokens --accent #5cff9d / --accent-dim #1f4a33).
# Exact strings from the SMC viewer's dark theme; light-theme overrides are
# left untouched (the showpiece keeps the dark look).
EDGE_OLD = "--smc-edge: #34363c;"
EDGE_NEW = "--smc-edge: #2e5741;"
STRONG_OLD = "--smc-edge-strong: #6b6f78;"
STRONG_NEW = "--smc-edge-strong: #4f9a72;"


def utcnow() -> str:
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def sha256_of(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def git_head() -> str | None:
    try:
        r = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "HEAD"],
                           capture_output=True, text=True, timeout=15)
        return r.stdout.strip() or None
    except Exception:
        return None


def to_wsl_path(win_path: Path) -> str:
    s = str(win_path).replace("\\", "/")
    return "/mnt/" + s[0].lower() + s[2:]


def apply_palette(html: str, quiet: bool) -> tuple[str, bool]:
    """Recolor the connecting edges. Returns (html, changed_now). Idempotent:
    a viewer already carrying the CF colors matches neither OLD string."""
    changed = False
    if EDGE_OLD in html:
        html = html.replace(EDGE_OLD, EDGE_NEW)
        changed = True
    if STRONG_OLD in html:
        html = html.replace(STRONG_OLD, STRONG_NEW)
        changed = True
    if not changed and EDGE_NEW not in html:
        print("WARNING: palette pattern not found in the viewer and CF colors "
              "absent - edges NOT recolored (honest warning, artifact kept as-is)")
    return html, changed


def copy_artifacts(src: Path, produced_at: str | None, mode: str,
                   source_git: str | None, quiet: bool) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    artifacts = {}
    for src_name, out_name in ARTIFACT_MAP:
        s = src / src_name
        if not s.exists():
            print(f"WARNING: source artifact missing: {s} (skipped)")
            continue
        d = OUT / out_name
        shutil.copyfile(s, d)
        if out_name == "map-viewer.html":
            html = d.read_text(encoding="utf-8", errors="replace")
            html, _ = apply_palette(html, quiet)
            d.write_text(html, encoding="utf-8")
        artifacts[out_name] = {"file": f"engine/{out_name}",
                               "sha256": sha256_of(d), "bytes": d.stat().st_size}
    manifest = {
        "tool": "show-my-code",
        "mode": mode,
        "produced_at": produced_at or utcnow(),
        "copied_at": utcnow(),
        "source_git": source_git,
        "palette": {"edges": "compute-fund", "edge": "#2e5741",
                    "edge_strong": "#4f9a72",
                    "note": "connecting edges recolored; SMC dark look kept "
                            "(CF-S49 item 4)"},
        "artifacts": artifacts,
    }
    MANIFEST.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    if not quiet:
        print(f"engine-map: {mode} - {len(artifacts)} artifacts published to "
              f"app/public/engine/ (produced_at {manifest['produced_at']}, "
              f"source_git {source_git or 'null'})")


def run_smc(quiet: bool) -> bool:
    """Full regeneration via the WSL toolchain. True on success; False on any
    failure (the caller then falls back to copy mode, honestly labelled)."""
    repo_wsl = to_wsl_path(ROOT)
    build_wsl = to_wsl_path(BUILD_DIR)
    skill = "$HOME/.agents/skills/show-my-code"

    def wsl(cmd: str, timeout: int) -> subprocess.CompletedProcess:
        return subprocess.run(["wsl.exe", "--", "bash", "-lc",
                               f'export PATH="$HOME/node20/bin:$PATH"; {cmd}'],
                              capture_output=True, text=True, timeout=timeout)

    # 1. toolchain present?
    try:
        r = wsl(f'test -x "$HOME/node20/bin/node" && test -d {skill}', 60)
        if r.returncode != 0:
            if not quiet:
                print("engine-map: WSL toolchain absent - falling back to copy mode")
            return False
    except Exception as e:
        if not quiet:
            print(f"engine-map: WSL probe failed ({e}) - falling back to copy mode")
        return False

    # 2. seed the build dir with the recorded codemap.json (the agent-authored
    #    map is the render input; build.mjs refuses an outDir without it).
    codemap = DEFAULT_SRC / "codemap.json"
    if not codemap.exists():
        if not quiet:
            print(f"engine-map: {codemap} missing - cannot seed the SMC build, "
                  "falling back to copy mode")
        return False
    BUILD_DIR.mkdir(exist_ok=True)
    shutil.copyfile(codemap, BUILD_DIR / "codemap.json")

    # 3. preflight (node, deps, chromium, ffmpeg)
    try:
        r = wsl(f'cd {repo_wsl} && node {skill}/scripts/build.mjs --check', 120)
        if r.returncode != 0:
            if not quiet:
                print("engine-map: SMC preflight failed - falling back to copy "
                      f"mode. stderr: {(r.stderr or '').strip()[-300:]}")
            return False
    except Exception as e:
        if not quiet:
            print(f"engine-map: SMC preflight error ({e}) - falling back")
        return False

    # 4. the build itself (map images + one-pager + interactive map + video)
    try:
        r = wsl(f'cd {repo_wsl} && node {skill}/scripts/build.mjs {build_wsl}', 900)
    except subprocess.TimeoutExpired:
        if not quiet:
            print("engine-map: SMC build timed out (900s) - falling back to copy mode")
        return False
    except Exception as e:
        if not quiet:
            print(f"engine-map: SMC build error ({e}) - falling back")
        return False
    if r.returncode not in (0, 2):  # 2 = map ready, some planned files missing
        if not quiet:
            print("engine-map: SMC build failed - falling back to copy mode. "
                  f"stderr: {(r.stderr or '').strip()[-400:]}")
        return False

    # 5. publish the fresh artifacts
    produced = utcnow()
    produced = produced  # build finished now; source_git = HEAD at build time
    try:
        copy_artifacts(BUILD_DIR, produced, "smc", git_head(), quiet)
    except Exception as e:
        if not quiet:
            print(f"engine-map: publishing SMC output failed ({e})")
        return False
    # the build dir is scratch - remove it on success (kept on failure for
    # diagnostics)
    shutil.rmtree(BUILD_DIR, ignore_errors=True)
    if not quiet:
        print("engine-map: SMC regeneration complete (fresh artifacts published)")
    return True


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--smc", action="store_true",
                      help="full regeneration via the WSL show-my-code toolchain")
    mode.add_argument("--copy-only", action="store_true",
                      help="re-copy from the source dir (no SMC run)")
    ap.add_argument("--source", default=None,
                    help="source artifact dir (default: .show-my-code/)")
    ap.add_argument("--refresh", action="store_true",
                    help="no copying: re-hash committed artifacts, update copied_at")
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args()

    if args.refresh or not (args.smc or args.copy_only):
        # --refresh (also the default): hash-check only, never destroys.
        if not MANIFEST.exists() or not (OUT / "map-viewer.html").exists():
            if not args.quiet:
                print("engine-map: artifacts or manifest missing - run "
                      "scripts/engine-map-regen.py --smc (or --copy-only) to "
                      "bootstrap; NOT auto-bootstrapping from a ledger regen")
            return 0
        m = json.loads(MANIFEST.read_text(encoding="utf-8"))
        drifted = []
        for name, meta in (m.get("artifacts") or {}).items():
            p = OUT / name
            if not p.exists():
                drifted.append(f"{name} (missing)")
            elif sha256_of(p) != meta.get("sha256"):
                drifted.append(f"{name} (hash drift)")
        m["copied_at"] = utcnow()
        m["last_refresh"] = {"at": m["copied_at"], "drift": drifted}
        MANIFEST.write_text(json.dumps(m, indent=2) + "\n", encoding="utf-8")
        # always one honest line (the make-milestones.py hook prints it)
        print("engine-map: refresh ok" +
              (f" - DRIFT: {', '.join(drifted)}" if drifted else " (no drift)"))
        return 0

    src = Path(args.source) if args.source else DEFAULT_SRC
    if not src.exists():
        print(f"engine-map: source dir {src} does not exist", file=sys.stderr)
        return 1

    if args.smc and run_smc(args.quiet):
        return 0
    if args.smc:
        print("engine-map: SMC mode failed - falling back to copy mode "
              "(reason printed above; artifact freshness recorded honestly)")

    # copy mode (explicit, or SMC fallback)
    if not all((src / n).exists() for n, _ in ARTIFACT_MAP):
        missing = [n for n, _ in ARTIFACT_MAP if not (src / n).exists()]
        print(f"WARNING: source artifacts missing: {missing} - copying what exists")
    mtimes = [src.stat().st_mtime for n, _ in ARTIFACT_MAP if (src / n).exists()]
    produced = (datetime.datetime.fromtimestamp(max(mtimes),
                datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
                if mtimes else None)
    # source_git stays null in copy mode: the pilot artifacts' producing git is
    # unknown - honest absence, never invented. An existing SMC manifest's
    # source_git is NOT carried over (different artifacts).
    copy_artifacts(src, produced, "copy", None, args.quiet)
    return 0


if __name__ == "__main__":
    sys.exit(main())

# CF-S54: agent-facing graph refresh
import subprocess
subprocess.run([r"C:\\Users\\Guilherme\\AppData\\Roaming\\Python\\Python313\\Scripts\\graphify.exe", "update", "C:/Users/Guilherme/AppData/Local/hermes/projects/compute-fund", "--no-cluster"], capture_output=True, timeout=300)
