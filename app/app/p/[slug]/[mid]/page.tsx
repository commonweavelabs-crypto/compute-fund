// CF-S31 step 1: the milestone full page (spec V3-20,
// MILESTONE-TRANSIT-AGENT-SPEC.md, main tree): every milestone gets its own
// page - the full receipt chain, the comment stack + digest slot, the state
// history, and the RUN TIME + TOKENS stamps. Reached from the milestone card
// panel via OPEN FULL PAGE; the CF-S28 listening space embeds these pages.
//
// The page is a CONSUMER, never a second implementation (modular law):
// receipts = the CF-S24 spine (db.receiptsForMilestone, agent name joined),
// history = the milestone_transitions spine (db.milestoneHistoryFor, rowid =
// the true sequence), comments = the CF-S29 spine (lib/comments), stamps =
// the CF-S34 ONE SOURCE (db.milestoneRuntimeStamps + db.milestoneSpendRollup),
// ids resolve against BOTH canonical domains - the protocol spine OR the
// ledger (lib/milestones; the same one-source law the CF-S24 gateway binding
// uses). An id that exists in neither is a 404: rows are never invented.
//
// HONEST SLOTS recorded on the row: output EMBEDS (docs/images/3D/video) ride
// the R3 artifact rail (row R3, not yet built - refs render as recorded, never
// fake embeds), the AI digest rides CF-S30, the comment composer is the CF-S28
// voice surface - this page renders the permanent public thread only (V3-19).
//
// cacheComponents law (the p/[slug] pattern): instant=false + top-level
// headers()/connection() awaits make this a single runtime pass per request -
// served at request time (the dynamic law), never prerendered at build time.
import { headers } from "next/headers";
import { connection } from "next/server";
import { notFound } from "next/navigation";
import type { Metadata } from "next";
import type { CSSProperties } from "react";
import {
  db,
  milestoneStationFor,
  milestoneHistoryFor,
  receiptsForMilestone,
  milestoneRuntimeStamps,
  milestoneSpendRollup,
} from "../../../../lib/db";
import { milestonesFor } from "../../../../lib/milestones";
// CF-S86: the skill-tag chips on the card (typed records, ONE SOURCE read).
import { skillTagsFor } from "../../../../lib/skill-tags";
import { milestoneCommentsFor } from "../../../../lib/comments";
// CF-S81 step 2: the community gate (spec SELF-IMPROVING-LOOP.md sec 4/5) -
// the lib IS the ONE SOURCE: this server component renders the payload, it
// never re-evaluates a door.
import { evaluateProposal } from "../../../../lib/community-gate";
import { currentUser } from "../../../../lib/auth";

export const instant = false;

// CF-S75 RECEIPT-SHARE ARTIFACTS (Gui 12/28 gate 4: organic-first, receipts
// are citation gold): every DONE milestone gets its own shareable card on
// THIS route - og:title / og:description in the press-release framing (what
// shipped, the proof link, the falsifier verdict) + a canonical URL. The
// metadata is a consumer over the SAME resolution the page body uses (pubproj
// laws + the dual id domains) - never a second lookup law. Canonical/OG law
// consistent with the noindex law: the card adds indexing-friendly tags for
// PUBLIC milestones only; unknown/takedown-hidden/draft-to-strangers pages
// return no metadata at all (notFound in the body carries the same verdict).
const META_BASE = "https://computefund.dev";
const clamp = (s: string, n = 197): string => (s.length > n ? `${s.slice(0, n)}…` : s);

function pressReleaseDesc(parts: {
  what: string; proof: string | null; verdict: string;
}): string {
  const chunk = (label: string, v: string | null) => (v ? ` ${label} ${clamp(v, 140)}.` : "");
  return (
    `What shipped:${clamp(parts.what, 120)}.${chunk("Proof:", parts.proof)}` +
    ` Falsifier verdict: ${clamp(parts.verdict, 160)}`
  );
}

