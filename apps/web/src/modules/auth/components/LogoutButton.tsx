"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { logoutAccount } from "@/modules/auth/api";

export function LogoutButton() {
  const router = useRouter();
  const [isPending, setIsPending] = useState(false);

  async function handleLogout() {
    setIsPending(true);
    try {
      await logoutAccount();
    } catch {
      // Clear navigation even if session was already expired.
    } finally {
      router.push("/login");
      router.refresh();
      setIsPending(false);
    }
  }

  return (
    <button
      type="button"
      onClick={handleLogout}
      disabled={isPending}
      className="rounded-lg border border-[#34343B] bg-[#101014] px-3 py-1.5 text-xs font-medium text-[#F8F8FA] transition-colors hover:border-[#F94B6C] hover:text-[#FF9DB0] disabled:opacity-50"
    >
      {isPending ? "Signing out..." : "Sign out"}
    </button>
  );
}
