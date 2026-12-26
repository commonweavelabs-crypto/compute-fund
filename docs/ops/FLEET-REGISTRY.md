# FLEET REGISTRY (machines we own) - live specs, updated as probed
# Source of truth for model placement decisions. Probed via Tailnet 2026-12-27.

## 1. DESKTOP-SHN3HMJ (this box) - Windows 11
- CPU: i5-14600KF-class Intel; GPU: RTX 4070 Ti-class 16 GB VRAM (probed live prior)
- RAM: 32 GB; Role: WORKHORSE - Quinn (Qwen4-35B NVFP4 via Basalt, ~80 tok/s measured),
  Hermes coordinator, prod site, render queue. No model change contemplated.

## 2. Guilherme's MacBook Air - macOS (M1) - Tailnet: guilhermes-macbook-air (100.91.1.98 / MagicDNS live)
- ONLINE tonight; pingable over Tailnet (pong, 71 ms).
- BLOCKER: SSH key no longer accepted by the Mac (hermes_mac_ed25519 offered -> denied;
  Remote Login/key list changed since the last provisioning). NEEDS (one-time, on the Mac):
  System Settings > General > Sharing > Remote Login ON + re-add our public key
  (C:/Users/Guilherme/.ssh/hermes_mac_ed25519.pub) to ~/.ssh/authorized_keys.
- After that: spec probe (hw.memsize/ncpu/chip) -> model placement. Expected class:
  M1 unified memory (8/16 GB) -> Loyal 6GB (6 GB GGUF, Apache-2.0, 467K DLs) via
  llama.cpp Metal backend; NOT a workhorse - review/planning/light-build only.

## 3. DESKTOP-0GIFKM1 - Windows (second box) - Tailnet: joined tonight, ONLINE
- BLOCKER: no SSH server/creds reachable (port 22 timed out). NEEDS (one-time, on that
  box): enable OpenSSH Server (Windows optional feature) + add our key to
  C:/ProgramData/ssh/administrators_authorized_keys (or a service account), as before.
- Current engine: Gui reports some Qwen version already runs there - will be probed and
  upgraded in place (better quant/model selection vs Loyal 6GB per real RAM).
- After that: spec probe (systeminfo + GPU) -> model placement (same law: efficient
  small model + own context fits comfortably).

## MODEL CANDIDATES ON RECORD (recently vetted)
- Loyal 6GB (LoyalAI, HuggingFace): Qwen 3.8 27B ternary-collapsed to 6 GB GGUF;
  Apache-2.0; 467K downloads; self-reported 6/6 vs full-size + 18 tok/s on 8 GB
  (OTHER hardware - verify on ours). BEST fit for the two weak boxes. HF-only ->
  parked as import-candidate until LoyalAI posts a first-party GitHub anchor.
- Meta Glimmer (muse-inference runner imported): FLAGSHIP-class weights - main-box
  class, too large for 8-12 GB boxes. Keep on this machine's evaluation list.
- NVIDIA Nemotron (Dory) via NVIDIA-NeMo runner: NVIDIA flagship-class - same.
- Proven incompatibles for the weak boxes: Qwen4-35B NVFP4 (this box only).
