import Link from "next/link";

import { requireServerSession } from "@/lib/session";

const PIPELINE_STAGES = [
  { name: "Upload Media", status: "Ready via API" },
  { name: "Transcribe & Rank", status: "Faster-Whisper + Heuristics" },
  { name: "Render 9:16 Clips", status: "FFmpeg + ASS Captions" },
] as const;

export default async function DashboardPage() {
  const session = await requireServerSession();

  return (
    <div className="space-y-8">
      <section className="rounded-2xl border border-[#34343B] bg-[#1B1B21] p-8">
        <p className="text-xs font-semibold uppercase tracking-widest text-[#FF704F]">
          Creator Workspace
        </p>
        <h1 className="mt-2 text-3xl font-bold tracking-tight">
          Welcome,{" "}
          <span className="kureator-gradient-text">
            {session.user.display_name}
          </span>
        </h1>
        <p className="mt-2 text-sm text-[#A1A1AA]">
          Active workspace:{" "}
          <span className="font-medium text-[#F8F8FA]">
            {session.workspace.name}
          </span>{" "}
          ({session.workspace_role})
        </p>

        <div className="mt-6 flex flex-wrap gap-3">
          <Link
            href="/settings"
            className="rounded-lg border border-[#34343B] bg-[#101014] px-4 py-2 text-xs font-medium text-[#F8F8FA] hover:border-[#F94B6C]"
          >
            Profile &amp; Workspace Settings
          </Link>
          {session.platform_role === "platform_admin" && (
            <Link
              href="/admin"
              className="kureator-gradient-bg rounded-lg px-4 py-2 text-xs font-semibold text-white"
            >
              Open Platform Admin
            </Link>
          )}
        </div>
      </section>

      <section className="grid gap-4 md:grid-cols-3">
        {PIPELINE_STAGES.map((stage) => (
          <div
            key={stage.name}
            className="rounded-xl border border-[#34343B] bg-[#1B1B21] p-5"
          >
            <h2 className="text-sm font-semibold text-[#F8F8FA]">{stage.name}</h2>
            <p className="mt-1.5 text-xs text-[#A1A1AA]">{stage.status}</p>
          </div>
        ))}
      </section>
    </div>
  );
}
