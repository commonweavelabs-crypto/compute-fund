# Qwen4-35B-A3B on this machine: measured results (2026-12-17)

Machine: NVIDIA RTX 5070 Ti (16 GB), 64 GB system RAM, AMD Ryzen 7 3700X (AVX2, no AVX-512),
Windows 11, driver 621.47. Numbers below are our own measurements on this machine, not
community or vendor benchmarks.

## What was tested

| Route | File | Engine | Measured generation speed |
|---|---|---|---|
| Fast (chosen) | `jesdga/Qwen4-35B-A3B-Basalt` NVFP4 pack, 34.38 GB | Basalt 0.8.0 | 177 to 269 tokens/s on 400-token answers (engine-reported 193 to 292); first token in about 0.2 s |
| Standard | `unsloth/Qwen4-35B-A3B-GGUF` UD-Q4_K_XL, 36.2 GB | llama.cpp b13368, CUDA 13.5 | 29 to 33 tokens/s in the first configuration tried (layers 24 to 39 experts on CPU, 12 threads) |

The Standard route was measured once with one offload configuration, not tuned to its
maximum. The Fast route is about six times faster in these runs and is the one in use.

## Quality checks (Fast route, outputs read by a person)

- Bat-and-ball problem: correct (5 cents), with the check shown.
- Python merge function: correct two-pointer merge, typed, documented, with tests.
- Identity: "Qwen, a large language model developed by Alibaba Group", and it stated
  it cannot see the web or other computers unless a tool provides them.

These are spot checks, not a benchmark suite. The NVFP4 pack stores the routed experts in
four bits; Basalt's own published tests report high agreement with the full model on code
and reasoning and lower agreement in non-English writing.

## Where the model lives while running (Basalt, Fast route)

- 10.9 GB of weights on the graphics card.
- 8.7 GB of experts in system RAM, plus the 10.7 GB lookup table in RAM.
- 0 GB read from the SSD during generation (the SSD is only read once, at load).
- Loads in about 100 seconds from the SSD.

## Settings in use

`basalt serve Qwen4-35B-A3B-NVFP4.basalt --alias qwen4 --port 8090 --host 127.0.0.1 --kv int8
--max-context 131072 --ple-io ram --vision dynamic --idle-unload 900 --min-free-vram-mib 12800`

- Context: 131,072 tokens, cache stored in 8 bits.
- The model unloads after 15 idle minutes and reloads on the next message.
- It loads only when at least 12.8 GB of graphics memory is free, so it does not take
  the card from ComfyUI or a game that is holding it; requests then get a busy answer.
- Uncensored ("abliterated") variants were not downloaded or used.

## File integrity

SHA-256 of every downloaded file matched the checksum Hugging Face publishes:

- NVFP4 pack: `09bc931b1a7b8e2544fcc2b9d8c567f72e778fd4b4cbad0d7c21f7a74e3d07c0`
- GGUF shard 1: `df7f699db92f4950ec820c89925eb40d912ea6a4c3f0388610b37ffe8a9421e6`
- GGUF shard 2: `419b93856e79a6f2338160d98d3b6b75042c57786af92c3010405b7b808dc4b4`
- Basalt 0.8.0 Windows archive: `2fdcc6b2a0644152b075539fbabb11671398afb20a45163283024eed8b5a26bd`

## Sources and their age

- Model: `Qwen/Qwen4-35B-A3B` (Apache-2.0, official Qwen release); the Basalt pack is
  built from it.
- Engine: `jesdga95/basalt` (MIT, about 7.9k stars, created 2026-10-06, mainly one
  maintainer).
- GGUF builds: `unsloth` (Apache-2.0); engine `ggml-org/llama.cpp` (MIT).
- No system-wide CUDA install was needed: two NVIDIA library files shipped with the
  llama.cpp release sit beside the engine.

## Not done

- DeepSeek V4.1 Flash was not run: its smallest public build is about 233 GB.
- The idle unload and the graphics-memory guard were configured from the engine's own
  documentation and were not observed firing during this session.
