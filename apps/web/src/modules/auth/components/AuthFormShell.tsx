import Image from "next/image";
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
    <div className="flex min-h-screen flex-col items-center justify-center bg-[#101014] px-4 py-12 text-[#F8F8FA]">
      <div className="w-full max-w-md rounded-2xl border border-[#34343B] bg-[#1B1B21] p-8 shadow-2xl">
        <div className="flex flex-col items-center text-center">
          <Link href="/" aria-label="Kureator Home">
            <Image
              src="/assets/imgs/primary-logo-white.png"
              alt="Kureator"
              width={150}
              height={38}
              priority
              className="h-9 w-auto"
            />
          </Link>
          <h1 className="mt-6 text-2xl font-bold tracking-tight">{title}</h1>
          <p className="mt-2 text-sm text-[#A1A1AA]">{subtitle}</p>
        </div>

        <div className="mt-6">{children}</div>

        <p className="mt-6 text-center text-sm text-[#A1A1AA]">
          {footerPrompt}{" "}
          <Link
            href={footerLinkHref}
            className="font-medium text-[#FF704F] hover:text-[#F94B6C] hover:underline"
          >
            {footerLinkLabel}
          </Link>
        </p>
      </div>
    </div>
  );
}