export async function generateMetadata({
  params,
}: {
  params: Promise<{ slug: string; mid: string }>;
}): Promise<Metadata> {
  await connection();
  const { slug, mid } = await params;
  try {
    // Same pubproj laws as the body: unknown/takedown-hidden -> no metadata.
    const project = db
      .prepare("SELECT id, slug, name, status, hidden_at, owner_id FROM projects WHERE slug = ?")
      .get(slug) as
      | { id: string; slug: string; name: string; status: string | null; hidden_at: string | null; owner_id: string | null }
      | undefined;
    if (!project || project.hidden_at) return {};
    if (project.status === "draft") {
      const user = await currentUser();
      if (!user || (user as { id: string }).id !== project.owner_id) return {};
    }
    const station = milestoneStationFor(String(project.id), mid) as Record<string, unknown> | undefined;
    const ledgerRow = milestonesFor(slug)?.rows.find((r) => r.id === mid);
    if (!station && !ledgerRow) return {};

    const title = (station?.title as string) ?? ledgerRow?.title ?? mid;
    const url = `${META_BASE}/p/${slug}/${mid}`;

    // Press-release framing ONLY for done milestones; anything else keeps a
    // plain share card (the row's law: every DONE milestone, not every row).
    const isDone =
      (station ? String(station.to_state ?? station.state ?? "") : "") === "delivered" ||
      (!station && ledgerRow?.status === "done");
    if (!isDone) {
      return {
        title: `${title} — ${project.name} · Compute Fund`,
        description: clamp((station?.intent as string) ?? ledgerRow?.note ?? title, 200),
        alternates: { canonical: url },
        openGraph: {
          type: "article", title, url, siteName: "Compute Fund",
          description: clamp((station?.intent as string) ?? ledgerRow?.note ?? title, 200),
        },
        twitter: { card: "summary", description: clamp((station?.intent as string) ?? ledgerRow?.note ?? title, 200), title },
      };
    }

    // The proof: the latest recorded proof ref (station) or the ledger's own
    // proof links (the manual path) - never an invented link.
    let proofLabel: string | null = null;
    if (station?.proof_url) proofLabel = String(station.proof_url);
    else if (ledgerRow && ledgerRow.proof.length > 0)
      proofLabel = ledgerRow.proof[0].url;
    else if (station) {
      const hist = milestoneHistoryFor(mid);
      const closed = [...hist].reverse().find((t) => String(t.proof_url ?? ""));
      if (closed) proofLabel = String(closed.proof_url);
    }
    const what = (station?.intent as string) ?? ledgerRow?.note ?? title;
    const verdict = station
      ? String(station.falsified_by ?? "")
        ? `no falsification on record (criterion: ${clamp(String(station.falsified_by), 110)})`
        : "delivered; no falsifier was named"
      : "done per the ledger, proof links attached";
    const description = pressReleaseDesc({ what, proof: proofLabel, verdict });
    const ogTitle = `Shipped: ${clamp(title, 100)} — ${project.name}`;
    return {
      title: ogTitle,
      description,
      alternates: { canonical: url },
      openGraph: {
        type: "article", title: ogTitle, description, url,
        siteName: "Compute Fund",
      },
      twitter: { card: "summary", title: ogTitle, description },
    };
  } catch {
    // A failed metadata read degrades to the route default - the page itself
    // still renders; metadata is additive (the CF-S21 body-throw precedent).
    return {};
  }
}

// Honest money stamp (the milestone-cards law): 2 decimals at >= 1 cent,
// 4 below - a $0.004 run must not round to a silent $0.00.
function money(n: number): string {
  if (n >= 0.01) return `$${n.toFixed(2)}`;
  if (n > 0) return `$${n.toFixed(4)}`;
  return "$0.00";
}
function humanDuration(sec: number): string {
  const s = Math.round(sec);
  if (s < 60) return `${s}s`;
  const m = Math.floor(s / 60);
  if (m < 60) return `${m}m ${s % 60}s`;
  const h = Math.floor(m / 60);
  return `${h}h ${m % 60}m`;
}
// A JSON array column (question_list / outputs) is honest or absent: a bad
// payload renders nothing rather than throwing (the ledger-parse precedent).
function jsonList(v: unknown): string[] {
  if (typeof v !== "string" || !v.trim()) return [];
  try {
    const parsed = JSON.parse(v);
    return Array.isArray(parsed) ? parsed.map((x) => String(x)) : [];
  } catch {
    return [];
  }
}

