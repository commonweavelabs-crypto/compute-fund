"use client";

// GUI 12/18 — the "+ stack" chip on every project card: one click drops the
// project into the active draft stack AND pops the floating stack bar open so
// the user sees what is waiting. Dispatches the site-wide event the bar knows.
export default function AddToStack({ slug, name }: { slug: string; name: string }) {
  return (
    <span
      role="button"
      tabIndex={0}
      aria-label={`add ${name} to my stack`}
      className="cf0-tagchip mono cf0-stackchip"
      style={{ cursor: "pointer", borderColor: "rgba(92,254,157,0.55)", color: "#5CFE9D" }}
      onClick={e => {
        e.preventDefault();
        e.stopPropagation();
        window.dispatchEvent(new CustomEvent("cf-stack-add", { detail: { slug, name } }));
      }}
      onKeyDown={e => {
        if (e.key === "Enter" || e.key === " ") {
          e.preventDefault();
          e.stopPropagation();
          window.dispatchEvent(new CustomEvent("cf-stack-add", { detail: { slug, name } }));
        }
      }}
    >
      + stack
    </span>
  );
}
