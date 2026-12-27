import { NextResponse } from "next/server";
import { db } from "../../../../lib/db";
import { recordFund } from "../../../../lib/discover";
import { verifyStripeSignature } from "../../../../lib/stripe";
import { emitFunding } from "../../../../lib/notifications"; // CF-S77: the funding confirmation point

// Stripe webhook: the ONLY place a pending donation (demo: 2) becomes real (demo: 0).
// Signature-verified against raw body; idempotent on session id; unknown/foreign events
// are 200-acknowledged without writes (Stripe retries failures we actually can't handle).
export async function POST(req: Request) {
  const secret = process.env.STRIPE_WEBHOOK_SECRET;
  if (!secret) return NextResponse.json({ error: "Webhook not configured." }, { status: 500 });
  const raw = await req.text();
  if (!verifyStripeSignature(raw, req.headers.get("Stripe-Signature"), secret)) {
    return NextResponse.json({ error: "Bad signature." }, { status: 400 });
  }
  const event = JSON.parse(raw) as {
    type: string;
    data: { object: { id: string; payment_status?: string } };
  };
  if (event.type !== "checkout.session.completed") {
    return NextResponse.json({ received: true, ignored: event.type });
  }
  const session = event.data.object;
  const row = db.prepare("SELECT id, demo FROM donations WHERE stripe_ref = ?").get(session.id) as
    { id: string; demo: number } | undefined;
  if (!row) return NextResponse.json({ received: true, unknown_session: true });
  if (row.demo === 0) return NextResponse.json({ received: true, already_confirmed: true }); // idempotent
  if (session.payment_status && session.payment_status !== "paid") {
    return NextResponse.json({ received: true, awaiting_payment: session.payment_status });
  }
  db.prepare("UPDATE donations SET demo = 0 WHERE id = ?").run(row.id);
  // D5: the pending donation just became REAL money (demo 2 -> 0) — that is the
  // moment it counts. user_id/project_id ride the donation row (the webhook has
  // no session); the donation row carries both.
  const don = db.prepare("SELECT user_id, project_id, amount_cents FROM donations WHERE id = ?").get(row.id) as
    { user_id: string; project_id: string; amount_cents: number } | undefined;
  if (don) recordFund(don.project_id, don.user_id);
  // CF-S77 funding emission (the confirmation point): pending money (demo 2)
  // became REAL here (demo 2 -> 0) - the owner hears it NOW, never at insert
  // (insertDonation skips demo:2 rows - unconfirmed money is not news).
  // Fail-safe: emitFunding swallows its own errors (the confirmation law).
  if (don) emitFunding({ projectId: don.project_id, donorId: don.user_id, amountCents: Number(don.amount_cents ?? 0) });
  return NextResponse.json({ received: true, confirmed: row.id });
}
