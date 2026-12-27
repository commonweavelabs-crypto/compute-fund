import { currentUser } from "./auth";

// CF-S15 (spec of record: docs/SPECS/DEV-SPACE-AND-ADMIN-DASHBOARD-SPEC.md):
// the ONE admin gate. The admin mechanism of record = the BUILT users.role=
// 'admin' flag (the D-TAKEDOWN door + e2e-d-takedown.py prove it; a single
// flag on the users row, NOT a new account type - the Accounts Charter law;
// a parallel is_admin column would be a second source of truth for the same
// fact). Anon = 401 NAMING (the family sign-in law); signed-in non-admin =
// 404 (the spec law: an admin route 404s for non-admins - not 403-blur).
// NOTE (recorded drift): the EXISTING /api/admin/takedown door keeps its
// proven 401/403 behavior (e2e-d-takedown.py check 6b asserts 403); this
// gate governs the CF-S15 doors + the /admin page.
export type AdminUser = { id: string };
export type AdminGate = { user: AdminUser } | { error: string; status: number };

export async function requireAdmin(): Promise<AdminGate> {
  const user = (await currentUser()) as { id: string; role?: string } | null;
  if (!user) return { error: "Sign in first.", status: 401 };
  if (user.role !== "admin") return { error: "Not found.", status: 404 };
  return { user: { id: user.id } };
}