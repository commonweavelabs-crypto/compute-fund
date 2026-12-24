// CF-S31: the 404 boundary for the milestone full page segment - the rule is
// NAMED on the page, never a silent miss: a milestone id resolves against the
// project's protocol-spine stations and its ledger rows only; an id that
// exists in neither is a 404 (rows are never invented). The project-level
// laws land here too: an unknown or takedown-hidden project, or a draft that
// is private to its owner, serves the same 404.
import Link from "next/link";

export default function MilestoneFullPageNotFound() {
  return (
    <main style={{ maxWidth: 720, margin: "0 auto", padding: "48px 20px", lineHeight: 1.6 }}>
      <h1>404 - this milestone is not on this project</h1>
      <p>
        Milestone ids resolve against the project&apos;s protocol-spine stations and its ledger rows only.
        An id that exists in neither is a 404 - rows are never invented. Project-level laws land here too:
        an unknown or takedown-hidden project, or a draft that is private to its owner, serves the same 404.
      </p>
      <p>
        <Link href="/">back to the platform</Link>
      </p>
    </main>
  );
}