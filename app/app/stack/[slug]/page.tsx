import { Suspense } from "react";
import StackView from "./stack-view";
import type { Metadata } from "next";

// runtime data reads by design (client fetches API); block prerender like the homepage.
export const instant = false;

export default async function StackPage({ params }: { params: Promise<{ slug: string }> }) {
  const { slug } = await params;
  return (
    <Suspense fallback={<main className="wrap"><p className="onedim">loading…</p></main>}>
      <StackView slug={slug} />
    </Suspense>
  );
}
