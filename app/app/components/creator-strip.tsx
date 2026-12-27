"use client";

// CF-S51 creator strip (blueprint: "rounded avatar + name + owner badge; links
// row (linktree pattern: site, socials, repo) - owner-editable"). The data
// arrives from pubproj (owner display_name + avatar_path + the project's
// links/repo_url). Honest absence: no avatar -> the name's initial in a
// rounded plate (never a broken image); the OWNER badge marks the person as
// the project's owner of record (the claim law's identity, rendered).
//
// CF-S69 unslop polish: furniture in app/globals.css (cf0- section), tokens
// only (--phos/--tx-dim/--panel/--line), zero hardcoded color.

export type Creator = { name: string; avatar_path: string | null };
export type StripLink = { label: string; url: string };

export default function CreatorStrip({
  creator, links, repoUrl,
}: {
  creator: Creator | null;
  links: StripLink[];
  repoUrl: string | null;
}) {
  const name = creator?.name?.trim();
  if (!name) return null; // no owner row -> no strip (never invent a person)
  const initial = name.slice(0, 1).toUpperCase();
  const linkList = (links ?? []).filter((l): l is StripLink =>
    !!l && typeof l.url === "string");

  return (
    <div className="cf0-cstrip" aria-label="creator">
      <span className="cf0-cs-avatar" aria-hidden="true">
        {creator?.avatar_path
          ? <img src={creator.avatar_path} alt="" loading="lazy" />
          : <span className="cf0-cs-initial">{initial}</span>}
      </span>
      <span className="cf0-cs-id">
        <span className="cf0-cs-name">{name}</span>
        <span className="cf0-cs-badge mono">OWNER</span>
      </span>
      {(repoUrl || linkList.length > 0) && (
        <span className="cf0-cs-links">
          {repoUrl && <a className="cf0-cs-link mono" href={repoUrl} rel="noopener noreferrer">repo ↗</a>}
          {linkList.map((l, i) => (
            <a key={i} className="cf0-cs-link mono" href={l.url} rel="noopener noreferrer">{l.label || l.url}</a>
          ))}
        </span>
      )}
    </div>
  );
}
