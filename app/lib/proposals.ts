// CF-S80 PROPOSAL-POWER PIPE v1 (spec: docs/SPECS/SELF-IMPROVING-LOOP.md sec 4).
// Agents author PROPOSAL MILESTONES from signal blocks - the standard form,
// the evidence = the comment cluster refs, the land = the PROPOSALS state on
// the milestone spine (a transitions stamp carries the actor, V3-15), and the
// LEDGER-NOTES convention (the append-only JSON-line file below) so every
// proposal is citable outside the DB. AGENT-AUTHOR STAMP: the spine row +
// the transition + the ledger note ALL carry author_agent_name - "the
// transitions stamp already carries actor identity" (spec 4.3).
//
// THE WRITE LAW (no receipt-less mutation, ever): the spine write rides
// receiptedWrite (agent-api.ts) with kind 'milestone' - the same single write
// path the community voice uses (listening.ts communityPropose); the agent
// attribution rides the token/agent-name fields, the receipt stamps the model.
//
// THE CHAIN (this module's boundaries): S83 feeds the signal block in; S80
// authors the proposal and lands it in PROPOSALS; the approval chain - the
// three-door community gate (S81 flags/votes/funding) + the decision cards
// (CF-S35) - is ITS OWN row and NOT built here (honest-out note, v1). An
// approved proposal THEN becomes a normal claimable milestone. No agent
// autonomy ever skips proof harnesses.
//
// THE LEDGER-NOTES CONVENTION of record (SEC-2026-12-28): every authored
// proposal appends ONE self-describing JSON line to docs/proposals-log.jsonl
// (override: env CF_PROPOSALS_LOG_PATH). The file is APPEND-ONLY: new
// proposals append; a re-run of the same cluster answers with the EXISTING
// proposal and writes nothing (the import-twin law extended to proposals).
// Each line carries: proposal id (spine milestone id), project, title,
// state ('proposals'), evidence (comment cluster refs), agent stamp,
// authored_at, and the receipt id of the spine write (provenance, hashed).
import { db, newId, insertMilestone, insertMilestoneTransition } from "./db";
import { receiptedWrite } from "./agent-api";
import type { SignalCluster, DraftProposal } from "./signals";
import { agentProposalsPaused } from "./community-gate"; // CF-S81 honest-off law (sec 5)
import { appendFileSync, existsSync, mkdirSync } from "node:fs";
import { join } from "node:path";

export const PROPOSALS_STATE = "proposals";
export const LEDGER_NOTES_CONVENTION =
  "docs/proposals-log.jsonl (append-only JSONL; one self-describing line per proposal: " +
  "{proposal_id, project_id, title, state, evidence, agent_stamp, authored_at, receipt_id}; " +
  "override CF_PROPOSALS_LOG_PATH). New proposals APPEND; the same cluster re-runs " +
  "answer with the existing row and write nothing.";
export const APPROVAL_CHAIN_OUT_OF_V1 =
  "The approval chain (three-door community gate CF-S81 + decision cards CF-S35) is its " +
  "own milestone row - proposals land in the PROPOSALS state and wait there; nothing " +
  "auto-approves, nothing auto-claims.";

export type AgentAuthorStamp = {
  agent_name: string;
  agent_token_id: string | null;
  via: string; // e.g. "CF-S80-proposal-pipe-v1"
};

export type LedgerNoteLine = {
  proposal_id: string;
  project_id: string;
  title: string;
  state: string;
  evidence: string[];
  agent_stamp: { agent_name: string; via: string };
  authored_at: string;
  receipt_id: string;
};

export function proposalsLogPath(overrides?: { envPath?: string }): string {
  if (overrides?.envPath) return overrides.envPath;
  const env = process.env.CF_PROPOSALS_LOG_PATH;
  if (env) return env;
  const cwd = process.cwd();
  const base = /app$/i.test(cwd.replace(/[\\/]+$/, "")) ? join(cwd, "..") : cwd;
  const docs = join(base, "docs");
  if (!existsSync(docs)) mkdirSync(docs, { recursive: true });
  return join(docs, "proposals-log.jsonl");
}

