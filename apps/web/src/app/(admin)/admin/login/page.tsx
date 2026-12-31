import { redirect } from "next/navigation";

import { getServerSession } from "@/lib/session";
import { LoginForm } from "@/modules/auth/components/LoginForm";

export default async function AdminLoginPage() {
    const session = await getServerSession();

    if (session?.platform_role === "platform_admin") {
        redirect("/admin/dashboard");
    }

    return (
        <main className="flex min-h-screen items-center justify-center bg-[var(--background)] px-4">
            <div className="w-full max-w-md rounded-2xl border border-[var(--control-border)] bg-[var(--surface)] p-8 shadow-xl">
                <div className="mb-8 text-center">
                    <h1 className="text-2xl font-bold text-[var(--text)]">
                        Kureator Administration
                    </h1>
                    <p className="mt-2 text-sm text-[var(--muted)]">
                        Sign in with your platform administrator account.
                    </p>
                </div>

                <LoginForm nextPath="/admin/dashboard" adminOnly />

                <p className="mt-6 text-center text-xs text-[var(--muted)]">
                    Restricted to authorized Kureator administrators.
                </p>
            </div>
        </main>
    );
}