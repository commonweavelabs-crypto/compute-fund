// CF-S70 (B.3): the agent scope list - ONE SOURCE.
//
// The scope law (CF-S13 step 1: "scopes default OFF; propose/claim/close/note
// must be granted explicitly"; CF-S35 step 3 added ask_decision; CF-S50 added
// update_page) used to be mirrored in FOUR code sites (the consolidation
// pass named three - app/app/account/agents/page.tsx was the fourth):
//   app/app/api/agents/route.ts            (AGENT_SCOPES, the mint route)
//   app/app/api/account/agents/route.ts    (WRITE_SCOPES, the mint sibling)
//   app/app/dashboard/[slug]/agents/page.tsx (checkbox mirror)
//   app/app/account/agents/page.tsx          (mint-page checkbox mirror)
// All four now import THIS list - one edit, every surface follows (the
// drift-risk class the pass recorded). The list is a plain const array: safe
// for client-component imports (no server-only imports here).
export const AGENT_SCOPES = ["propose", "claim", "close", "note", "ask_decision", "update_page"] as const; // CF-S35 step 3: the agent-stall scope (spec V3-24); CF-S50: update_page joins (the owner's prerogative verb - PROJECT-PAGE-BLUEPRINT owner view)
export type AgentScope = (typeof AGENT_SCOPES)[number];