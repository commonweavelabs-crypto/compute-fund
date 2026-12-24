"use client";
// CF-S41 build step 2: the sponsor account page (SPONSOR-LEDGER-SPEC.md §4.1).
// The flow is no longer curl-only: register -> proof token (shown once) ->
// domain verify -> attribution toggle -> logo. The page is a PURE CONSUMER of
// the step-1 doors (the modular law: never a second implementation) - every
// 4XX rule NAMING itself is the door's, surfaced verbatim. THE BADGE LAW is
// visible here: unverified org names render WITHOUT badge/logo styling.
import { useEffect, useState } from "react";
import Link from "next/link";

type Me = { display_name: string; email: string } | null;
type Sponsor = {
  id: string; slug: string; legal_name: string; contact: string; domain: string;
  proof_token: string; verified_at: string | null; proof_method: string | null;
  logo_path: string | null; attribution_default: number;
  terms_accepted_at: string; created_at: string;
};

export default function SponsorsPage() {
  const [me, setMe] = useState<Me>(null);
  const [sponsors, setSponsors] = useState<Sponsor[]>([]);
  const [loading, setLoading] = useState(true);
  // register form
  const [legalName, setLegalName] = useState("");
  const [contact, setContact] = useState("");
  const [domain, setDomain] = useState("");
  const [terms, setTerms] = useState(false);
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState("");
  // the proof_token is returned ONCE (the store-at-mint family law)
  const [minted, setMinted] = useState<{ slug: string; proof_token: string; verify_hint: string } | null>(null);
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    fetch("/api/account").then((r) => r.json()).then((d) => {
      if (d.user) setMe(d.user);
      loadSponsors();
      setLoading(false);
    }).catch(() => setLoading(false));
  }, []);

  async function loadSponsors() {
    const r = await fetch("/api/sponsors").catch(() => null);
    if (r && r.ok) setSponsors((await r.json()).sponsors ?? []);
  }

  async function register() {
    setBusy(true); setNote(""); setCopied(false);
    const r = await fetch("/api/sponsors", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ legal_name: legalName, contact, domain, terms_accepted: terms }),
    });
    const d = await r.json().catch(() => ({}));
    setBusy(false);
    if (!r.ok) { setNote(d.error ?? "Registration failed."); return; }
    setMinted({ slug: d.sponsor.slug, proof_token: d.proof_token, verify_hint: d.verify_hint });
    setLegalName(""); setContact(""); setDomain(""); setTerms(false);
    loadSponsors();
  }

  async function verifyNow(slug: string) {
    setBusy(true); setNote("");
    const r = await fetch("/api/sponsors/verify", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ slug }),
    });
    const d = await r.json().catch(() => ({}));
    setBusy(false);
    if (!r.ok) {
      // the DNS honest-error text surfaces VERBATIM - never a silent pass
      setNote(d.error ?? `Verification failed (${r.status}).`);
      return;
    }
    setNote(`Verified via ${d.proof_method ?? "domain proof"} - the badge law now applies.`);
    loadSponsors();
  }

  async function toggleAttribution(s: Sponsor) {
    setBusy(true); setNote("");
    const r = await fetch("/api/sponsors", {
      method: "PATCH", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ slug: s.slug, attribution_default: s.attribution_default ? 0 : 1 }),
    });
    const d = await r.json().catch(() => ({}));
    setBusy(false);
    if (!r.ok) { setNote(d.error ?? "Toggle failed."); return; }
    setNote("Attribution default flipped - it governs FUTURE funding events; past rows are never rewritten.");
    loadSponsors();
  }

  async function uploadLogo(s: Sponsor, f: File | undefined) {
    if (!f) return;
    setBusy(true); setNote("");
    const fd = new FormData(); fd.set("file", f); fd.set("kind", "logo");
    const up = await fetch("/api/upload", { method: "POST", body: fd });
    const ud = await up.json().catch(() => ({}));
    if (!up.ok || !ud.path) {
      setBusy(false);
      setNote(ud.error ?? "Logo upload failed.");
      return;
    }
    const r = await fetch("/api/sponsors", {
      method: "PATCH", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ slug: s.slug, logo_path: ud.path }),
    });
    const d = await r.json().catch(() => ({}));
    setBusy(false);
    if (!r.ok) { setNote(d.error ?? "Logo path save failed."); return; }
    setNote("Logo saved - it renders with the badge only while the account is VERIFIED.");
    loadSponsors();
  }

  return (
    <main className="wrap" style={{ maxWidth: 720 }}>
      <section className="orgpage" style={{ padding: "26px 0 40px" }}>
        <h1 style={{ fontSize: "clamp(1.6rem, 4vw, 2.2rem)", margin: "0 0 6px", letterSpacing: "-0.02em" }}>Sponsor accounts</h1>
        <p className="mono" style={{ opacity: 0.65, margin: 0, fontSize: "0.85rem" }}>
          fund like a patron, show the badge only when verified - unverified org names never render a badge or logo (§4.1)
        </p>

        {loading ? (
          <p className="onedim" style={{ marginTop: 18 }}>loading...</p>
        ) : !me ? (
          <p className="onedim" style={{ marginTop: 18 }}>Not signed in. <Link href="/login">Log in</Link></p>
        ) : (
        <>
          <h2 className="mono" style={{ opacity: 0.6, margin: "26px 0 4px", fontSize: "0.8rem", letterSpacing: "0.08em", textTransform: "uppercase" }}>Register a sponsor account</h2>
          <div style={{ display: "grid", gap: 10, padding: "12px 0", borderTop: "1px solid rgba(255,255,255,0.06)" }}>
            <label style={{ display: "grid", gap: 4, fontSize: "0.9rem" }}>
              Legal name
              <input value={legalName} onChange={(e) => setLegalName(e.target.value)} placeholder="e.g. ACME Robotics Inc."
                style={{ background: "transparent", color: "inherit", border: "1px solid rgba(255,255,255,0.2)", padding: "8px 10px", borderRadius: 6 }} />
            </label>
            <label style={{ display: "grid", gap: 4, fontSize: "0.9rem" }}>
              One contact (email or URL)
              <input value={contact} onChange={(e) => setContact(e.target.value)} placeholder="e.g. sponsors@acme.com"
                style={{ background: "transparent", color: "inherit", border: "1px solid rgba(255,255,255,0.2)", padding: "8px 10px", borderRadius: 6 }} />
            </label>
            <label style={{ display: "grid", gap: 4, fontSize: "0.9rem" }}>
              Domain (the verification lane)
              <input value={domain} onChange={(e) => setDomain(e.target.value)} placeholder="e.g. acme.com"
                style={{ background: "transparent", color: "inherit", border: "1px solid rgba(255,255,255,0.2)", padding: "8px 10px", borderRadius: 6 }} />
            </label>
            <label style={{ display: "flex", alignItems: "center", gap: 8, fontSize: "0.9rem" }}>
              <input type="checkbox" checked={terms} onChange={(e) => setTerms(e.target.checked)} />
              I accept the sponsor terms (§4.1) - sponsorship is a stamp, never steering.
            </label>
            <button onClick={register} disabled={busy || !legalName.trim() || !contact.trim() || !domain.trim() || !terms}
              style={{ justifySelf: "start", padding: "9px 16px", borderRadius: 8, border: "1px solid rgba(255,255,255,0.25)", background: "transparent", color: "inherit", cursor: "pointer" }}>
              {busy ? "working..." : "REGISTER"}
            </button>
          </div>

          {minted && (
            <div style={{ marginTop: 12, padding: "12px 14px", border: "1px solid rgba(120,220,140,0.45)", borderRadius: 8 }}>
              <div className="mono" style={{ fontSize: "0.75rem", opacity: 0.7, textTransform: "uppercase", letterSpacing: "0.08em" }}>shown once — store it now</div>
              <div className="mono" style={{ wordBreak: "break-all", margin: "6px 0", fontSize: "0.9rem" }}>{minted.proof_token}</div>
              <button onClick={() => { navigator.clipboard.writeText(minted.proof_token).then(() => { setCopied(true); setTimeout(() => setCopied(false), 1500); }); }}
                style={{ padding: "6px 12px", borderRadius: 6, border: "1px solid rgba(255,255,255,0.25)", background: "transparent", color: "inherit", cursor: "pointer" }}>
                {copied ? "COPIED" : "COPY"}
              </button>
              <div className="mono" style={{ fontSize: "0.78rem", opacity: 0.75, marginTop: 8, lineHeight: 1.5 }}>
                {minted.verify_hint}
              </div>
              <div className="mono" style={{ fontSize: "0.78rem", opacity: 0.6, marginTop: 6 }}>
                the account is UNVERIFIED until the TXT record is published - it renders WITHOUT badge or logo until then
              </div>
            </div>
          )}

          <h2 className="mono" style={{ opacity: 0.6, margin: "26px 0 4px", fontSize: "0.8rem", letterSpacing: "0.08em", textTransform: "uppercase" }}>Your sponsor accounts</h2>
          {sponsors.length === 0 ? (
            <p className="onedim" style={{ padding: "12px 0" }}>No sponsor accounts yet - registered accounts land here with their proof token and verification state.</p>
          ) : (
            <div style={{ borderTop: "1px solid rgba(255,255,255,0.06)" }}>
              {sponsors.map((s) => {
                const verified = Boolean(s.verified_at);
                return (
                  <div key={s.id} style={{ display: "grid", gap: 8, padding: "14px 0", borderTop: "1px solid rgba(255,255,255,0.06)" }}>
                    <div style={{ display: "flex", alignItems: "baseline", gap: 10, flexWrap: "wrap" }}>
                      <span style={{ fontSize: "1rem" }}>{s.legal_name}</span>
                      <span className="mono" style={{ opacity: 0.55, fontSize: "0.75rem" }}>{s.slug}</span>
                      {verified ? (
                        <span className="mono" style={{ fontSize: "0.72rem", color: "#80c090" }}>
                          VERIFIED{s.verified_at ? ` · ${s.verified_at.slice(0, 10)}` : ""}{s.proof_method ? ` · ${s.proof_method}` : ""}
                        </span>
                      ) : (
                        <span className="mono" style={{ fontSize: "0.72rem", color: "#e0b060" }}>UNVERIFIED</span>
                      )}
                    </div>
                    {/* THE BADGE LAW, visible: an unverified row renders NO logo */}
                    {verified && s.logo_path && (
                      // eslint-disable-next-line @next/next/no-img-element
                      <img src={s.logo_path} alt={`${s.legal_name} logo`} style={{ width: 48, borderRadius: 6 }} />
                    )}
                    <div className="mono" style={{ opacity: 0.68, fontSize: "0.8rem", lineHeight: 1.5 }}>
                      contact {s.contact} · domain {s.domain} · proof token {s.proof_token}
                    </div>
                    {!verified && (
                      <div style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
                        <button onClick={() => verifyNow(s.slug)} disabled={busy}
                          style={{ padding: "6px 12px", borderRadius: 6, border: "1px solid rgba(224,176,96,0.5)", background: "transparent", color: "inherit", cursor: "pointer", fontSize: "0.82rem" }}>
                          VERIFY DOMAIN
                        </button>
                        <span className="mono" style={{ opacity: 0.55, fontSize: "0.72rem" }}>
                          publish the proof token as a TXT record on {s.domain}, then verify
                        </span>
                      </div>
                    )}
                    <div style={{ display: "flex", gap: 14, alignItems: "center", flexWrap: "wrap" }}>
                      <label style={{ display: "flex", alignItems: "center", gap: 8, fontSize: "0.85rem" }}>
                        <input type="checkbox" checked={!!s.attribution_default} disabled={busy}
                          onChange={() => toggleAttribution(s)} />
                        attribute my funding by default
                        <span className="mono" style={{ opacity: 0.55, fontSize: "0.72rem" }}>
                          (governs FUTURE events - past rows never rewritten)
                        </span>
                      </label>
                      <label className="mono" style={{ fontSize: "0.75rem", opacity: 0.75 }}>
                        logo
                        <input type="file" accept="image/png,image/jpeg,image/webp,image/svg+xml"
                          disabled={busy} onChange={(e) => uploadLogo(s, e.target.files?.[0])} />
                      </label>
                    </div>
                  </div>
                );
              })}
            </div>
          )}
          {note && <p className="mono" style={{ margin: "14px 0 0", fontSize: "0.85rem", opacity: 0.85 }}>{note}</p>}
          <p className="mono" style={{ marginTop: 22, fontSize: "0.78rem", opacity: 0.5, lineHeight: 1.6 }}>
            verified sponsors fund like any patron and may opt in to public attribution on their own funding events -
            a stamp, never steering (§4.1 / anti-capture §3). See docs/SPECS/SPONSOR-LEDGER-SPEC.md.
          </p>
        </>
        )}
      </section>
    </main>
  );
}