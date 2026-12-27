import { notFound } from "next/navigation";
import { currentUser } from "../../lib/auth";
import AdminDashboard from "./admin-dashboard";

// CF-S15 step 1 (identity + the door): the /admin page is SERVER-gated -
// notFound() for everyone without the admin flag (the spec law: 404 for
// non-admins, not 403-blur; the old client-side denied state dies with it).
// The dashboard is the client module below; it merges WITH the D-TAKEDOWN
// console (the spec modularity law: CF-S15 merges with the existing admin
// module, not around it).
export const instant = false;

export default async function AdminPage() {
  const user = await currentUser();
  if (!user || user.role !== "admin") notFound();
  return <AdminDashboard />;
}