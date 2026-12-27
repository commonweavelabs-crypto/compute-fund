"use client";
// CF-S77: the header bell - the notification center's surface (Gui 12/28
// order: Facebook-style bell + dropdown). SESSION-GATED: the parent mounts
// it only when a session resolves, so the anonymous surface stays clean
// (the row's 'noindex law respected' - no new public crawlable surface).
//
// THE READ LAW: everything rides the /api/notifications GET + POST-read pair
// (the session-gated doors); this component never touches the DB. Fail-safe
// law inherited from the emission side: an unreadable bell is an empty bell,
// never a crash (the /api/session catch pattern verbatim).
//
// Glyph law: an inline SVG bell (no emoji - the CF-S69 glyph rule); the
// unread dot is a CSS element with the count (99+ capped). Theme law: every
// color is a cf0-* class on var(--tokens) in globals.css (the dual-theme
// skeleton, P0-02) - no hardcoded hex here.
import { useCallback, useEffect, useRef, useState } from "react";

type NotifItem = {
  id: string;
  kind: string;
  project_slug: string | null;
  title: string;
  sub: string | null;
  created_at: string;
  read_at: string | null;
};

// created_at is ISO-8601 UTC (the write law): render the readable slice,
// never re-derive a timezone (honesty law: what the row stamped is what shows).
const fmtTime = (iso: string): string => {
  if (typeof iso !== "string" || iso.length < 16) return "";
  return iso.slice(5, 16).replace("T", " ") + " UTC";
};

export function NotificationBell() {
  const [open, setOpen] = useState(false);
  const [items, setItems] = useState<NotifItem[]>([]);
  const [unread, setUnread] = useState(0);
  const wrapRef = useRef<HTMLDivElement>(null);

  const load = useCallback(async () => {
    try {
      const r = await fetch("/api/notifications", { cache: "no-store" });
      if (!r.ok) return; // an unreadable session/bell is an empty bell, never a crash
      const j = await r.json();
      if (j && Array.isArray(j.notifications)) {
        setItems(j.notifications as NotifItem[]);
        setUnread(Number(j.unread) || 0);
      }
    } catch { /* fail-safe: the dot stays as-is; the next open retries */ }
  }, []);

  // The dot must be fresh on mount (the header promotes the session on mount;
  // the bell rides the same lifecycle).
  useEffect(() => { load(); }, [load]);

  // Close on Escape + outside click (the user-menu interaction pattern).
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => { if (e.key === "Escape") setOpen(false); };
    const onClick = (e: MouseEvent) => {
      if (wrapRef.current && !wrapRef.current.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener("keydown", onKey);
    document.addEventListener("mousedown", onClick);
    return () => {
      document.removeEventListener("keydown", onKey);
      document.removeEventListener("mousedown", onClick);
    };
  }, [open]);

  const markOne = async (id: string) => {
    try {
      await fetch("/api/notifications/read", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ ids: [id] }),
      });
    } catch { /* fail-safe: the reload below re-syncs the truth */ }
    load();
  };
  const markAll = async () => {
    try {
      await fetch("/api/notifications/read", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({}),
      });
    } catch { /* fail-safe */ }
    load();
  };

  const renderItem = (n: NotifItem, interactive: boolean) => {
    const cls = "cf0-notifitem" + (n.read_at ? "" : " unread");
    const inner = (
      <>
        <span className="t">{n.title}</span>
        {n.sub ? <span className="s">{n.sub}</span> : null}
        <span className="d">{fmtTime(n.created_at)}</span>
      </>
    );
    if (interactive && n.project_slug) {
      return (
        <a
          key={n.id}
          className={cls}
          href={`/p/${n.project_slug}`}
          onClick={() => markOne(n.id)}
        >
          {inner}
        </a>
      );
    }
    return (
      <button key={n.id} type="button" className={cls} onClick={() => markOne(n.id)}>
        {inner}
      </button>
    );
  };

  return (
    <div className="cf0-bellwrap" ref={wrapRef}>
      <button
        type="button"
        className="cf0-bell"
        aria-haspopup="menu"
        aria-expanded={open}
        aria-label={unread > 0 ? `Notifications, ${unread} unread` : "Notifications"}
        onClick={() => { setOpen((o) => !o); if (!open) load(); }}
      >
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
          <path d="M18 8a6 6 0 0 0-12 0c0 7-3 9-3 9h18s-3-2-3-9" />
          <path d="M13.7 21a2 2 0 0 1-3.4 0" />
        </svg>
        {unread > 0 && (
          <span className="cf0-bell-dot" aria-hidden="true">{unread > 99 ? "99+" : unread}</span>
        )}
      </button>
      {open && (
        <div className="cf0-notifmenu" role="menu" aria-label="Notifications">
          <div className="cf0-notifhead">
            <b>NOTIFICATIONS</b>
            {unread > 0 && (
              <button type="button" className="cf0-notifmark" onClick={markAll}>
                mark all read
              </button>
            )}
          </div>
          <div className="cf0-notiflist">
            {items.length === 0 && <div className="cf0-notifempty">No notifications yet.</div>}
            {items.map((n) => renderItem(n, true))}
          </div>
        </div>
      )}
    </div>
  );
}