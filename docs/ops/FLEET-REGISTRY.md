# FLEET REGISTRY — Gui's Machines (LIVE ROLES + LIMITS)
Last updated: 2026-12-27 (post M1-audit). READ THIS BEFORE ASSIGNING WORK.
Rule: assign by ROLE, not by machine availability. This file is the source of truth.

## 1. DESKTOP-SHN3HMJ (this Windows box) — THE WORKHORSE
- Specs: RTX-class 16GB discrete GPU, 32GB RAM, i5 14600KF-class CPU.
- Runs: Quinn (Qwen4-35B NVFP4 @ ~80 tok/s, engine on D:\tools\basalt-v0.8.0,
  pack D:\models\qwen4-basalt, idle-unload 15min), Hermes coordinator (default
  profile), prod compute-fund site (:8873), the qwen-milestone-driver v5.1,
  ComfyUI render lane (GPU-parked for Leah scripts), Vulkan toolchain (partial).
- BEST FOR: agent builds w/ full tool access, renders, long-ctx coordinator work,
  heavy coding, the platform itself.
- LIMITS: do NOT restart Quinn w/o consent law; GPU-parked work waits for free
  GPU windows; no cross-boot task spawning via SSH onto other boxes (SSH-spawned
  children die on session end on REMOTE Windows — use scheduled tasks instead).

## 2. DESKTOP-0GIFKM1 (second Windows box) — MODEL SERVER / ROUTER
- Specs: Ryzen 7 6800H, 27.7GB RAM total (~12-40GB free varies), Radeon iGPU ONLY
  (no NVIDIA), Windows 11 Pro, 40GB free disk.
- Runs: llama-swap router @ 127.0.0.1:8080 (system SCHEDULED TASK, survives
  reboots) with: qwen38-27b-iq3s, qwen38-27b-q4km, k2-7b-q4km, k2-3p7b-q4km,
  loyal-6gb (6.2GB, our patched build in C:\Users\Guilherme\loyal\bin);
  served to the Tailnet via `tailscale serve --https=443 http://127.0.0.1:8080`
  → https://desktop-0gifkm1.tail6989bf.ts.net (works, verified LIVE).
- SSH: port 22 OPEN, key = C:/Users/Guilherme/.ssh/hermes_mac_ed25519,
  user guilherme (fully usable - set up 12/27).
- BEST FOR: bulk inference bursts (second-opinion reviews, verification passes,
  batch classification), independent compute lane while Quinn builds.
- LIMITS: ~3 tok/s CPU on the 27B-class (unusable interactive; fine for overnight
  batches); Vulkan fast-lane pending SDK install (SDK 1.4.304.1 installer
  repeatedly dissolves - remaining attempt = 7-Zip extraction of the payload, or
  drop the vulkan lane entirely and keep CPU batches); no NVIDIA -> no CUDA.

## 3. Guilherme's MacBook Air (M1) — BUILD AGENT / PEER, NOT AN ORACLE
- Specs: Apple M1, 16GB unified memory, macOS 27.3.1; Hermes API server on
  :8642 (peer 'mac' registered in our .env as HERMES_PEER_MAC_KEY).
- Access: `hermes peer dm mac "..."` — full agent turn w/ tools, persistent
  Bot Chat session. NO SSH needed (key was wiped on reinstall; do NOT re-add).
- Runs: Hermes default profile (glm-5.3-flash cloud brain = its "worker" lane);
  loyal profile (loyal-6gb local via Metal, ALL 66 layers on GPU, llama-server
  launchd on :8091 @ 64K ctx, ~3.3-4 tok/s BASELINE CEIL ~8-10 hard chip limit);
  cmake/brew/clang toolchain; vision via local Ollama qwen3-vl:8b (pulled 12/27).
- BEST FOR: macOS-specific builds (it compiled the patched llama.cpp solo),
  sandbox/workspace for untrusted tools, downloads/transcriptions, backup+sync
  mirror, monitor that reports problems, Mac-release builds, patient batch work
  (NOT interactive chat).
- LIMITS: memory bandwidth ~68GB/s = LLM ceiling ~8-10 tok/s even optimal ->
  NEVER promote for interactive chat (Gui verdict 12/27: "useless at 3-4 tok/s");
  16GB unified -> 6.2GB model + KV + macOS = ~4.5GB headroom, watch swap churn;
  DON'T run vision-pulls or big downloads concurrent with chat (swapped to disk
  once, 0.09 tok/s collapse); laptop = goes to sleep, online intermittently.
- Bots living there: Loyal (@Cid2027_bot handle, renamed cosmetic pending),
  default Hermes.

## 4. CLOUD TIER (not local)
- Ollama cloud (kimi-k3, glm-5.2/5.3), gateway-hosted models — fast, metered.
- BEST FOR: interactive chat tier, planning, reviews where speed matters.
- LIMITS: cost/limits metered; the ollama-cloud 429 cron bug persists (bd75db).

## ASSIGNMENT RULES (Gui orders, distilled)
- Interactive chat -> cloud tier or Quinn. NEVER the M1's local model.
- Overnight/batch verification -> box 2 (llama-swap models) or M1 (patient).
- macOS work -> peer dm mac (one well-scoped package per message; not
  conversational steering - peer DMs are single-turn).
- Heavy agent builds -> this box (Quinn + subagent pool).
- Vision (images) -> local qwen3-vl:8b (either box).
- New hardware wishlist for inference: discrete NVIDIA machine, not Apple.

## PENDING THREADS
- Box-2 Vulkan fast lane: SDK binary payload extraction via 7-Zip next; if the
  extracted headers+glslc route fails too, DROP the vulkan lane (Gui approved
  sparing use of the local models anyway).
- Loyal (M1) role finalized as PATIENT-WORK only; server stays up on 8091.
