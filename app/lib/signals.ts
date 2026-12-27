// CF-S83 SIGNAL-TO-PROPOSAL PIPE v1 (spec: docs/SPECS/SELF-IMPROVING-LOOP.md 4b + 4c).
// The loop reads the crowd: public comments/flags across a project's milestones
// are SCOPE-FIRST (ID before classify, 4b), classified (sentiment/type =
// INPUT, never approval - the three doors still stand), clustered per
// milestone+sentiment+type into signal blocks, and threshold-crossing blocks
// become DRAFT proposal records that feed CF-S80 (proposals.ts).
//
// ONE SOURCE: comments are read from the CF-S29 spine (comments.ts,
// milestone_comments table) - no second comment store, ever. If the spine has
// no rows for a project, the pipeline yields ZERO signals honestly (never a
// synthetic event; the D5 iron law extends to the signal layer).
//
// THE SCOPING LAW (4b, Gui 12/28: "ID before classify"): every comment carries
// its anchor ids - which surface it lives on (project / milestone / receipt /
// home), which project, which milestone. The home page carries no milestone
// anchor and is EXCLUDED from per-milestone signals entirely. Sentiment
// classification happens only AFTER the scope ids are verified - a comment is
// never attributed to a milestone it did not sit on. Cross-thread drift is THE
// one classified failure mode this spec forbids: a record whose milestone
// anchor does not resolve on its thread's project is DROPPED with the drift
// reason - the id-triple check (comment id + project + milestone), asserted
// by the harness.
//
// THE STRUCTURED-DATA LAW (4c): no free-text soup enters the loop. Every input
// is a typed record: {source_class: comment|flag, anchor: {surface, project_id,
// milestone_id, comment_id}, body, author_class, created_at, hash}.
//   - source_class is stamped by the STORAGE layer (the spine's `kind`
//     column), never by the model, and comments are NEVER promoted to the
//     receipt class (receipt bodies stay verbatim-from-hash in their own lane).
//   - no class-blend: a signal block composes typed records; a comment ref can
//     never fill a receipt field (the schemas share no field for it).
//   - opinion phrasing stays opinion: proposals built from these blocks say
//     "the community reports..." with comment ids - never receipt-equivalence.
import { db } from "./db";
import { projectCommentsFeed, type ProjectFeedItem } from "./comments";

// -- scoping (4b) --------------------------------------------------------------
export const SURFACES = ["project", "milestone", "receipt", "home"] as const;
export type Surface = (typeof SURFACES)[number];

// The home page carries no milestone anchor PER the spec - it is excluded from
// per-milestone signals entirely (4b verbatim intent).
export type ScopedRecord = {
  source_class: "comment" | "flag" | "suggestion";
  anchor: {
    surface: Surface;
    project_id: string;
    milestone_id: string | null;
    comment_id: string;
  };
  body: string;
  author_class: "community" | "creator" | "agent" | "anonymous";
  created_at: string;
  hash: string; // the comment id - opinion data is cited by id, never retold
};

export type DriftDrop = {
  comment_id: string;
  reason: "home-excluded" | "cross-thread-drift";
  detail: string;
};

export type ScopedInput = { records: ScopedRecord[]; dropped: DriftDrop[] };

const isNonEmpty = (s: unknown): s is string => typeof s === "string" && s.trim().length > 0;

// SCOPE FIRST + the STRUCTURED-DATA invariants, in ONE place (the pipe's
// gatekeeping layer). Input = the raw comment rows of the CF-S29 spine
// (projectCommentsFeed output). A row whose milestone anchor drifts off its
// own thread triple is dropped (the forbidden failure mode); the home surface
// never carries a milestone anchor, so an empty milestone_id = home-excluded.
// A malformed body (empty) is dropped too - structured data means typed
// records, and an empty opinion is not one.
export function scopeComments(
  projectId: string,
  feed: ProjectFeedItem[],
  opts?: { verifyAnchors?: boolean },
): ScopedInput {
  const verifyAnchors = opts?.verifyAnchors ?? true;
  const records: ScopedRecord[] = [];
  const dropped: DriftDrop[] = [];
  for (const c of feed) {
    const kind: ScopedRecord["source_class"] | null =
      c.kind === "comment" ? "comment"
      : c.kind === "flag" ? "flag"
      : null; // kind 'report' = the platform inbox lane (lib/reports family) - never a milestone signal
    if (!kind) continue;
    // The 4b scope law: the surface is derived from the anchor ids BEFORE any
    // classification. The home page carries NO milestone anchor - a record
    // with none is excluded from per-milestone signals entirely (the
    // home-excluded branch; a home-surface record never reaches the clusters).
    const declaredSurface: Surface = c.milestone_id ? "milestone" : "home";
    if (declaredSurface === "home") {
      dropped.push({ comment_id: c.id, reason: "home-excluded", detail: "home surface carries no milestone anchor (4b exclusion)" });
      continue;
    }
    // THE CROSS-THREAD DRIFT CHECK (the one 4b forbids): the record's id
    // triple must resolve on its thread's project - a milestone anchor that
    // does not exist on THIS project means the comment sat on another
    // thread; it is never attributed to this milestone's signals.
    if (verifyAnchors && !anchorExists(projectId, c.milestone_id)) {
      dropped.push({
        comment_id: c.id,
        reason: "cross-thread-drift",
        detail: `milestone anchor ${c.milestone_id} does not resolve on project ${projectId}`,
      });
      continue;
    }
    if (!isNonEmpty(c.body)) {
      dropped.push({ comment_id: c.id, reason: "cross-thread-drift", detail: "empty body is not a typed opinion record" });
      continue;
    }
    records.push({
      source_class: kind,
      anchor: { surface: declaredSurface, project_id: projectId, milestone_id: c.milestone_id, comment_id: c.id },
      body: c.body,
      author_class: authorClassOf(c),
      created_at: c.created_at,
      hash: c.id, // the comment id IS the citable hash handle (4c: opinion data cited by id)
    });
  }
  return { records, dropped };
}

