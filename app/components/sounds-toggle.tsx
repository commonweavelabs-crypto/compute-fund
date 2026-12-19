"use client";

// The SFX master toggle — a real sliding switch (the platform-settings
// toggle's language), with the speaker glyph riding inside the knob:
// sound-waves when on, a mute-slash when off. Same preference everywhere.

import { useEffect, useState } from "react";
import { soundsOn, setSoundsOn } from "./sfx";

function SpeakerGlyph({ on }: { on: boolean }) {
  return (
    <svg width="11" height="11" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" style={{ color: on ? "#060E17" : "#060E17" }}>
      <path d="M11 5 6 9H2v6h4l5 4V5z" />
      {on ? (
        <>
          <path d="M15.5 8.5a5 5 0 0 1 0 7" />
          <path d="M18.5 5.5a9 9 0 0 1 0 13" />
        </>
      ) : (
        <>
          <line x1="16" y1="9" x2="22" y2="15" />
          <line x1="22" y1="9" x2="16" y2="15" />
        </>
      )}
    </svg>
  );
}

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
      role="switch"
      aria-checked={on}
      aria-label={on ? `${label} on — turn sounds off` : `${label} off — turn sounds on`}
      title={on ? "Sounds on — click to silence the platform" : "Sounds off — click to bring them back"}
      style={{
        width: 46, height: 26, borderRadius: 13, position: "relative",
        border: "1px solid rgba(255,255,255,0.18)", cursor: "pointer",
        background: on ? "var(--acc, #5CFE9D)" : "rgba(255,255,255,0.08)",
        transition: "background 0.15s ease", flexShrink: 0, padding: 0,
        display: "inline-flex", alignItems: "center", justifyContent: "center",
      }}
    >
      <span style={{
        position: "absolute", top: 2, left: on ? 24 : 2, width: 20, height: 20,
        borderRadius: "50%", background: on ? "#fff" : "rgba(255,255,255,0.55)",
        transition: "left 0.15s ease", display: "inline-flex", alignItems: "center", justifyContent: "center",
      }}>
        <SpeakerGlyph on={on} />
      </span>
    </button>
  );
}

export default SoundsToggle;
