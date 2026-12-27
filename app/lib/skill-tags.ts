// CF-S86 (spec of record: docs/SPECS/MILESTONE-SKILL-TAGS.md): the milestone
// skill tags lib - validation, typed records, and the tag reads/writes.
// Recommendations are ADVISORY, always (section 4): a tag never constrains or
// proves anything - the proof harness still verifies the work; tags verify
// nothing. No tags = an acceptable row. The platform does NOT validate that a
// skill exists; it renders/records whatever it is given.
import { db, newId } from "./db";

// The typed record shape of the spec (section 5): one row = one record.
export type SkillTagRec = {
  id: string;
  skill: string;
  added_by: string;
  added_at: string;
  removed_at: string | null;
};

// Field laws (open, not required; tight only against garbage).
export const SKILL_RECS_MAX_ITEMS = 10; // pre-claim editable surface, not a dump
export const SKILL_TEXT_MAX = 80;
export const SKILL_TEXT_MIN = 1;

// Validates the OPTIONAL skill_recs array (array of short strings). Anything
// invalid lands in the errors array (the step-2 422 convention); an ABSENT
// or empty field is fine (open field law).
export function validateSkillRecs(
  body: Record<string, unknown>,
  errors: Array<{ field: string; rule: string }>,
): string[] {
  const v = body.skill_recs;
  if (v === undefined || v === null) return [];
  if (!Array.isArray(v) || v.length > SKILL_RECS_MAX_ITEMS) {
    errors.push({ field: "skill_recs", rule: `array of <= ${SKILL_RECS_MAX_ITEMS} strings` });
    return [];
  }
  const skills: string[] = [];
  for (const item of v) {
    if (typeof item !== "string") {
      errors.push({ field: "skill_recs", rule: `each entry a string (got ${typeof item})` });
      return [];
    }
    const s = item.trim();
    if (s.length < SKILL_TEXT_MIN || s.length > SKILL_TEXT_MAX) {
      errors.push({ field: "skill_recs", rule: `each entry ${SKILL_TEXT_MIN}..${SKILL_TEXT_MAX} chars` });
      return [];
    }
    skills.push(s);
  }
  return skills;
}

// Typed records the spec's shape, from the propose-time raw list (the actor
// attribution rides added_by; added_at stamps the record).
export function makeSkillTagRecs(skills: string[], addedBy: string): SkillTagRec[] {
  const now = new Date().toISOString();
  return skills.map((skill) => ({
    id: newId("stg"),
    skill, added_by: addedBy, added_at: now, removed_at: null as string | null,
  }));
}

export function insertSkillTags(projectId: string, milestoneId: string, recs: SkillTagRec[]): void {
  if (!recs.length) return;
  const ins = db.prepare(
    `INSERT INTO milestone_skill_tags (id, milestone_id, project_id, skill, added_by, added_at, removed_at)
     VALUES (?, ?, ?, ?, ?, ?, ?)`,
  );
  for (const r of recs) ins.run(r.id, milestoneId, projectId, r.skill, r.added_by, r.added_at, r.removed_at);
}

// Every tag record (live + removed) - the change trail (section 4: deleted
// tags live in an edit history, no silent loses).
export function skillTagsFor(milestoneId: string): SkillTagRec[] {
  return db.prepare(
    `SELECT id, skill, added_by, added_at, removed_at
     FROM milestone_skill_tags WHERE milestone_id = ? ORDER BY rowid`,
  ).all(milestoneId) as SkillTagRec[];
}

// Live tags only - this is what AGENTS see at execution (the spec: "deleted
// tags never shown to agents at execution").
export function liveSkillTagsFor(milestoneId: string): SkillTagRec[] {
  return skillTagsFor(milestoneId).filter((t) => t.removed_at === null);
}

// The payload enrichment (section 5: "the tags ride in the row"): every
// station gets skill_recs = the FULL typed record set (live + removed) so the
// card can render chips AND the change trail honestly.
export function attachSkillRecs(
  stations: Array<Record<string, unknown>>,
): Array<Record<string, unknown>> {
  for (const s of stations) {
    const id = String(s.id ?? "");
    if (id) (s as Record<string, unknown>).skill_recs = skillTagsFor(id);
    else (s as Record<string, unknown>).skill_recs = [];
  }
  return stations;
}

// The X mutation (the Facebook-tag untag): sets removed_at on the ONE live
// tag row recording that exact skill. Row stays = the history. Caller owns
// the receipt (receiptedWrite); this is only the tag-table mutation.
export function removeSkillTag(projectId: string, milestoneId: string, skill: string): string | null {
  const row = db.prepare(
    `SELECT id FROM milestone_skill_tags
     WHERE milestone_id = ? AND project_id = ? AND skill = ? AND removed_at IS NULL
     ORDER BY rowid LIMIT 1`,
  ).get(milestoneId, projectId, skill) as { id: string } | undefined;
  if (!row) return null;
  db.prepare(`UPDATE milestone_skill_tags SET removed_at = ? WHERE id = ?`)
    .run(new Date().toISOString(), row.id);
  return row.id;
}