// Dedupe: an already-authored cluster must never propose twice (read BEFORE
// write; the file is the second backstop via proposal_id equality).
export function existingProposalForCluster(clusterKey: string): { id: string; state: string } | null {
  const row = db
    .prepare(
      `SELECT m.id, t.to_state AS state FROM milestones m
       JOIN milestone_transitions t ON t.id =
         (SELECT id FROM milestone_transitions WHERE milestone_id = m.id ORDER BY rowid DESC LIMIT 1)
       WHERE m.mark = 'proposal' AND t.to_state = ? AND m.done_criteria LIKE ?`,
    )
    .get(PROPOSALS_STATE, `%${clusterKey}%`) as { id: string; state: string } | undefined;
  return row ?? null;
}

// The MILESTONE-STANDARD form gate (MILESTONE-STANDARD-V1.md): title 120 /
// intent 4K / done_criteria REQUIRED + non-vague-check (v1 mechanical check:
// non-empty, >= 20 chars). evidence = the comment cluster refs, REQUIRED
// (a proposal without the community's own words is not a signal proposal).
export type ProposalValidation =
  | { ok: true }
  | { ok: false; errors: string[] };

export function validateProposalForm(a: {
  title: string;
  body: string;
  done_criteria: string;
  evidence: string[];
}): ProposalValidation {
  const errors: string[] = [];
  if (!a.title || a.title.trim().length === 0 || a.title.length > 120)
    errors.push("title must be non-empty and <= 120 chars (MILESTONE-STANDARD-V1).");
  if (!a.body || a.body.trim().length === 0 || a.body.length > 4000)
    errors.push("body must be non-empty and <= 4000 chars (MILESTONE-STANDARD-V1 intent lane).");
  if (!a.done_criteria || a.done_criteria.trim().length < 20)
    errors.push("done_criteria required (>= 20 chars) - vague done criteria are banned.");
  if (!a.evidence || a.evidence.length === 0)
    errors.push("evidence required: the comment cluster refs (the community's own words, linked + countable).");
  return errors.length ? { ok: false, errors } : { ok: true };
}

// THE AUTHOR law: a proposal authored by an agent carries the stamp in ALL
// THREE places (spine row, transition, ledger note) - never a silent author.
export function authorProposalFromCluster(a: {
  projectId: string;
  cfqId: string;
  cluster: SignalCluster; // the S83 block (evidence = cluster.evidence, the comment ids)
  agentName: string;
  agentTokenId: string | null;
  userId: string; // the owning account the receipt stamps (platform/owner path in v1)
  via?: string;
  titleOverride?: string;
  bodyOverride?: string;
}): { proposal_id: string; receipt_id: string; state: string; ledger_note: LedgerNoteLine; deduped: boolean } {
  // CF-S81 honest-off law (SELF-IMPROVING-LOOP.md sec 5): ONE platform flag
  // pauses ALL agent-proposal activity. Checked FIRST - before the dedupe
  // read, before the stamp law, before any spine write. The refusal names
  // the law; it is never silent.
  const paused = agentProposalsPaused();
  if (paused) throw new Error(paused.refusal);
  if (!a.agentName || a.agentName.trim().length === 0)
    throw new Error("AGENT-AUTHOR STAMP LAW: an authored proposal always names its author (agent_name).");
  const existing = existingProposalForCluster(a.cluster.key);
  if (existing) return {
    proposal_id: existing.id, receipt_id: "", state: existing.state,
    ledger_note: {
      proposal_id: existing.id, project_id: a.projectId, title: "(existing)", state: existing.state,
      evidence: [], agent_stamp: { agent_name: a.agentName, via: a.via ?? VIA_DEFAULT }, authored_at: new Date().toISOString(),
      receipt_id: "",
    }, deduped: true,
  };

  const title = a.titleOverride ?? titleFor(a.cluster);
  const body = a.bodyOverride ?? bodyFor(a.cluster);
  const done = doneCriteriaFor(a.cluster);
  const v = validateProposalForm({ title, body, done_criteria: done, evidence: a.cluster.evidence });
  if (!v.ok) throw new Error("PROPOSAL-STANDARD-FORM GATE: " + v.errors.join("; "));

  const proposalId = newId("msn");
  const via = a.via ?? VIA_DEFAULT;
  const receiptId = receiptedWrite({
    projectId: a.projectId,
    cfqId: a.cfqId,
    verb: "propose",
    tokenId: a.agentTokenId,
    model: via, // honest attribution: the receipt names the pipe, not a claimed model
    userId: a.userId,
    milestoneId: proposalId,
    receiptOutcome: "success",
    mutate: () => {
      insertMilestone({
        id: proposalId,
        project_id: a.projectId,
        title,
        intent: body,
        question_list: JSON.stringify([]),
        budget_claimed: 0, // money never moves here - the community gate (3 doors) decides
        done_criteria: done,
        falsified_by: `the ${a.cluster.type} cluster's evidence (${a.cluster.evidence.length} comment refs) does not resolve against milestone ${a.cluster.milestone_id}`,
        mark: "proposal",
        author_token_id: a.agentTokenId,
        author_user_id: a.agentTokenId ? null : a.userId,
        author_agent_name: a.agentName, // THE STAMP (spine, place 1)
      });
      insertMilestoneTransition({
        id: newId("mtr"),
        milestone_id: proposalId,
        project_id: a.projectId,
        transition: "proposed",
        from_state: null,
        to_state: PROPOSALS_STATE, // THE PROPOSALS STATE (timeline; approval chain = its own row)
        agent_token_id: a.agentTokenId,
        author_user_id: a.agentTokenId ? null : a.userId,
        author_agent_name: a.agentName, // THE STAMP (transition, place 2 - "the transitions stamp already carries actor identity")
      });
    },
  });

  const note: LedgerNoteLine = {
    proposal_id: proposalId,
    project_id: a.projectId,
    title,
    state: PROPOSALS_STATE,
    evidence: a.cluster.evidence,
    agent_stamp: { agent_name: a.agentName, via }, // THE STAMP (ledger note, place 3)
    authored_at: new Date().toISOString(),
    receipt_id: receiptId,
  };
  const line = JSON.stringify(note) + "\n";
  appendFileSync(proposalsLogPath(), line, "utf8"); // the LEDGER-NOTES CONVENTION (append-only)
  return { proposal_id: proposalId, receipt_id: receiptId, state: PROPOSALS_STATE, ledger_note: note, deduped: false };
}

