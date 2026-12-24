// CF-S41 step 1: the sponsor-account spine (SPONSOR-LEDGER-SPEC.md §4.1 + §4.2).
// ONE SOURCE for every sponsor law - the routes front this file, never a second
// implementation:
//   - registration: UNVERIFIED at registration (verification is its own door);
//     legal name + one contact + domain + terms accepted (§4.1), each rule
//     NAMING itself in the 400; attribution_default DEFAULT OFF (the
//     scopes-default-OFF precedent).
//   - THE BADGE LAW (§4.1 verbatim): unverified org names render WITHOUT
//     logo/badge and without attribution styling; contact/domain/proof_token
//     are NEVER public.
//   - the domain-proof lane: DNS TXT against the row's OWN domain + proof_token
//     - the request body NEVER supplies the domain; a DNS failure is an honest
//     error NAMING the rule, never a silent pass. The registry-check lane is
//     admin-gated (CF-S15) - recorded honest absence today.
//   - attribution at funding: verified AND opt-in AND the funding user IS the
//     account holder - a stranger can never attribute funding to a sponsor.
//   - the revocable-for-FUTURE-events law: the account toggle flips
//     attribution_default; PAST donation rows are never rewritten (the
//     insert-only law governs the donations carrier).
// ACCOUNT-STATE interpretation of record (the users/orgs precedent):
// verified_at / attribution_default / logo_path / contact are account-state
// fields - updatable by law; the spine rows are not.
import { db, newId } from "./db";
import { resolveTxt } from "node:dns/promises";
import { randomBytes } from "node:crypto";

export type SponsorRow = {
  id: string;
  user_id: string;
  slug: string;
  legal_name: string;
  contact: string;
  domain: string;
  proof_token: string;
  verified_at: string | null;
  proof_method: string | null;
  logo_path: string | null;
  attribution_default: number;
  terms_accepted_at: string;
  created_at: string;
};

export function sponsorById(id: string): SponsorRow | undefined {
  return db.prepare("SELECT * FROM sponsors WHERE id = ?").get(id) as SponsorRow | undefined;
}
export function sponsorBySlug(slug: string): SponsorRow | undefined {
  return db.prepare("SELECT * FROM sponsors WHERE slug = ?").get(slug) as SponsorRow | undefined;
}
export function sponsorsForUser(userId: string): SponsorRow[] {
  return db.prepare("SELECT * FROM sponsors WHERE user_id = ? ORDER BY created_at").all(userId) as SponsorRow[];
}

// THE BADGE LAW (§4.1 verbatim): unverified org names render WITHOUT logo/badge
// and without attribution styling. Contact/domain/proof_token are never public.
export function publicViewOf(s: SponsorRow) {
  if (!s.verified_at) {
    return { slug: s.slug, legal_name: s.legal_name, verified: false, logo_path: null };
  }
  return {
    slug: s.slug,
    legal_name: s.legal_name,
    verified: true,
    verified_at: s.verified_at,
    logo_path: s.logo_path ?? null,
  };
}

// The domain shape for the proof lane (the org-route slug law sibling: host
// labels, at least one dot, no spaces). Lenient on purpose - the DNS lane is
// the real gate, this only keeps junk out of the row.
const DOMAIN_RE = /^[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)+$/i;

export function sponsorSlugFor(legalName: string): string {
  const base =
    legalName.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/(^-|-$)/g, "").slice(0, 48) || "sponsor";
  let slug = `${base}-${Date.now().toString(36).slice(-4)}`;
  // The org-route collision precedent, hardened: regenerate while taken.
  let guard = 0;
  while (sponsorBySlug(slug) && guard < 5) {
    slug = `${base}-${randomBytes(3).toString("hex")}`;
    guard += 1;
  }
  return slug;
}

// Registration validation - every rule NAMING itself (§4.1). Returns the first
// failure, or null when the body is valid.
export function validateSponsorRegistration(body: Record<string, unknown>): { error: string } | null {
  const legal = String(body.legal_name ?? "").trim();
  if (legal.length < 2) return { error: "Legal name required (min 2 chars) - §4.1." };
  const contact = String(body.contact ?? "").trim();
  if (contact.length < 3) return { error: "One contact required (email or URL) - §4.1." };
  const domain = String(body.domain ?? "").trim().toLowerCase();
  if (!DOMAIN_RE.test(domain)) return { error: "Domain required for the verification lane (e.g. example.com)." };
  if (body.terms_accepted !== true) return { error: "Terms must be accepted - §4.1 (terms accepted)." };
  return null;
}

