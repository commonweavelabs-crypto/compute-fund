"use client";
// Beta banner (CF-S12 deliverable 5): a full-width header-top ribbon. The
// caller owns placement and passes the one-line label; this component only
// renders text over a red-tinted panel. NOT mounted anywhere by this task.
export default function BetaBanner({ betaLabel }: { betaLabel: string }) {
  if (!betaLabel) return null;
  return (
    <div className="cf-beta-banner mono" role="status">
      {betaLabel}
    </div>
  );
}
