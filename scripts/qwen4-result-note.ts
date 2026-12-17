// GUI 12/17 — record the measured Qwen 4 result on the maintainers' stack (a real,
// person-checked measurement from docs/ops/QWEN4-LOCAL-BENCHMARK.md; not a stone).
import { getStack, addStackNote, stackNotes } from "../app/lib/stacks";
import { db } from "../app/lib/db";

const OWNER = "usr_32d32a76015647f891d3";
const stack = getStack("50ea559393df6-run-qwen-4-on-one-16-gb-gpu")!;
db.prepare("UPDATE stacks SET claim = ? WHERE id = ?").run(
  "The open tools that work together to run Qwen4-35B-A3B on a single 16 GB consumer GPU: the open-weights model, its quantized builds, the engines that serve it, and the agent you talk to. Maintainers' stack. Measured on one RTX 5070 Ti: about 180 to 270 tokens per second with Basalt and its NVFP4 build; results in the notes.",
  stack.id);
const NOTE = "Measured by the maintainers on an RTX 5070 Ti (16 GB) with 64 GB of RAM, 2026-12-17. Basalt 0.8.0 with its NVFP4 build of Qwen4-35B-A3B: 177 to 269 tokens per second on 400-token answers, first token in about 0.2 s, 10.9 GB on the card, the rest in system RAM, nothing read from the SSD during generation. The same model as an Unsloth UD-Q4_K_XL file in llama.cpp gave 29 to 33 tokens per second in the one configuration tried. Spot checks came out right (bat-and-ball problem, a Python merge function, identity). Full record with file checksums: docs/ops/QWEN4-LOCAL-BENCHMARK.md in the platform repository.";
if (!stackNotes(stack.id).some(n => n.body.startsWith("Measured by the maintainers on an RTX 5070 Ti"))) addStackNote(stack.id, OWNER, NOTE);
console.log("notes on stack:", stackNotes(stack.id).length, "| claim updated:", (db.prepare("SELECT claim FROM stacks WHERE id = ?").get(stack.id) as { claim: string }).claim.slice(-90));