// Register a sponsor account. UNVERIFIED at registration - the verification
// door is separate (POST /api/sponsors/verify). attribution_default OFF.
// The raw proof_token is returned ONCE (the store-at-mint family law: the
// holder needs it to publish; the public view never carries it).
export function registerSponsor(userId: string, body: Record<string, unknown>) {
  const legal = String(body.legal_name ?? "").trim();
  const contact = String(body.contact ?? "").trim();
  const domain = String(body.domain ?? "").trim().toLowerCase();
  const dup = db
    .prepare("SELECT id FROM sponsors WHERE lower(legal_name) = lower(?) AND domain = ?")
    .get(legal, domain) as { id: string } | undefined;
  if (dup) {
    return { error: "A sponsor account with this legal name and domain already exists.", status: 409 };
  }
  const id = newId("spn");
  const slug = sponsorSlugFor(legal);
  const proofToken = randomBytes(16).toString("hex"); // 32 hex chars
  const now = new Date().toISOString();
  db.prepare(
    `INSERT INTO sponsors (id, user_id, slug, legal_name, contact, domain, proof_token,
       attribution_default, terms_accepted_at, created_at)
     VALUES (@id, @user_id, @slug, @legal_name, @contact, @domain, @proof_token,
       0, @terms_accepted_at, @created_at)`
  ).run({
    id,
    user_id: userId,
    slug,
    legal_name: legal,
    contact,
    domain,
    proof_token: proofToken,
    terms_accepted_at: now,
    created_at: now,
  });
  const row = sponsorById(id);
  return { sponsor: row as SponsorRow, proof_token: proofToken };
}

// The domain-proof lane (spec §4.1): the DNS TXT record on the sponsor's OWN
// domain must carry the row's proof_token. The request never supplies the
// domain - it is read from the row. A DNS failure is an HONEST error NAMING
// the rule, never a silent pass (the honest-absence law). The guarded UPDATE
// (WHERE verified_at IS NULL) makes double-verification structurally impossible.
export async function verifySponsorDomainProof(
  s: SponsorRow
): Promise<{ ok: true } | { ok: false; error: string }> {
  let records: string[][];
  try {
    records = await resolveTxt(s.domain);
  } catch (e) {
    return {
      ok: false,
      error: `Domain proof failed: ${(e as Error).message} - publish the TXT record on ${s.domain} and retry.`,
    };
  }
  const found = records.some((parts) => parts.join("").trim() === s.proof_token);
  if (!found) {
    return {
      ok: false,
      error: `No matching TXT record on ${s.domain}. Publish the proof token as a TXT record, then retry.`,
    };
  }
  db.prepare("UPDATE sponsors SET verified_at = ?, proof_method = 'domain-txt' WHERE id = ? AND verified_at IS NULL")
    .run(new Date().toISOString(), s.id);
  return { ok: true };
}

// The attribution-at-funding law (spec §4.1 + §4.2): verified AND opt-in AND
// the funding user IS the account holder - a stranger can never attribute
// funding to a sponsor. attribution = body value ?? attribution_default.
// Absent sponsor_id = the byte-identical pre-CF-S41 path (sponsorId null).
// Resolved BEFORE any money write (the CF-S24 'an invalid binding never spends'
// precedent).
export type AttributionDecision =
  | { ok: true; sponsorId: string | null }
  | { ok: false; status: number; error: string };

export function resolveSponsorAttribution(
  rawSponsorId: unknown,
  rawAttribution: unknown,
  userId: string
): AttributionDecision {
  if (rawSponsorId === undefined || rawSponsorId === null || rawSponsorId === "") {
    return { ok: true, sponsorId: null };
  }
  const s = sponsorById(String(rawSponsorId));
  if (!s) return { ok: false, status: 404, error: "Unknown sponsor account." };
  if (!s.verified_at) {
    return {
      ok: false,
      status: 400,
      error:
        "Sponsor attribution requires a VERIFIED sponsor account (§4.1): unverified org names never render attribution.",
    };
  }
  if (s.user_id !== userId) {
    return {
      ok: false,
      status: 403,
      error: "Only the sponsor account holder may attribute funding to it (§4.1: the holder funds).",
    };
  }
  const optIn =
    rawAttribution === undefined || rawAttribution === null ? !!s.attribution_default : !!rawAttribution;
  return { ok: true, sponsorId: optIn ? s.id : null };
}

// The account-state door (the users/orgs precedent): attribution_default +
// logo_path are updatable by law (the revocable-for-FUTURE-events toggle).
// PAST donation rows are never rewritten - the toggle only governs future
// funding events. logo_path must be an /u/ upload-rail path or null (the
// /api/upload law - no new upload surface).
export function setSponsorAccountFields(
  s: SponsorRow,
  fields: Record<string, unknown>
): { ok: true } | { ok: false; error: string } {
  const sets: string[] = [];
  const vals: Record<string, unknown> = { id: s.id };
  if ("attribution_default" in fields) {
    const v = fields.attribution_default;
    if (v !== 0 && v !== 1) return { ok: false, error: "attribution_default must be 0 or 1." };
    sets.push("attribution_default = @attribution_default");
    vals.attribution_default = v;
  }
  if ("logo_path" in fields) {
    const v = fields.logo_path;
    if (v !== null && (typeof v !== "string" || !v.startsWith("/u/"))) {
      return { ok: false, error: "logo_path must be an /u/ upload-rail path (the /api/upload law) or null." };
    }
    sets.push("logo_path = @logo_path");
    vals.logo_path = v;
  }
  if (!sets.length) return { ok: false, error: "No updatable fields given (attribution_default, logo_path)." };
  db.prepare(`UPDATE sponsors SET ${sets.join(", ")} WHERE id = @id`).run(vals as never);
  return { ok: true };
}