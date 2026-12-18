// GUI 12/18 — the card POOL engine behind the unified card's ▲▼ browsing:
// every project's pool = itself + related (same SUBcategory first), then
// same-category members, capped. Forks land here too: a fork shares its
// parent's category by import design, so it cycles naturally without extra
// plumbing. Reads only (discovery iron law: no synthetic data, no invented
// ordering).
import { db } from "./db";

export type LiteCard = {
  slug: string;
  name: string;
  one_liner: string;
  cfq_id: string;
  budget_credits: number;
  funded_usd: number;
  donors: number;
  pct: number;
  deadline: string;
  category: string;
  subcategory: string;
  receipts: number;
  repo_url: string | null;
};

const CAP = 12;

function liteFor(slugs: string[]): Record<string, LiteCard> {
  if (slugs.length === 0) return {};
  const ph = slugs.map(() => "?").join(",");
  const rows = db
    .prepare(
      `SELECT p.slug, p.name, p.one_liner, p.cfq_id, p.budget_credits, p.deadline,
              p.category, p.subcategory, p.repo_url,
              COALESCE(d.usd, 0) AS funded_usd, COALESCE(d.n, 0) AS donors,
              (SELECT COUNT(*) FROM receipts r WHERE r.project_id = p.id) AS receipts
       FROM projects p
       LEFT JOIN (SELECT project_id, SUM(amount_cents) / 100.0 AS usd, COUNT(*) AS n
                  FROM donations WHERE demo != 2 GROUP BY project_id) d ON d.project_id = p.id
       WHERE p.slug IN (${ph}) AND p.status != 'hidden'`
    )
    .all(...slugs) as Array<Record<string, unknown>>;
  const info: Record<string, LiteCard> = {};
  for (const r of rows) {
    const budget = Number(r.budget_credits) || 0;
    const funded = Number(r.funded_usd) || 0;
    info[String(r.slug)] = {
      slug: String(r.slug),
      name: String(r.name ?? ""),
      one_liner: String(r.one_liner ?? ""),
      cfq_id: String(r.cfq_id ?? ""),
      budget_credits: budget,
      funded_usd: funded,
      donors: Number(r.donors) || 0,
      pct: Math.min(100, Math.round(funded / (budget || 1) * 100)),
      deadline: String(r.deadline ?? ""),
      category: String(r.category ?? ""),
      subcategory: String(r.subcategory ?? ""),
      receipts: Number(r.receipts) || 0,
      repo_url: (r.repo_url as string | null) || null,
    };
  }
  return info;
}

export function cardPools(cards: Array<{ slug: string }>): {
  pools: Record<string, string[]>;
  info: Record<string, LiteCard>;
} {
  const involved = [...new Set(cards.map(c => c.slug))].filter(Boolean);
  if (involved.length === 0) return { pools: {}, info: {} };
  const base = liteFor(involved);

  // distinct lane bins over the involved cards, cached per (sub, cat)
  const subPool: Record<string, string[]> = {};
  const catPool: Record<string, string[]> = {};
  for (const c of Object.values(base)) {
    if (c.subcategory && !(c.subcategory in subPool)) {
      subPool[c.subcategory] = (db
        .prepare(`SELECT p.slug FROM projects p WHERE p.subcategory = ? AND p.status = 'active' ORDER BY p.created_at DESC LIMIT ?`)
        .all(c.subcategory, CAP) as Array<{ slug: string }>).map(x => x.slug);
    }
    if (c.category && !(c.category in catPool)) {
      catPool[c.category] = (db
        .prepare(`SELECT p.slug FROM projects p WHERE p.category = ? AND p.status = 'active' ORDER BY p.created_at DESC LIMIT ?`)
        .all(c.category, CAP) as Array<{ slug: string }>).map(x => x.slug);
    }
  }

  // assemble the pools first, THEN resolve every member's lite data in one pass
  const pools: Record<string, string[]> = {};
  for (const slug of involved) {
    const c = base[slug];
    if (!c) { pools[slug] = [slug]; continue; }
    const set: string[] = [];
    const push = (s: string) => { if (!set.includes(s) && set.length < CAP) set.push(s); };
    push(slug);
    for (const s of subPool[c.subcategory] ?? []) push(s);
    for (const s of catPool[c.category] ?? []) push(s);
    pools[slug] = set;
  }

  const allMembers = [...new Set(Object.values(pools).flat())];
  const info = liteFor(allMembers);
  // a pool member that resolved to nothing (hidden/broken slug) drops out; the
  // viewed project itself always resolves (it is on the board), so pools never empty.
  for (const slug of Object.keys(pools)) {
    pools[slug] = pools[slug].filter(s => s in info);
    if (!(slug in info)) pools[slug] = [slug];
  }
  return { pools, info };
}
