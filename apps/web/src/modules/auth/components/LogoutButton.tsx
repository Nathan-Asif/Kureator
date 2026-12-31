"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { logoutAccount } from "@/modules/auth/api";

type LogoutButtonProps = {
  redirectTo?: string;
};

export function LogoutButton({
  redirectTo = "/login",
}: LogoutButtonProps) {
  const router = useRouter();
  const [isPending, setIsPending] = useState(false);

  async function handleLogout() {
    setIsPending(true);
    try {
      await logoutAccount();
    } catch {
      // Clear navigation even if session was already expired.
    } finally {
      router.push(redirectTo);
      router.refresh();
      setIsPending(false);
    }
  }

  return (
    <button
      type="button"
      onClick={handleLogout}
      disabled={isPending}
      className="button button-secondary disabled:opacity-50"
    >
      {isPending ? "Signing out..." : "Sign out"}
    </button>
  );
}
