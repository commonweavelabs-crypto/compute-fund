"use client";

// CF-S28 step 1 (spec V3-17): the per-project listening space - three
// channels: PROPOSE (the community tray: drafts awaiting the owner's review),
// RESPOND (comments on milestones, weighted by standing), FLAGS (negative
// signals carrying a reason - a signal to the owner + platform admins,
// never an automatic cancellation), plus the owner signal digest (mechanical
// standing-weighted counts; the AI summary arrives with CF-S30).
//
// Client-rendered shell (the CF-S32 dashboard pattern): the API contract
// carries the payload (DOM-level rendering is browser-lane, recorded).
// The PROPOSE form posts /api/listen/propose (sign-in required - the draft
// carries attribution; a 401 tells the visitor to sign in).
// CF-S28 step 3 (spec V3-17): the ENDORSE affordance per tray draft - "endorsements
// = real energy per the trust ladder, the OWNER decides promotion; nothing
// auto-builds from noise". The tray carries each draft's endorsement count +
// energy as labels; the digest's top-drafts line ranks by energy.
import { useEffect, useState } from "react";

type Draft = {
  id: string; title: string; intent: string; state: string | null;
  reason: string | null;
  created_at: string; author_name: string | null; author_standing: number;
  endorsements: number; endorsement_energy: number;
  via: "agent" | "community";
};

type Thread = {
  milestone_id: string; title: string | null;
  comments: Array<{ id: string; author_name: string | null; standing_snapshot: number; body: string; created_at: string }>;
  flags: Array<{ id: string; author_name: string | null; standing_snapshot: number; reason: string | null; body: string; created_at: string }>;
};

type View = {
  project: { slug: string; name: string };
  is_owner: boolean;
  tray: Draft[];
  channels: { threads: Thread[]; report_count: number };
  digest: {
    flagged_milestones: Array<{ milestone_id: string; title: string | null; flags: number; standing_total: number }>;
    sentiment: {
      comments: { n: number; standing: number };
      flags: { n: number; standing: number };
      reports: { n: number; standing: number };
    };
    top_drafts: Draft[];
    draft_count: number;
    cancelled_count: number;
  };
};

// CF-S28 step 4 (spec V3-17): the OWNER-CANCEL door per tray draft - "only
// owners cancel" (the payload's is_owner gates the control; the SERVER stays
// the law - a stranger's POST 403s naming the rule). "cancelled/abandoned =
// owner ended it, with a reason (stone stays on the line)" + cancel-never-
// delete: the reason is REQUIRED (the flag-reason min-4 mirrored client-side)
// and the cancelled stone STAYS in the tray, rendered honestly. Refresh-after-
// post = the append-only law made visible: a NEW transition appears, nothing
// edited in place. The honeypot input rides the family pattern (bots fill
// the hidden email field -> the server 400s, nothing stored).
function CancelDraftButton({ slug, milestoneId, onPosted }: {
  slug: string; milestoneId: string; onPosted: () => void;
}) {
  const [reason, setReason] = useState("");
  const [email, setEmail] = useState(""); // honeypot (the CF-S29 precedent) - humans never fill it
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const reasonOk = reason.trim().length >= 4;
  async function cancel() {
    setBusy(true); setMsg(null);
    try {
      const r = await fetch("/api/listen/cancel", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ project_slug: slug, milestone_id: milestoneId, reason, email }),
      });
      const j = await r.json().catch(() => ({}));
      if (r.ok) {
        setMsg({ ok: true, text: "cancelled - the stone stays on the line (cancel-never-delete); the reason is on the spine." });
        setReason("");
        onPosted();
      } else {
        setMsg({ ok: false, text: j.error ?? `the cancellation was refused (${r.status}).` });
      }
    } catch {
      setMsg({ ok: false, text: "network error - nothing was stored." });
    }
    setBusy(false);
  }
  return (
    <div style={{ marginTop: 8 }}>
      <input className="mono" style={{ width: "100%", boxSizing: "border-box", padding: "6px 9px", borderRadius: 8, border: "1px solid rgba(128,128,128,0.35)", background: "rgba(128,128,128,0.06)", color: "inherit", fontSize: "0.74rem" }}
        placeholder="cancel reason - REQUIRED (min 4)" value={reason}
        onChange={(e) => setReason(e.target.value)} />
      {/* honeypot: hidden from humans, bots fill it -> the server 400s (CF-S29 precedent) */}
      <input type="text" name="email" value={email} onChange={(e) => setEmail(e.target.value)}
        tabIndex={-1} autoComplete="off" aria-hidden="true"
        style={{ position: "absolute", left: "-9999px", width: 1, height: 1, opacity: 0 }} />
      <button type="button" disabled={busy || !reasonOk} onClick={cancel}
        style={{ marginTop: 6, padding: "4px 10px", borderRadius: 8, border: "1px solid rgba(200,80,80,0.5)", background: "rgba(200,80,80,0.12)", cursor: "pointer", fontSize: "0.7rem" }}>
        {busy ? "cancelling…" : "CANCEL - reason required"}
      </button>
      {msg && (
        <p className="mono" style={{ fontSize: "0.7rem", margin: "6px 0 0", opacity: msg.ok ? 0.85 : 0.75 }}>
          {msg.text}
        </p>
      )}
    </div>
  );
}