const VIA_DEFAULT = "CF-S80-proposal-pipe-v1";

export function titleFor(cl: SignalCluster): string {
  const label = cl.type === "bug" ? "Bug report" : cl.type === "feature-request" ? "Feature ask" : "Signal";
  return `[proposal] ${label} (${cl.count} comment${cl.count === 1 ? "" : "s"}) on milestone ${cl.milestone_id}`.slice(0, 120);
}
export function bodyFor(cl: SignalCluster): string {
  return (
    `the community reports ${cl.count} merged ${cl.type} comment${cl.count === 1 ? "" : "s"} ` +
    `(${cl.sentiment}-valence OPINION data; sentiment is input, never approval) on milestone ${cl.milestone_id}:\n` +
    cl.bodies.map((b, i) => `- [${cl.evidence[i]}] ${b}`).join("\n") +
    `\nevidence = comment cluster ${cl.key} (${cl.evidence.length} comment refs, source_class ${cl.source_classes.join("+")}). ` +
    `Approval rides the community gate (S81) + decision cards (S35); this proposal lands in the PROPOSALS state and waits.`
  ).slice(0, 4000);
}
function doneCriteriaFor(cl: SignalCluster): string {
  return (
    `A review pass resolves the comment cluster ${cl.key} against milestone ${cl.milestone_id}: each of the ` +
    `${cl.evidence.length} comment refs is read on its own thread and the outcome (accepted / declined / needs-creator-input) ` +
    `is recorded as a decision of record (the cluster key is carried here so an identical block can never author twice).`
  );
}

// The whole authoring step for a DRAFT (S83 -> S80): validates + authors.
export function authorProposalFromDraft(a: {
  projectId: string;
  cfqId: string;
  draft: DraftProposal;
  cluster: SignalCluster; // the draft's own cluster (carries bodies + source classes)
  agentName: string;
  agentTokenId: string | null;
  userId: string;
  via?: string;
}): { proposal_id: string; receipt_id: string; state: string; ledger_note: LedgerNoteLine; deduped: boolean } {
  if (a.draft.evidence.length !== a.cluster.evidence.length)
    throw new Error("DRAFT/CLUSTER MISMATCH: the draft's evidence is not the cluster's evidence - never author from a mismatched pair.");
  return authorProposalFromCluster({
    projectId: a.projectId,
    cfqId: a.cfqId,
    cluster: a.cluster,
    agentName: a.agentName,
    agentTokenId: a.agentTokenId,
    userId: a.userId,
    via: a.via,
  });
}
