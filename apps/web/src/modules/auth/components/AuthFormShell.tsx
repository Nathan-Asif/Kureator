import { Brand } from "@/components/ui";
import Link from "next/link";
import type { ReactNode } from "react";

interface AuthFormShellProps {
  title: string;
  subtitle: string;
  footerPrompt: string;
  footerLinkLabel: string;
  footerLinkHref: string;
  children: ReactNode;
}

export function AuthFormShell({
  title,
  subtitle,
  footerPrompt,
  footerLinkLabel,
  footerLinkHref,
  children,
}: AuthFormShellProps) {
  return (
    <div className="flex min-h-screen flex-col items-center justify-center bg-[var(--background)] px-4 py-12 text-[var(--text)]">
      <div className="w-full max-w-md rounded-2xl border border-[var(--control-border)] bg-[var(--surface)] p-8 shadow-2xl">
        <div className="flex flex-col items-center text-center">
          <Brand />
          <h1 className="mt-6 text-2xl font-bold tracking-tight">{title}</h1>
          <p className="mt-2 text-sm text-[var(--muted)]">{subtitle}</p>
        </div>

        <div className="mt-6">{children}</div>

        <p className="mt-6 text-center text-sm text-[var(--muted)]">
          {footerPrompt}{" "}
          <Link
            href={footerLinkHref}
            className="font-medium text-[var(--accent-ink)] hover:text-[var(--accent-ink)] hover:underline"
          >
            {footerLinkLabel}
          </Link>
        </p>
      </div>
    </div>
  );
}
