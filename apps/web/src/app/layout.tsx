import type { Metadata } from "next";
import { cookies } from "next/headers";
import { ToastProvider } from "@/components/toast";
import "./globals.css";

export const metadata: Metadata = {
  title: { default: "Kureator", template: "%s | Kureator" },
  description: "A creator workspace for turning long recordings into clips.",
};

export default async function RootLayout({ children }: { children: React.ReactNode }) {
  const theme = (await cookies()).get("kureator-theme")?.value === "light" ? "light" : "dark";

  return (
    <html lang="en" data-theme={theme}>
      <body><ToastProvider>{children}</ToastProvider></body>
    </html>
  );
}
