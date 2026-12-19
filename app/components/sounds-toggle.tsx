"use client";

// The SFX master toggle: an icon-only speaker in the header (kept subtle, no
// crowding) + the same switch lives in platform settings; both components
// render this one. ON by default; the choice persists per browser.

import { useEffect, useState } from "react";
import { soundsOn, setSoundsOn } from "./sfx";

export function SoundsToggle({ label = "sounds" }: { label?: string }) {
  const [on, setOn] = useState(true);
  useEffect(() => {
    setOn(soundsOn());
    const sync = () => setOn(soundsOn());
    window.addEventListener("cf-sounds", sync as EventListener);
    window.addEventListener("storage", sync as EventListener);
    return () => {
      window.removeEventListener("cf-sounds", sync as EventListener);
      window.removeEventListener("storage", sync as EventListener);
    };
  }, []);
  return (
    <button
      onClick={() => setSoundsOn(!on)}
      aria-pressed={on}
      aria-label={on ? `${label} on — turn sounds off` : `${label} off — turn sounds on`}
      title={on ? "Sounds on — click to silence the platform" : "Sounds off — click to bring them back"}
      style={{ width: 30, height: 30, borderRadius: 8, border: on ? "1px solid rgba(92,254,157,0.5)" : "1px solid rgba(255,255,255,0.25)",
               background: "transparent", cursor: "pointer", display: "inline-flex", alignItems: "center", justifyContent: "center",
               color: on ? "#5CFE9D" : "inherit", opacity: on ? 1 : 0.7, padding: 0, flexShrink: 0 }}>
      <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        <path d="M11 5 6 9H2v6h4l5 4V5z" />
        {on ? (
          <>
            <path d="M15.5 8.5a5 5 0 0 1 0 7" />
            <path d="M18.5 5.5a9 9 0 0 1 0 13" />
          </>
        ) : (
          <line x1="16" y1="9" x2="22" y2="15" />
        )}
        {on ? null : <line x1="22" y1="9" x2="16" y2="15" />}
      </svg>
    </button>
  );
}

export default SoundsToggle;
