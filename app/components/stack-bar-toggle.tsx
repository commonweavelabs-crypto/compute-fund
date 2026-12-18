"use client";

// GUI 12/18 — the "create stack" toggle: opens/closes the floating stack bar
// (site-wide). The header buttons and page CTAs share this one control.
export default function StackBarToggle({ label, primary }: { label: string; primary?: boolean }) {
  return (
    <button
      onClick={() => window.dispatchEvent(new CustomEvent("cf-stackbar"))}
      style={{
        padding: "9px 16px", borderRadius: 10, cursor: "pointer", fontSize: "0.88rem",
        background: primary ? "#5CFE9D" : "transparent",
        color: primary ? "#060E17" : "inherit",
        border: primary ? "1px solid #5CFE9D" : "1px solid rgba(255,255,255,0.25)",
        fontWeight: primary ? 700 : 400,
      }}
    >
      {label}
    </button>
  );
}
