import Image from "next/image";
import Link from "next/link";
import type { ReactNode } from "react";

import { requireServerSession } from "@/lib/session";
import { LogoutButton } from "@/modules/auth/components/LogoutButton";

export default async function CreatorLayout({
  children,
}: {
  children: ReactNode;
}) {
  const session = await requireServerSession();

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
              <Link href="/settings" className="hover:text-[#F8F8FA]">
                Settings
              </Link>
              {session.platform_role === "platform_admin" && (
                <Link
                  href="/admin"
                  className="font-medium text-[#FF704F] hover:text-[#F94B6C]"
                >
                  Admin
                </Link>
              )}
            </nav>
          </div>

          <div className="flex items-center gap-3">
            <span className="hidden rounded-full border border-[#34343B] bg-[#101014] px-3 py-1 text-xs text-[#A1A1AA] sm:inline-block">
              {session.workspace.name}
            </span>
            <LogoutButton />
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-6xl px-6 py-10">{children}</main>
    </div>
  );
}
