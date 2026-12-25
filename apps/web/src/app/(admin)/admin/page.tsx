import Image from "next/image";
import Link from "next/link";

import { requireAdminSession } from "@/lib/session";
import { LogoutButton } from "@/modules/auth/components/LogoutButton";
import { AdminUsersTable } from "@/modules/users/components/AdminUsersTable";

export default async function AdminPage() {
  const session = await requireAdminSession();

  return (
    <div className="min-h-screen bg-[#101014] text-[#F8F8FA]">
      <header className="border-b border-[#34343B] bg-[#1B1B21]/80">
        <div className="mx-auto flex max-w-6xl items-center justify-between px-6 py-4">
          <div className="flex items-center gap-6">
            <Link href="/dashboard" aria-label="Kureator Dashboard">
              <Image
                src="/assets/imgs/primary-logo-white.png"
                alt="Kureator"
                width={136}
                height={34}
                priority
                className="h-7 w-auto"
              />
            </Link>
            <nav className="flex items-center gap-4 text-sm text-[#A1A1AA]">
              <Link href="/dashboard" className="hover:text-[#F8F8FA]">
                Dashboard
              </Link>
              <Link href="/admin" className="font-medium text-[#FF704F]">
                Admin
              </Link>
            </nav>
          </div>
          <div className="flex items-center gap-3">
            <span className="text-xs text-[#A1A1AA]">{session.user.email}</span>
            <LogoutButton />
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-6xl space-y-6 px-6 py-10">
        <div>
          <p className="text-xs font-semibold uppercase tracking-widest text-[#FF704F]">
            Platform Administration
          </p>
          <h1 className="mt-1 text-2xl font-bold tracking-tight">
            Platform Users
          </h1>
          <p className="mt-1 text-sm text-[#A1A1AA]">
            Auditable platform-admin directory. Ordinary creator APIs remain strictly workspace-isolated.
          </p>
        </div>

        <AdminUsersTable />
      </main>
    </div>
  );
}
