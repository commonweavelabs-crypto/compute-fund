// GUI 12/17 — the maintainers' stack: the open tools that work together to run Qwen 4
// locally. Owner = the system (maintainer) account, same as platform-curated rows.
// Idempotent: re-running updates the item list and keeps the flag, never adds stones.
import { createStack, getStack, addItem, removeItem, setFeatured, stackItems, stackNotes } from "../app/lib/stacks";
import { db } from "../app/lib/db";

const OWNER = "usr_32d32a76015647f891d3"; // CommonWeave Labs System
const TITLE = "Run Qwen 4 on one 16 GB GPU";
const SLUG_HINT = "run-qwen-4-on-one-16-gb-gpu";
const CLAIM = "The open tools that work together to run Qwen4-35B-A3B on a single 16 GB consumer GPU: the open-weights model, its quantized builds, the engines that serve it, and the agent you talk to. Maintainers' stack, being benchmarked on one RTX 5070 Ti; measured results get recorded here.";
const ITEMS = [
  "qwen4-35b-a3b",   // the open-weights model
  "huggingface-hub",// where the files come from
  "unsloth",         // the GGUF builds most people run
  "model-optimizer", // NVIDIA's tool behind the NVFP4 builds
  "llama-cpp",       // engine: GGUF
  "ollama",          // easiest runner
  "basalt",          // engine: NVFP4 on Blackwell cards
  "strata",          // one-click launcher
  "sglang",          // serving many requests
  "vllm",            // serving many requests
  "hermes-agent",     // the agent you talk to through
];

const existing = db.prepare("SELECT id FROM stacks WHERE slug LIKE ? ORDER BY at LIMIT 1").get("%-" + SLUG_HINT) as { id: string } | undefined;
const stack = existing ? getStack(existing.id)! : createStack(OWNER, TITLE, CLAIM, ITEMS);
if (!existing) {
  // keep the readable route slug
  db.prepare("UPDATE stacks SET slug = ? WHERE id = ?").run(stack.id.slice(4) + "-" + SLUG_HINT, stack.id);
}
const have = new Set(stackItems(stack.id).map(i => i.slug));
for (const slug of ITEMS) if (!have.has(slug)) addItem(stack.id, OWNER, slug);
for (const slug of have) if (!ITEMS.includes(slug)) removeItem(stack.id, OWNER, slug);
setFeatured(stack.id, true);
const s = db.prepare("SELECT slug, featured FROM stacks WHERE id = ?").get(stack.id) as { slug: string; featured: number };
console.log("stack:", s.slug, "| featured:", s.featured, "| items:", stackItems(stack.id).length, "| notes:", stackNotes(stack.id).length);
