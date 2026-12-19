"use client";

// ── SFX gate: one preference, every platform sound obeys ──
// The master toggle lives in the header (an icon-only speaker, kept subtle)
// + the same switch in platform settings. ON by default; the user's choice
// persists (localStorage) until they change it. Site-wide sync via the
// 'cf-sounds' event (header ⇄ settings ⇄ sounds).

const KEY = "cf-sounds";

export function soundsOn(): boolean {
  try { return localStorage.getItem(KEY) !== "off"; } catch { return true; }
}

export function setSoundsOn(v: boolean) {
  try { localStorage.setItem(KEY, v ? "on" : "off"); } catch { /* ignore */ }
  try { window.dispatchEvent(new CustomEvent("cf-sounds", { detail: v })); } catch { /* ignore */ }
}

const cache = new Map<string, HTMLAudioElement>();

export function playSfx(src: string, volume = 0.5): void {
  if (!soundsOn()) return;
  try {
    let a = cache.get(src);
    if (!a) { a = new Audio(src); cache.set(src, a); }
    a.currentTime = 0;
    a.volume = volume;
    void a.play().catch(() => { /* silent-safe */ });
  } catch { /* silent-safe */ }
}
