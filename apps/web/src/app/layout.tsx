import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Kureator — Agentic AI Creator Automation & Livestream Intelligence",
  description:
    "Modular academic MVP workspace for research, media ingestion, transcription, highlight ranking, and clip generation.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" className="dark">
      <body className="min-h-screen bg-[#101014] text-[#F8F8FA] antialiased">
        {children}
      </body>
    </html>
  );
}