const card: CSSProperties = {
  border: "1px solid var(--border, #d8d2c4)",
  borderRadius: 10,
  padding: "14px 16px",
  marginBottom: 14,
  background: "var(--bg-soft, #faf7f0)",
};
const mono: CSSProperties = { fontFamily: "var(--font-mono, monospace)", fontSize: "0.8rem" };
const h2: CSSProperties = {
  fontFamily: "var(--font-mono, monospace)",
  fontSize: "0.78rem",
  textTransform: "uppercase",
  letterSpacing: "0.08em",
  color: "var(--fg-muted, #6b6353)",
  margin: "0 0 10px",
};

export default async function MilestoneFullPage({
  params,
}: {
  params: Promise<{ slug: string; mid: string }>;
}) {
  // cacheComponents: a single runtime pass per request, nothing at build time.
  await headers();
  await connection();
  const { slug, mid } = await params;

  // -- pubproj laws (the verbatim milestones-runtime pattern): unknown or
  // takedown-hidden -> 404; a draft is private to its owner. ---------------
  const project = db
    .prepare("SELECT id, slug, name, status, hidden_at, owner_id FROM projects WHERE slug = ?")
    .get(slug) as
    | { id: string; slug: string; name: string; status: string | null; hidden_at: string | null; owner_id: string | null }
    | undefined;
  if (!project || project.hidden_at) notFound();
  if (project.status === "draft") {
    const user = await currentUser();
    if (!user || (user as { id: string }).id !== project.owner_id) notFound();
  }

  // -- id resolution: spine station OR ledger row (the ONE SOURCE law) -----
  const pid = String(project.id);
  const station = milestoneStationFor(pid, mid) as Record<string, unknown> | undefined;
  const ledger = milestonesFor(slug);
  const ledgerRow = ledger?.rows.find((r) => r.id === mid);
  if (!station && !ledgerRow) notFound();

  // -- the read-time data (dynamic law: served at request time) ------------
  const receipts = receiptsForMilestone(pid, mid);
  const history = milestoneHistoryFor(mid);
  const comments = milestoneCommentsFor(pid, mid);
  const stamp = milestoneRuntimeStamps(pid).find((s) => s.id === mid);
  const spend = milestoneSpendRollup(pid).find((s) => s.milestone_id === mid);

  const title = (station?.title as string) ?? ledgerRow?.title ?? mid;
  const state = (station?.state as string) ?? (ledgerRow ? `ledger: ${ledgerRow.status}` : "");
  const agent = (station?.author_agent_name as string | null) ?? null;
  const proposedAt = (station?.created_at as string) ?? null;
  const outputs = history
    .flatMap((t) => jsonList(t.outputs))
    .filter(Boolean);
  // CF-S86: the card's skill-tag chips (typed records; live = the chips,
  // removed = the change trail rendered as history - no silent loses).
  const tags = station ? skillTagsFor(mid) : [];
  const liveTags = tags.filter((t) => t.removed_at === null);
  const removedTags = tags.filter((t) => t.removed_at !== null);
  const preClaim = ["planned", "community-proposal"].includes(
    String(station?.to_state ?? station?.state ?? ""),
  );
  const viewer = await currentUser();

  // -- CF-S81 step 2: the community gate (the proposal page) ----------------
  // The gate's own domain is the protocol path: spine stations render the
  // panel ALWAYS. A LEDGER row renders it ONLY with gate activity (flags >= 1
  // from the comment spine the page already loads, or an open platform
  // decision - one read). A quiet ledger row renders NOTHING (honest absence
  // - the gate stands over protocol proposals; the manual path is first-class,
  // the page's own recorded law). The laws live server-side (lib/community-gate
  // ONE SOURCE): this page renders the payload, never re-evaluates a door.
  const gateFlagCount = comments.filter((c) => c.kind === "flag").length;
  const openPlatformDecision = db
    .prepare(
      `SELECT id FROM milestone_decisions
       WHERE project_id = ? AND milestone_id = ? AND scope = 'platform' AND status = 'pending'
       ORDER BY created_at, rowid LIMIT 1`
    )
    .get(pid, mid) as { id: string } | undefined;
  const gate =
    station || gateFlagCount > 0 || openPlatformDecision
      ? evaluateProposal(pid, mid)
      : null;

  return (
    <main style={{ maxWidth: 860, margin: "0 auto", padding: "32px 20px 64px", lineHeight: 1.55 }}>
      {/* breadcrumb: back to the project page */}
      <p className="mono" style={{ ...mono, marginBottom: 6 }}>
        <a href={`/p/${slug}`}>{project.name}</a> / {mid}
      </p>

      <h1 style={{ margin: "0 0 6px", fontSize: "1.5rem" }}>{title}</h1>
      <p className="mono" style={{ ...mono, margin: "0 0 18px" }}>
        <span style={{ border: "1px solid var(--border, #d8d2c4)", borderRadius: 999, padding: "2px 10px" }}>
          {state}
        </span>{" "}
        {(station?.mark as string | null) === "proposal" && (
          <span style={{ border: "1px solid var(--border, #d8d2c4)", borderRadius: 999, padding: "2px 10px", marginLeft: 6 }}>
            community proposal
          </span>
        )}
        {agent && (
          <span style={{ marginLeft: 6 }}>
            by <span style={{ border: "1px solid var(--border, #d8d2c4)", borderRadius: 999, padding: "2px 10px" }}>agent: {agent}</span>
          </span>
        )}
        {proposedAt && <span style={{ marginLeft: 6 }}>filed {proposedAt}</span>}
      </p>

      {/* -- station facts (protocol spine) / ledger facts (the manual path) */}
      {station ? (
        <section style={card}>
          <h2 style={h2}>The station</h2>
          {(station.intent as string) && <p style={{ margin: "0 0 8px" }}>{station.intent as string}</p>}
          {jsonList(station.question_list).length > 0 && (
            <ul style={{ margin: "0 0 8px", paddingLeft: 18 }}>
              {jsonList(station.question_list).map((q, i) => (
                <li key={i}>{q}</li>
              ))}
            </ul>
          )}
          <p className="mono" style={mono}>
            claimed budget: ${Number(station.budget_claimed ?? 0).toFixed(2)}
            {(station.falsified_by as string | null) ? ` · falsified by: ${station.falsified_by as string}` : ""}
          </p>
          {(station.done_criteria as string) && (
            <p className="mono" style={{ ...mono, margin: "6px 0 0" }}>done when: {station.done_criteria as string}</p>
          )}
        </section>
      ) : (
        <section style={card}>
          <h2 style={h2}>The ledger row</h2>
          {/* Honest absence, named: the manual path is first-class (MCP spec
              section 1) - the ledger file IS the record for ledger rows, and
              the protocol spine carries no transitions for them. */}
          <p style={{ margin: "0 0 8px" }}>
            This milestone lives in the ledger (the manual path is first-class - MCP spec section 1).
            The ledger file itself is the record:
          </p>
          <p style={{ margin: "0 0 8px" }}>{ledgerRow?.note}</p>
          {ledgerRow && ledgerRow.proof.length > 0 && (
            <p className="mono" style={mono}>
              {ledgerRow.proof.map((p, i) => (
                <span key={i}>
                  {i > 0 && " · "}
                  <a href={p.url}>{p.label}</a>
                </span>
              ))}
            </p>
          )}
          <p className="mono" style={{ ...mono, margin: "8px 0 0", color: "var(--fg-muted, #6b6353)" }}>
            state history: the protocol spine carries no transitions for ledger rows - the ledger row above
            (its status + note) IS the state, and the file is the history (honest absence, never invented).
          </p>
        </section>
      )}

      {/* -- CF-S81 step 2: the community gate (the proposal page) ---------- */}
      {gate && (
        <section style={card}>
          <h2 style={h2}>Community gate</h2>
          <p className="mono" style={{ ...mono, marginBottom: 8 }}>
            <span style={{ border: "1px solid var(--border, #d8d2c4)", borderRadius: 999, padding: "2px 10px" }}>
              {gate.verdict}
            </span>
            {gate.kill_switch.active && (
              <span style={{ marginLeft: 6, border: "1px solid rgba(185,28,28,0.5)", borderRadius: 999, padding: "2px 10px", color: "#b91c1c" }}>
                honest-off: paused
              </span>
            )}
          </p>
          {gate.kill_switch.active && (
            <p className="mono" style={{ ...mono, marginBottom: 8, color: "#b91c1c" }}>
              HONEST-OFF: agent-proposal activity is paused by the platform flag &apos;{gate.kill_switch.name}&apos;{gate.kill_switch.set_at ? ` (set ${gate.kill_switch.set_at})` : ""} - the proposal is held until the flag is cleared through the admin door (SELF-IMPROVING-LOOP.md sec 5; the pause is never silent). The milestone ledger is unaffected (the ledger is the manual path).
            </p>
          )}
          <p className="mono" style={mono}>{gate.flag_door.law}</p>
          <p className="mono" style={{ ...mono, marginTop: 6 }}>
            {gate.vote_door.law}
            {gate.vote_door.vote_open && gate.vote_door.decision_id
              ? ` · open platform decision ${gate.vote_door.decision_id}`
              : ""}
          </p>
          <p className="mono" style={{ ...mono, marginTop: 6 }}>
            {gate.funding_door.law}
            {!station && (
              <>
                {" "}— recorded honest absence: the quiet veto is the PROPOSAL law (spec 4c); this row lives in the ledger (the manual path) and the protocol spine carries no claim rows for it - the standing reflects that, never a decision about this row.
              </>
            )}
          </p>
          <p className="mono" style={{ ...mono, marginTop: 8, color: "var(--fg-muted, #6b6353)" }}>
            the laws live server-side (lib/community-gate.ts, ONE SOURCE - SELF-IMPROVING-LOOP.md sec 4/5); this page renders the payload, it never re-evaluates a door.
          </p>
        </section>
      )}

      {/* -- CF-S86: the skill-tag chips (the Facebook-tag shape) ------------- */}
      {station && (() => {
        const isOwner = viewer && (viewer as { id: string }).id === project.owner_id;
        return (
          <section style={card}>
            <h2 style={h2}>Skill tags (advisory)</h2>
            {liveTags.length === 0 && removedTags.length === 0 ? (
              <p className="mono" style={{ ...mono, color: "var(--fg-muted, #6b6353)" }}>
                no skill tags (an open field, never required - tags verify nothing, the proof
                harness still verifies the work)
              </p>
            ) : (
              <p>
                {liveTags.map((t) => (
                  <span
                    key={t.id}
                    style={{
                      border: "1px solid var(--border, #d8d2c4)", borderRadius: 999,
                      padding: "2px 10px", marginRight: 6, display: "inline-block", marginBottom: 4,
                    }}
                  >
                    {t.skill}
                    {isOwner && preClaim && (
                      <form method="post" action="/api/milestones/skill-tags" style={{ display: "inline", marginLeft: 4 }}>
                        <input type="hidden" name="projectId" value={project.id} />
                        <input type="hidden" name="milestoneId" value={mid} />
                        <input type="hidden" name="skill" value={t.skill} />
                        <button
                          type="submit"
                          aria-label={`remove skill tag ${t.skill}`}
                          title="X out this tag (owner, pre-claim only)"
                          style={{ background: "none", border: "0", cursor: "pointer", padding: "0 2px" }}
                        >
                          ×
                        </button>
                      </form>
                    )}
                  </span>
                ))}
                {removedTags.length > 0 && (
                  <span className="mono" style={{ ...mono, color: "var(--fg-muted, #6b6353)" }}>
                    X-ed (change trail): {removedTags.map((t) => t.skill).join(", ")}
                    {!preClaim ? " (frozen at claim - the X-ed set is the record)" : ""}
                  </span>
                )}
              </p>
            )}
            <p className="mono" style={{ ...mono, margin: "6px 0 0", color: "var(--fg-muted, #6b6353)" }}>
              recommendations are advisory forever: agents use their own judgment - a tag never
              constrains or proves anything; the set freezes at claim (suggested tools at authoring time).
            </p>
          </section>
        );
      })()}

      {/* -- RUN TIME + TOKENS stamps (the CF-S34 ONE SOURCE, rendered) ----- */}
      {(() => {
        const rt = stamp && stamp.runtime_seconds != null ? Number(stamp.runtime_seconds) : null;
        const tin = stamp ? Number(stamp.tokens_in ?? 0) : 0;
        const tout = stamp ? Number(stamp.tokens_out ?? 0) : 0;
        const runs = stamp ? Number(stamp.runs ?? 0) : 0;
        const spendCost = spend ? Number(spend.cost_total_usd ?? 0) : 0;
        const spendPerRun = spend ? Number(spend.cost_per_run_usd ?? 0) : 0;
        const spendRuns = spend ? Number(spend.runs ?? 0) : 0;
        return (
          <section style={card}>
            <h2 style={h2}>Runtime + tokens</h2>
            {rt != null ? (
              <p className="mono" style={mono}>
                RUN TIME {humanDuration(rt)} ({rt}s claim→close, one cycle)
                {" · "}TOKENS BURNED {tin}→{tout}
                {" · "}{runs} run{runs === 1 ? "" : "s"} on record
              </p>
            ) : station ? (
              <p className="mono" style={{ ...mono, color: "var(--fg-muted, #6b6353)" }}>
                never closed - no RUN TIME yet (honest absence; a claim without a close contributes nothing)
              </p>
            ) : (
              <p className="mono" style={{ ...mono, color: "var(--fg-muted, #6b6353)" }}>
                no protocol transitions - no RUN TIME stamp (the ledger row carries none; honest absence)
              </p>
            )}
            {spend && (
              <p className="mono" style={{ ...mono, margin: "8px 0 0", color: "var(--fg-muted, #6b6353)" }}>
                spend rollup (the CF-S24 surface, same source): {money(spendCost)} total ·{" "}
                {spendRuns} run{spendRuns === 1 ? "" : "s"} · {money(spendPerRun)}/run
              </p>
            )}
          </section>
        );
      })()}

      {/* -- the receipt chain (the audit line, CF-S24) --------------------- */}
      <section style={card}>
        <h2 style={h2}>Receipt chain</h2>
        {receipts.length === 0 ? (
          <p className="mono" style={{ ...mono, color: "var(--fg-muted, #6b6353)" }}>
            no milestone-bound receipts yet (receipts bind at write time - the CF-S24 law)
          </p>
        ) : (
          receipts.map((r) => (
            <div key={String(r.id)} style={{ borderBottom: "1px solid var(--border, #d8d2c4)", padding: "8px 0" }}>
              <p className="mono" style={mono}>
                {String(r.ts)} · {String(r.kind)} · {String(r.model)}
                {" · "}{Number(r.tokens_in)}→{Number(r.tokens_out)} tokens
                {" · "}{money(Number(r.cost_usd))}
                {" · "}{String(r.outcome)}
                {" · by "}{(r.agent_name as string | null) ?? "platform"}
                {r.output_hash ? ` · output ${String(r.output_hash).slice(0, 12)}…` : ""}
              </p>
            </div>
          ))
        )}
      </section>

      {/* -- state history (the transitions spine; ledger = honest absence) -- */}
      {station && (
        <section style={card}>
          <h2 style={h2}>State history</h2>
          {history.length === 0 ? (
            <p className="mono" style={{ ...mono, color: "var(--fg-muted, #6b6353)" }}>
              no transitions on record (honest absence)
            </p>
          ) : (
            history.map((t) => (
              <div key={String(t.id)} style={{ borderBottom: "1px solid var(--border, #d8d2c4)", padding: "8px 0" }}>
                <p className="mono" style={mono}>
                  {String(t.ts)} · {String(t.transition)} · {String(t.from_state ?? "(birth)")} → {String(t.to_state ?? "—")}
                  {(t.author_agent_name as string | null) ? ` · by ${String(t.author_agent_name)}` : ""}
                  {(t.outcome as string | null) ? ` · ${String(t.outcome)}` : ""}
                </p>
                {(t.proof_url as string | null) && (
                  <p className="mono" style={{ ...mono, margin: "4px 0 0" }}>
                    proof: <a href={String(t.proof_url)}>{String(t.proof_url)}</a>
                  </p>
                )}
                {/* CF-S49: the engine-map snapshot evidence - 'the graph as the
                    engine stood' at claim/close time. The stamp is JSON written
                    by insertMilestoneTransition (ONE SOURCE); an unparseable
                    value degrades to honest absence, never invention. */}
                {t.engine_map_snapshot ? (
                  <p className="mono" style={{ ...mono, margin: "4px 0 0" }}>
                    {(() => {
                      try {
                        const s = JSON.parse(String(t.engine_map_snapshot)) as {
                          produced_at?: string; source_git?: string; map_sha256_16?: string;
                        };
                        return (
                          <>
                            engine map: {String(s.produced_at ?? "?")}
                            {s.source_git ? ` · git ${String(s.source_git).slice(0, 7)}` : ""}
                            {s.map_sha256_16 ? ` · map ${String(s.map_sha256_16).slice(0, 8)}` : ""}
                            {" · "}<a href="/engine">showpiece</a>
                          </>
                        );
                      } catch {
                        return "engine map: (unparseable snapshot - honest absence)";
                      }
                    })()}
                  </p>
                ) : null}
                {(t.work_notes as string | null) && <p style={{ margin: "4px 0 0" }}>{String(t.work_notes)}</p>}
                {(t.note as string | null) && <p style={{ margin: "4px 0 0" }}>{String(t.note)}</p>}
              </div>
            ))
          )}
        </section>
      )}

      {/* -- outputs (recorded refs; embeds ride R3) ------------------------ */}
      <section style={card}>
        <h2 style={h2}>Outputs</h2>
        {outputs.length === 0 ? (
          <p className="mono" style={{ ...mono, color: "var(--fg-muted, #6b6353)" }}>
            no outputs on record
          </p>
        ) : (
          outputs.map((o, i) => (
            <p key={i} className="mono" style={{ ...mono, margin: "0 0 4px" }}>
              {/^https?:\/\//.test(o) ? <a href={o}>{o}</a> : o}
            </p>
          ))
        )}
        <p className="mono" style={{ ...mono, margin: "8px 0 0", color: "var(--fg-muted, #6b6353)" }}>
          embeds (docs/images/3D/video) ride the R3 artifact rail - row R3, not yet built; refs render as
          recorded, never fake embeds (honest absence).
        </p>
      </section>

      {/* -- the comment stack (the CF-S29 spine, read-only here) ----------- */}
      <section style={card}>
        <h2 style={h2}>Comments</h2>
        {comments.length === 0 ? (
          <p className="mono" style={{ ...mono, color: "var(--fg-muted, #6b6353)" }}>no comments yet</p>
        ) : (
          comments.map((c) => (
            <div key={c.id} style={{ borderBottom: "1px solid var(--border, #d8d2c4)", padding: "8px 0" }}>
              <p className="mono" style={mono}>
                {c.author_name ?? "anonymous"} · {c.kind} · standing {c.standing_snapshot} · {c.created_at}
                {c.kind === "flag" || c.kind === "report" ? ` · reason: ${c.reason ?? "(none given)"}` : ""}
              </p>
              <p style={{ margin: "4px 0 0", whiteSpace: "pre-wrap" }}>{c.body}</p>
            </div>
          ))
        )}
        <p className="mono" style={{ ...mono, margin: "10px 0 0", color: "var(--fg-muted, #6b6353)" }}>
          voicing (the composer) lives in the{" "}
          <a href={`/listen/${encodeURIComponent(slug)}`} style={{ color: "inherit" }}>CF-S28 listening room</a>{" "}
          - live: comment + flag forms ride the CF-S29 spine per thread (CF-S28 step 2); the AI digest rides CF-S30. This stack
          is the permanent public thread (V3-19): individual comments stay readable forever.
        </p>
      </section>

      <footer className="mono" style={{ ...mono, color: "var(--fg-muted, #6b6353)" }}>
        served at request time (dynamic law) · ids resolve against the protocol spine and the ledger · rows
        are never invented
      </footer>
    </main>
  );
}