"use client";

// CF-S51 creator strip (blueprint: "rounded avatar + name + owner badge; links
// row (linktree pattern: site, socials, repo) - owner-editable"). The data
// arrives from pubproj (owner display_name + avatar_path + the project's
// links/repo_url). Honest absence: no avatar -> the name's initial in a
// rounded plate (never a broken image); the OWNER badge marks the person as
// the project's owner of record (the claim law's identity, rendered).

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
    <div className="cf-cstrip" aria-label="creator">
      <style>{CSS}</style>
      <span className="cf-cs-avatar" aria-hidden="true">
        {creator?.avatar_path
          ? <img src={creator.avatar_path} alt="" loading="lazy" />
          : <span className="cf-cs-initial">{initial}</span>}
      </span>
      <span className="cf-cs-id">
        <span className="cf-cs-name">{name}</span>
        <span className="cf-cs-badge mono">OWNER</span>
      </span>
      {(repoUrl || linkList.length > 0) && (
        <span className="cf-cs-links">
          {repoUrl && <a className="cf-cs-link mono" href={repoUrl} rel="noopener noreferrer">repo ↗</a>}
          {linkList.map((l, i) => (
            <a key={i} className="cf-cs-link mono" href={l.url} rel="noopener noreferrer">{l.label || l.url}</a>
          ))}
        </span>
      )}
    </div>
  );
}

const CSS = `
  .cf-cstrip { display: flex; align-items: center; gap: 12px; flex-wrap: wrap; margin: 16px 0 4px; padding: 10px 14px; border: 1px solid rgba(255,255,255,0.10); border-radius: 12px; background: rgba(255,255,255,0.02); }
  .cf-cs-avatar { width: 44px; height: 44px; border-radius: 50%; overflow: hidden; border: 1px solid rgba(92,254,157,0.35); background: rgba(92,254,157,0.08); display: inline-flex; align-items: center; justify-content: center; flex: 0 0 44px; }
  .cf-cs-avatar img { width: 100%; height: 100%; object-fit: cover; }
  .cf-cs-initial { color: #5CFE9D; font-size: 18px; font-weight: 600; }
  .cf-cs-id { display: inline-flex; align-items: center; gap: 8px; }
  .cf-cs-name { font-size: 14px; }
  .cf-cs-badge { font-size: 9.5px; letter-spacing: 1.5px; color: #5CFE9D; border: 1px solid rgba(92,254,157,0.45); border-radius: 5px; padding: 2px 6px; }
  .cf-cs-links { display: inline-flex; gap: 8px; flex-wrap: wrap; margin-left: auto; }
  .cf-cs-link { font-size: 11.5px; color: #cfd6dd; border: 1px solid rgba(255,255,255,0.14); border-radius: 7px; padding: 4px 10px; text-decoration: none; }
  .cf-cs-link:hover { border-color: rgba(92,254,157,0.45); color: #5CFE9D; }
`;