// CF-S28 step 3 (spec V3-17): the ENDORSE affordance per tray draft - a
// signed-in user's endorsement is REAL ENERGY per the trust ladder. One
// endorsement per person per draft (the UNIQUE law; the server 409s a
// duplicate, naming the rule). Refresh-after-post = the append-only law
// made visible: the energy label updates on the next payload, nothing
// edited in place. Anonymous = the honest sign-in hint (an endorsement
// carries attribution + weight - the step-1 interpretation (a) family).
function EndorseButton({ slug, milestoneId, signedIn, onPosted }: {
  slug: string; milestoneId: string; signedIn: boolean; onPosted: () => void;
}) {
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);
  const btnStyle: React.CSSProperties = {
    padding: "4px 10px", borderRadius: 8, border: "1px solid rgba(128,128,128,0.4)",
    background: "rgba(128,128,128,0.1)", cursor: "pointer", fontSize: "0.7rem",
  };
  if (!signedIn) {
    return (
      <p className="mono" style={{ fontSize: "0.68rem", opacity: 0.55, margin: "8px 0 0" }}>
        sign in to endorse - an endorsement carries your attribution and weight (words are free; weight is earned).
      </p>
    );
  }
  async function endorse() {
    setBusy(true); setMsg(null);
    try {
      const r = await fetch("/api/listen/endorse", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ project_slug: slug, milestone_id: milestoneId }),
      });
      const j = await r.json().catch(() => ({}));
      if (r.ok) {
        setMsg(`endorsed - standing ${j.standing} (real energy; the owner decides promotion, nothing auto-builds from noise).`);
        onPosted();
      } else {
        setMsg(j.error ?? `the endorsement was refused (${r.status}).`);
      }
    } catch {
      setMsg("network error - nothing was stored.");
    }
    setBusy(false);
  }
  return (
    <div style={{ marginTop: 8 }}>
      <button type="button" disabled={busy} onClick={endorse} style={btnStyle}>
        {busy ? "endorsing…" : "ENDORSE (real energy)"}
      </button>
      {msg && (
        <p className="mono" style={{ fontSize: "0.7rem", margin: "6px 0 0", opacity: 0.8 }}>
          {msg}
        </p>
      )}
    </div>
  );
}