function authorClassOf(c: ProjectFeedItem): ScopedRecord["author_class"] {
  if (!c.author_name) return "anonymous";
  return c.author_name === "agent-protocol" || c.author_name.startsWith("agent-") ? "agent" : "community";
}

// The DB gather (ONE SOURCE through the comments spine). Empty spine = zero
// signals, honestly (never synthetic).
export function gatherSignals(projectId: string): ScopedInput {
  const feed = projectCommentsFeed(projectId, 500);
  return scopeComments(projectId, feed);
}

// Existence pre-check for direct callers (the route later): is this anchor a
// real milestone of this project? (spine first, per the comments.ts law)
export function anchorExists(projectId: string, milestoneId: string): boolean {
  const row = db
    .prepare("SELECT id FROM milestones WHERE id = ? AND project_id = ?")
    .get(milestoneId, projectId) as { id: string } | undefined;
  return !!row;
}

// -- classification (sentiment + type; INPUT only, never approval) -------------
export const SENTIMENTS = ["negative", "neutral", "positive"] as const;
export type Sentiment = (typeof SENTIMENTS)[number];
export const SIGNAL_TYPES = ["bug", "feature-request", "question", "praise", "complaint"] as const;
export type SignalType = (typeof SIGNAL_TYPES)[number];

// Deterministic lexicon (v1 logic-only, no model call): every word here is
// checkable, so the harness asserts exact outcomes. Classification happens
// ONLY on records that passed scoping (4b: ID before classify - enforced by
// the pipeline shape below, classify never runs on a dropped record).
const NEG_WORDS = ["crash", "crashes", "bug", "broken", "error", "fails", "fail", "freeze", "freezes", "corrupt", "wrong", "lost", "breaks", "cannot", "can't", "worse", "regression", "leak", "slow"];
const POS_WORDS = ["love", "great", "awesome", "excellent", "fantastic", "brilliant", "perfect", "wonderful", "amazing", "pleased", "helpful"];
const BUG_WORDS = ["crash", "crashes", "bug", "broken", "error", "fails", "fail", "freeze", "freezes", "corrupt", "regression", "cannot", "can't", "missing", "leak"];
const FEATURE_WORDS = ["wish", "would be nice", "add", "support", "feature", "request", "should allow", "need", "please add", "would love", "suggest"];
const QUESTION_WORDS = ["how", "why", "does", "when", "where", "can i", "is there", "?"];
const LOWER = (s: string) => s.toLowerCase();
const hasAny = (body: string, words: string[]) => words.some((w) => LOWER(body).includes(w));

export type Classification = { sentiment: Sentiment; type: SignalType };

export function classify(body: string): Classification {
  const neg = hasAny(body, NEG_WORDS);
  const pos = hasAny(body, POS_WORDS);
  const sentiment: Sentiment = pos && !neg ? "positive" : neg && !pos ? "negative" : "neutral";
  let type: SignalType;
  if (hasAny(body, BUG_WORDS) || (sentiment === "negative" && hasAny(body, ["stop working", "not working", "does not work", "doesn't work"]))) type = "bug";
  else if (hasAny(body, FEATURE_WORDS)) type = "feature-request";
  else if (hasAny(body, QUESTION_WORDS)) type = "question";
  else if (sentiment === "positive") type = "praise";
  else if (sentiment === "negative") type = "complaint";
  else type = "question"; // neutral and unclassified = an unanswered question-shaped tangle
  return { sentiment, type };
}

// -- clustering (same anchor: project + milestone; then sentiment + type) ------
// SPEC 4b verbatim: "within the same anchor (per project + per milestone),
// repeating signals merge - ten separate 'the camera is too fast' comments
// become ONE signal block with linked evidence, not ten lines."
export type SignalCluster = {
  key: string;
  project_id: string;
  milestone_id: string;
  sentiment: Sentiment;
  type: SignalType;
  count: number;
  bodies: string[]; // newest-first (the feed order keeps the recency)
  evidence: string[]; // comment ids - the community's own words, linked + countable
  source_classes: ScopedRecord["source_class"][]; // no class-blend: the block names its record classes
};

