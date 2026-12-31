import Link from "next/link";

export default function AdminForbiddenPage() {
    return (
        <main className="flex min-h-screen flex-col items-center justify-center gap-4 p-6">
            <h1 className="text-3xl font-bold">Access denied</h1>
            <p className="text-[var(--muted)]">
                Your account does not have platform administrator privileges.
            </p>
            <Link href="/dashboard" className="button-primary rounded-lg px-5 py-2">
                Return to dashboard
            </Link>
        </main>
    );
}