// CF-S28 step 2 (spec V3-17/V3-18): the per-milestone composer - the CF-S31
// page's named slot FILLED ('voicing (the composer) lives in the CF-S28
// listening space' becomes live). It rides the EXISTING /api/comments CF-S29
// spine (ONE SOURCE - zero new write paths, zero server changes): comment +
// flag (reason REQUIRED) per thread. Anonymous voice allowed - standing 0
// (the settled CF-S29 law); the signed-in rate limit, the honeypot and the
// field laws stay SERVER-side (the client mirrors the minimums so the buttons
// disable honestly). Refresh-after-post = the append-only law made visible:
// a NEW post appears, old rows stay forever. The report kind is NOT here:
// the three channels are PROPOSE/RESPOND/FLAGS - report is the V3-14/V3-15
// takedown door, a different entrance (recorded, not invented).
function ThreadComposer({ slug, milestoneId, signedIn, onPosted }: {
  slug: string; milestoneId: string; signedIn: boolean; onPosted: () => void;
}) {
  const [body, setBody] = useState("");
  const [reason, setReason] = useState("");
  const [email, setEmail] = useState(""); // honeypot (the CF-S29 precedent) - humans never fill it
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const bodyOk = body.trim().length >= 4;
  const reasonOk = reason.trim().length >= 4;
  const fieldStyle: React.CSSProperties = {
    width: "100%", boxSizing: "border-box", margin: "4px 0 6px",
    padding: "7px 9px", borderRadius: 8, border: "1px solid rgba(128,128,128,0.35)",
    background: "rgba(128,128,128,0.06)", color: "inherit", fontSize: "0.76rem",
  };
  const btnStyle: React.CSSProperties = {
    padding: "6px 12px", borderRadius: 8, border: "1px solid rgba(128,128,128,0.4)",
    background: "rgba(128,128,128,0.1)", cursor: "pointer", fontSize: "0.74rem",
  };

  async function post(kind: "comment" | "flag") {
    setBusy(true); setMsg(null);
    try {
      const r = await fetch("/api/comments", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          project_slug: slug, milestone_id: milestoneId, kind, body,
          reason: kind === "flag" ? reason : undefined, email,
        }),
      });
      const j = await r.json().catch(() => ({}));
      if (r.ok) {
        setMsg({
          ok: true,
          text: `posted - standing ${j.standing}${signedIn ? "" : " (anonymous: words are free, weight is earned)"}. Append-only: your post is a NEW row; old rows stay forever.`,
        });
        setBody(""); setReason("");
        onPosted();
      } else {
        setMsg({ ok: false, text: j.error ?? `the post was refused (${r.status}).` });
      }
    } catch {
      setMsg({ ok: false, text: "network error - nothing was posted." });
    }
    setBusy(false);
  }

  return (
    <form onSubmit={(e) => { e.preventDefault(); if (bodyOk) post("comment"); }}
      style={{ marginTop: 10, borderTop: "1px dashed rgba(128,128,128,0.3)", paddingTop: 8 }}>
      <textarea style={{ ...fieldStyle, minHeight: 42, resize: "vertical" }}
        placeholder="add to the thread (min 4 characters)" value={body}
        onChange={(e) => setBody(e.target.value)} />
      {/* honeypot: hidden from humans, bots fill it -> the server 400s (CF-S29 precedent) */}
      <input type="text" name="email" value={email} onChange={(e) => setEmail(e.target.value)}
        tabIndex={-1} autoComplete="off" aria-hidden="true"
        style={{ position: "absolute", left: "-9999px", width: 1, height: 1, opacity: 0 }} />
      <button type="submit" disabled={busy || !bodyOk} style={btnStyle}>
        {busy ? "posting…" : "post comment"}
      </button>{" "}
      <input style={{ ...fieldStyle, width: "auto", minWidth: 190, margin: "0 6px 0 0" }}
        placeholder="flag reason - REQUIRED (min 4)" value={reason}
        onChange={(e) => setReason(e.target.value)} />
      <button type="button" disabled={busy || !bodyOk || !reasonOk}
        onClick={() => post("flag")} style={btnStyle}>flag</button>
      <p className="mono" style={{ fontSize: "0.68rem", opacity: 0.55, margin: "6px 0 0" }}>
        {signedIn
          ? "posts carry your standing at post time; the thread is append-only."
          : "anonymous voice is allowed - standing 0. words are free; weight is earned."}
      </p>
      {msg && (
        <p className="mono" style={{ fontSize: "0.72rem", margin: "6px 0 0", opacity: msg.ok ? 0.85 : 0.75 }}>
          {msg.text}
        </p>
      )}
    </form>
  );
}

