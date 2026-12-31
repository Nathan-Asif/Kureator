import { redirect } from "next/navigation";

import { getServerSession } from "@/lib/session";

export default async function AdminPage() {
  const session = await getServerSession();

  if (!session) {
    redirect("/admin/login");
  }

  if (session.platform_role !== "platform_admin") {
    redirect("/admin/forbidden");
  }

  redirect("/admin/dashboard");
}
