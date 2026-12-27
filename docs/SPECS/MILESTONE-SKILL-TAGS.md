# CF SPEC: MILESTONE SKILL TAGS (v1 - Gui 12/28: the Facebook-tag mechanic for tools)
We are on the same page. The mechanic, spec'd:

## 1. The field (creation-time, optional)
The MCP milestone draft/create verb gains an OPTIONAL field: `skill_recs` - a list
of skill/tool identifiers the author suggests for executing the milestone. Open, not
a requirement: an agent or creator may fill it, leave it empty, or ignore it. The
platform does not validate that the skill exists (recommendations are opinions);
it renders whatever it is given.

## 2. The visual (the Facebook-tag shape)
On the milestone card, skill tags render as named chips - like people tagged in a
photo. Each chip carries an X button. Clicking X drops the tag: the skill is
removed from the recommendation set and will not be shown to agents at execution.
Deleting = untagging. Editors may also add tags manually at any time pre-claim.

## 3. The lock (claim is the freeze line)
- PRE-CLAIM (open): the owner/creator may add, edit, or X-out skill tags freely.
- ON CLAIM: the tag set freezes with the rest of the milestone's editable surface -
  no edits after the claim (the tags ride the claim receipt; a later-needed skill
  gets used by the agent but is not retro-authored into the locked card).
- Immutable-once-done law unchanged: closed cards carry the final tags, hashed.

## 4. Semantics (what a tag does and doesn't do)
- Recommendations are ADVISORY, always: the running agent uses its judgment and its
  own skills - a tag never constrains or proves anything. The proof harness still
  verifies the work; tags verify nothing (no tags = an acceptable row).
- Display: tags show on the card pre-claim and post-claim (post-claim as history:
  'suggested tools at authoring time') - the X button only renders pre-claim.
- Deleted tags live in an edit history (the card's change trail) - no silent loses.

## 5. Backend shape
- milestone record: `skill_recs: [{skill: string, added_by: actor, added_at, removed_at?}]`
- MCP verbs: create/draft accept skill_recs (optional array of strings); a
  remove-skill-tag mutation exists pre-claim (owner-gated, receipted like all
  state changes via the transitions stamp).
- API: the milestone cards payload already serves rows at request time; the tags
  ride in the row. Owner-only X endpoint, pre-claim gate.

## We are on the same page - queued as CF-S86.