export default function ListenPage({ params }: { params: Promise<{ slug: string }> }) {
  const [slug, setSlug] = useState<string | null>(null);
  const [view, setView] = useState<View | null>(null);
  const [state, setState] = useState<"loading" | "ok" | "error">("loading");
  const [signedIn, setSignedIn] = useState(false);
  // PROPOSE form state
  const [form, setForm] = useState({ title: "", intent: "", done_criteria: "" });
  const [formState, setFormState] = useState<"idle" | "sending" | "done" | "error">("idle");
  const [formMsg, setFormMsg] = useState("");

  useEffect(() => {
    params.then((p) => setSlug(p.slug));
  }, [params]);

  useEffect(() => {
    if (!slug) return;
    let alive = true;
    (async () => {
      try {
        const s = await fetch(`/api/session`);
        const sj = await s.json().catch(() => ({}));
        if (alive) setSignedIn(Boolean(sj.user));
        const r = await fetch(`/api/listen/${encodeURIComponent(slug)}`);
        if (!r.ok) throw new Error(String(r.status));
        const j = (await r.json()) as View;
        if (alive) { setView(j); setState("ok"); }
      } catch {
        if (alive) setState("error");
      }
    })();
    return () => { alive = false; };
  }, [slug]);

  // CF-S28 step 2: refresh-after-post (the append-only law made visible: the
  // NEW post appears on the next payload; nothing is ever edited in place).
  const reload = async () => {
    if (!slug) return;
    try {
      const r = await fetch(`/api/listen/${encodeURIComponent(slug)}`);
      if (r.ok) setView((await r.json()) as View);
    } catch { /* keep what is on screen - honest */ }
  };

  // CF-S28 step 2: hash-anchored thread scroll - the milestone card's COMMENT
  // button lands here with #<milestone-id>; ledger ids carry spaces/slashes,
  // and HTML ids cannot carry whitespace, so the match is by data-mid attribute.
  useEffect(() => {
    if (state !== "ok" || !view) return;
    const h = window.location.hash.replace(/^#/, "");
    if (!h) return;
    let decoded = h;
    try { decoded = decodeURIComponent(h); } catch { /* keep the raw hash */ }
    for (const el of Array.from(document.querySelectorAll<HTMLElement>("[data-mid]"))) {
      if (el.dataset.mid === decoded) { el.scrollIntoView({ behavior: "smooth", block: "center" }); break; }
    }
  }, [state, view]);

  async function submitDraft(e: React.FormEvent) {
    e.preventDefault();
    if (!slug) return;
    setFormState("sending");
    setFormMsg("");
    try {
      const r = await fetch("/api/listen/propose", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ project_slug: slug, ...form }),
      });
      const j = await r.json().catch(() => ({}));
      if (r.ok) {
        setFormState("done");
        setFormMsg("Draft filed - it fades in the tray until the owner reviews it (words are free; weight is earned).");
        setForm({ title: "", intent: "", done_criteria: "" });
        // refresh the tray so the new draft shows
        const rr = await fetch(`/api/listen/${encodeURIComponent(slug)}`);
        if (rr.ok) setView((await rr.json()) as View);
      } else if (r.status === 401) {
        setFormState("error");
        setFormMsg(j.error ?? "Sign in to propose.");
      } else {
        setFormState("error");
        const errs = Array.isArray(j.errors) ? j.errors.map((e: { field: string; rule: string }) => `${e.field}: ${e.rule}`).join("; ") : "";
        setFormMsg(errs || j.error || "The draft was refused.");
      }
    } catch {
      setFormState("error");
      setFormMsg("Could not reach the platform.");
    }
  }

  const inputStyle: React.CSSProperties = {
    width: "100%", boxSizing: "border-box", margin: "4px 0 10px",
    padding: "8px 10px", borderRadius: 8, border: "1px solid rgba(128,128,128,0.35)",
    background: "rgba(128,128,128,0.06)", color: "inherit", fontSize: "0.8rem",
  };

  return (
    <main style={{ maxWidth: 860, margin: "0 auto", padding: "28px 18px" }}>
      {state === "loading" && <p className="mono" style={{ opacity: 0.6, fontSize: "0.8rem" }}>loading…</p>}
      {state === "error" && <p className="mono" style={{ opacity: 0.6, fontSize: "0.8rem" }}>could not load the listening space.</p>}
      {state === "ok" && view && (
        <>
          <h1 className="mono" style={{ fontSize: "1.15rem", margin: "0 0 4px" }}>Listening · {view.project.name}</h1>
          <p className="mono" style={{ fontSize: "0.74rem", opacity: 0.6, margin: "0 0 22px" }}>
            words are free; weight is earned — drafts fade in the tray, the owner decides promotion, flags never cancel anything.
          </p>

          {/* PROPOSE channel */}
          <section style={{ marginBottom: 30 }}>
            <h2 className="mono" style={{ fontSize: "0.9rem", margin: "0 0 8px" }}>PROPOSE — the tray</h2>
            <p className="mono" style={{ fontSize: "0.74rem", opacity: 0.7, margin: "0 0 12px" }}>
              community drafts awaiting the owner&apos;s review ({view.tray.length} in the tray) — endorsements are real energy; the owner decides promotion, nothing auto-builds from noise.
            </p>
            {view.tray.length === 0 && (
              <p className="mono" style={{ fontSize: "0.76rem", opacity: 0.6 }}>the tray is empty — be the first to draft.</p>
            )}
            {view.tray.map((d) => (
              <div key={d.id} className="mono" style={{ fontSize: "0.78rem", border: "1px solid rgba(128,128,128,0.3)", borderRadius: 10, padding: "10px 12px", marginBottom: 10, background: "rgba(128,128,128,0.05)" }}>
                <strong>{d.title}</strong>{" "}
                <span style={{ opacity: 0.6, fontSize: "0.7rem" }}>
                  [{d.via} · {d.state ?? "—"} · by {d.author_name ?? "anonymous"} · standing {d.author_standing} · endorsed {d.endorsements}× (energy {d.endorsement_energy})]
                </span>
                <p style={{ margin: "6px 0 0", opacity: 0.85 }}>{d.intent}</p>
                {/* CF-S28 step 4 (V3-11): the cancelled stone STAYS on the
                    line - rendered honestly with the owner's reason. */}
                {d.state === "cancelled" && (
                  <p className="mono" style={{ fontSize: "0.7rem", margin: "6px 0 0", opacity: 0.8 }}>
                    CANCELLED - reason: {d.reason ?? "—"} (the stone stays on the line - cancel-never-delete).
                  </p>
                )}
                <EndorseButton slug={view.project.slug} milestoneId={d.id} signedIn={signedIn} onPosted={reload} />
                {/* CF-S28 step 4: the owner's CANCEL door (the server stays
                    the law - is_owner gates the control, a stranger's POST
                    403s naming the rule; only the review lane is cancellable). */}
                {view.is_owner && (d.state === "community-proposal" || d.state === "planned") && (
                  <CancelDraftButton slug={view.project.slug} milestoneId={d.id} onPosted={reload} />
                )}
              </div>
            ))}
            <form onSubmit={submitDraft} style={{ marginTop: 14 }}>
              <h3 className="mono" style={{ fontSize: "0.8rem", margin: "10px 0 4px" }}>file a draft</h3>
              <input className="mono" style={inputStyle} placeholder="title" value={form.title}
                onChange={(e) => setForm({ ...form, title: e.target.value })} />
              <textarea className="mono" style={{ ...inputStyle, minHeight: 60 }} placeholder="intent — what this draft is for" value={form.intent}
                onChange={(e) => setForm({ ...form, intent: e.target.value })} />
              <textarea className="mono" style={{ ...inputStyle, minHeight: 40 }} placeholder="done criteria — how the owner knows it worked" value={form.done_criteria}
                onChange={(e) => setForm({ ...form, done_criteria: e.target.value })} />
              <button className="mono" type="submit" disabled={formState === "sending"}
                style={{ padding: "8px 14px", borderRadius: 8, border: "1px solid rgba(128,128,128,0.4)", background: "rgba(128,128,128,0.1)", cursor: "pointer", fontSize: "0.78rem" }}>
                {formState === "sending" ? "filing…" : "file draft"}
              </button>
              {!signedIn && (
                <p className="mono" style={{ fontSize: "0.72rem", opacity: 0.6 }}>
                  signing in is required to file — a draft carries your attribution (anonymous voice rides the comment/flag channels).
                </p>
              )}
              {formMsg && (
                <p className="mono" style={{ fontSize: "0.74rem", margin: "8px 0 0", opacity: formState === "done" ? 0.85 : 0.75 }}>
                  {formMsg}
                </p>
              )}
            </form>
          </section>

          {/* RESPOND + FLAG channels */}
          <section style={{ marginBottom: 30 }}>
            <h2 className="mono" style={{ fontSize: "0.9rem", margin: "0 0 8px" }}>RESPOND &amp; FLAGS</h2>
            <p className="mono" style={{ fontSize: "0.74rem", opacity: 0.7, margin: "0 0 12px" }}>
              comments weigh by standing; flags carry a reason and signal — they never cancel anything (only owners cancel).
            </p>
            {view.channels.threads.length === 0 && (
              <p className="mono" style={{ fontSize: "0.76rem", opacity: 0.6 }}>no voices yet.</p>
            )}
            {view.channels.threads.map((t) => (
              <div key={t.milestone_id} data-mid={t.milestone_id} className="mono" style={{ fontSize: "0.76rem", border: "1px solid rgba(128,128,128,0.3)", borderRadius: 10, padding: "10px 12px", marginBottom: 10, background: "rgba(128,128,128,0.05)" }}>
                <strong>{t.title ?? t.milestone_id}</strong>{" "}
                <span style={{ opacity: 0.6, fontSize: "0.68rem" }}>{t.milestone_id}</span>
                {t.comments.map((c) => (
                  <p key={c.id} style={{ margin: "6px 0 0", opacity: 0.85 }}>
                    💬 {c.author_name ?? "anonymous"} <span style={{ opacity: 0.6 }}>(standing {c.standing_snapshot})</span>: {c.body}
                  </p>
                ))}
                {t.flags.map((f) => (
                  <p key={f.id} style={{ margin: "6px 0 0", opacity: 0.85 }}>
                    🚩 {f.author_name ?? "anonymous"} <span style={{ opacity: 0.6 }}>(standing {f.standing_snapshot})</span>: {f.body} — reason: {f.reason}
                  </p>
                ))}
                {/* CF-S28 step 2: the per-milestone composer - the CF-S31 page's
                    named slot, live (rides the CF-S29 /api/comments spine). */}
                <ThreadComposer slug={view.project.slug} milestoneId={t.milestone_id} signedIn={signedIn} onPosted={reload} />
              </div>
            ))}
          </section>

          {/* Owner signal digest */}
          <section>
            <h2 className="mono" style={{ fontSize: "0.9rem", margin: "0 0 8px" }}>Signals for the owner</h2>
            <p className="mono" style={{ fontSize: "0.72rem", opacity: 0.6, margin: "0 0 12px" }}>
              mechanical standing-weighted counts — the AI sentiment summary arrives with CF-S30 (AI-SUMMARY labeled, cost visible).
            </p>
            <div className="mono" style={{ fontSize: "0.76rem", border: "1px solid rgba(128,128,128,0.3)", borderRadius: 10, padding: "10px 12px", background: "rgba(128,128,128,0.05)" }}>
              <p style={{ margin: "0 0 6px" }}>
                comments {view.digest.sentiment.comments.n} (standing {view.digest.sentiment.comments.standing}) ·
                flags {view.digest.sentiment.flags.n} (standing {view.digest.sentiment.flags.standing}) ·
                reports {view.digest.sentiment.reports.n} (standing {view.digest.sentiment.reports.standing})
              </p>
              {view.digest.flagged_milestones.length > 0 && (
                <p style={{ margin: "0 0 6px" }}>
                  flagged: {view.digest.flagged_milestones.map((f) => `${f.title ?? f.milestone_id} (${f.flags}×, standing ${f.standing_total})`).join(" · ")}
                </p>
              )}
              {view.digest.top_drafts.length > 0 && (
                <p style={{ margin: 0 }}>
                  top endorsed drafts (real energy first): {view.digest.top_drafts.map((d) => `${d.title} (${d.endorsements}× endorsed, energy ${d.endorsement_energy} · ${d.author_name ?? "anonymous"}, standing ${d.author_standing})`).join(" · ")}
                </p>
              )}
              {/* CF-S28 step 4: the honest cancelled tally - a decided draft
                  leaves the ranking (cancel-never-delete: the stone stays). */}
              {view.digest.cancelled_count > 0 && (
                <p style={{ margin: "6px 0 0" }}>
                  cancelled: {view.digest.cancelled_count} (the stone stays on the line - cancel-never-delete; a decided draft is not a promotion candidate).
                </p>
              )}
            </div>
          </section>
        </>
      )}
    </main>
  );
}