export function clusterSignals(records: ScopedRecord[]): SignalCluster[] {
  const byKey = new Map<string, SignalCluster>();
  for (const r of records) {
    if (!r.anchor.milestone_id) continue; // project-surface rows cluster ONLY against milestone anchors in v1 (the milestone thread is the 4b unit)
    const c = classify(r.body);
    const key = `${r.anchor.project_id}|${r.anchor.milestone_id}|${c.sentiment}|${c.type}`;
    let cl = byKey.get(key);
    if (!cl) {
      cl = { key, project_id: r.anchor.project_id, milestone_id: r.anchor.milestone_id, sentiment: c.sentiment, type: c.type, count: 0, bodies: [], evidence: [], source_classes: [] };
      byKey.set(key, cl);
    }
    cl.count += 1;
    cl.bodies.push(r.body);
    cl.evidence.push(r.anchor.comment_id);
    if (!cl.source_classes.includes(r.source_class)) cl.source_classes.push(r.source_class);
  }
  return [...byKey.values()];
}

// -- thresholds -> draft proposal records --------------------------------------
// SPEC 4b: "critical bug = instant; feature ask = volume or creator
// endorsement". Sentiment is INPUT: a cluster NEVER becomes a proposal because
// it is angry - only because its TYPE threshold says this matters. The three
// doors (flags/votes/funding) gate any landed proposal downstream (CF-S81 +
// CF-S35; NOT this pipe's job).
export const THRESHOLDS: Record<SignalType, { instant: boolean; volume: number }> = {
  bug: { instant: true, volume: 1 }, // a classified critical bug crosses by itself
  "feature-request": { instant: false, volume: 3 },
  question: { instant: false, volume: 0 }, // questions never auto-propose (the owner digest already serves them)
  praise: { instant: false, volume: 0 },
  complaint: { instant: false, volume: 0 },
};

export type DraftProposal = {
  cluster_key: string;
  project_id: string;
  milestone_id: string;
  title: string;
  body: string;
  evidence: string[]; // comment ids (4b: the community's own words, linked + countable)
  source_classes: ScopedRecord["source_class"][];
  crosses_by: "instant-bug" | "volume";
  cluster_count: number;
  sent_by: typeof SENTIMENT_IS_INPUT_NEVER_APPROVAL;
};
export const SENTIMENT_IS_INPUT_NEVER_APPROVAL = "sentiment-is-input-never-approval" as const;
export type DraftRecord = DraftProposal; // the CF-S80 reader's name

export function proposeFromClusters(clusters: SignalCluster[]): DraftProposal[] {
  const drafts: DraftProposal[] = [];
  for (const cl of clusters) {
    const th = THRESHOLDS[cl.type];
    const byInstant = th.instant && cl.count >= 1;
    const byVolume = !th.instant && th.volume > 0 && cl.count >= th.volume;
    if (!byInstant && !byVolume) continue;
    const title = titleFor(cl);
    const body = [
      `the community reports ${cl.count} merged ${cl.type} comment${cl.count === 1 ? "" : "s"} on milestone ${cl.milestone_id} (cluster ${cl.sentiment}-valence opinion data; comment ids below - never receipt-equivalence):`,
      ...cl.bodies.map((b, i) => `- [${cl.evidence[i]}] ${b}`),
      "sentiment is INPUT to this draft; it is never the approval - the three doors (flags/votes/funding) still stand on anything this becomes.",
    ].join("\n");
    drafts.push({
      cluster_key: cl.key,
      project_id: cl.project_id,
      milestone_id: cl.milestone_id,
      title,
      body,
      evidence: cl.evidence,
      source_classes: cl.source_classes,
      crosses_by: byInstant ? "instant-bug" : "volume",
      cluster_count: cl.count,
      sent_by: SENTIMENT_IS_INPUT_NEVER_APPROVAL,
    });
  }
  return drafts;
}

function titleFor(cl: SignalCluster): string {
  const label =
    cl.type === "bug" ? "Bug report" : cl.type === "feature-request" ? "Feature ask" : cl.type;
  const first = cl.bodies[0].slice(0, 60);
  return `[signal] ${label} (${cl.count} comment${cl.count === 1 ? "" : "s"}): ${first}`.slice(0, 120);
}

// -- the whole pipe in one call (S83 = read -> scope -> classify -> cluster ->
// threshold -> DRAFTS; authoring = CF-S80, a separate module by law) ----
export function signalToProposals(projectId: string): { scoped: ScopedInput; drafts: DraftProposal[] } {
  const scoped = gatherSignals(projectId);
  const clusters = clusterSignals(scoped.records);
  return { scoped, drafts: proposeFromClusters(clusters) };
}
