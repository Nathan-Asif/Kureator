import Image from "next/image";
import Link from "next/link";

const WORKFLOW_STAGES = [
  "Research",
  "Create",
  "Upload",
  "Transcribe",
  "Analyze",
  "Clip",
  "Publish",
] as const;

const PRODUCT_MODULES = [
  "auth",
  "workspaces",
  "media",
  "highlights",
  "clips",
  "kuro",
  "analytics",
  "integrations",
] as const;

export default function HomePage() {
  return (
    <div className="min-h-screen bg-[#101014] text-[#F8F8FA]">
      <header className="border-b border-[#34343B] bg-[#1B1B21]/80">
        <div className="mx-auto flex max-w-5xl items-center justify-between px-6 py-4">
          <div className="flex items-center gap-3">
            <Image
              src="/assets/imgs/primary-logo-white.png"
              alt="Kureator"
              width={140}
              height={36}
              priority
              className="h-8 w-auto"
            />
          </div>
          <div className="flex items-center gap-3">
            <Link
              href="/login"
              className="rounded-lg border border-[#34343B] bg-[#101014] px-3.5 py-1.5 text-xs font-medium text-[#F8F8FA] hover:border-[#F94B6C]"
            >
              Sign in
            </Link>
            <Link
              href="/register"
              className="kureator-gradient-bg rounded-lg px-3.5 py-1.5 text-xs font-semibold text-white"
            >
              Get started
            </Link>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-5xl px-6 py-14">
        <section className="rounded-2xl border border-[#34343B] bg-[#1B1B21] p-8">
          <p className="text-xs font-semibold uppercase tracking-widest text-[#FF704F]">
            Agentic Creator Automation &amp; Livestream Intelligence
          </p>
          <h1 className="mt-3 text-3xl font-bold tracking-tight sm:text-4xl">
            Turn long-form streams into{" "}
            <span className="kureator-gradient-text">ranked clips</span> with
            Kuro.
          </h1>
          <p className="mt-4 max-w-2xl text-sm leading-relaxed text-[#A1A1AA]">
            Application foundation is initialized for native local development.
            Feature screens, authentication, media ingestion, and Kuro
            orchestration will connect here in M1+.
          </p>

          <div className="mt-8">
            <h2 className="text-xs font-semibold uppercase tracking-wider text-[#A1A1AA]">
              Creator Workflow
            </h2>
            <div className="mt-3 flex flex-wrap gap-2">
              {WORKFLOW_STAGES.map((stage, index) => (
                <span
                  key={stage}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-[#34343B] bg-[#101014] px-3 py-1.5 text-xs font-medium text-[#F8F8FA]"
                >
                  <span className="text-[#F94B6C]">{index + 1}.</span>
                  {stage}
                </span>
              ))}
            </div>
          </div>
        </section>

        <section className="mt-8 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {PRODUCT_MODULES.map((mod) => (
            <div
              key={mod}
              className="rounded-xl border border-[#34343B] bg-[#1B1B21] p-4"
            >
              <div className="flex items-center justify-between">
                <span className="text-sm font-semibold capitalize text-[#F8F8FA]">
                  {mod}
                </span>
                <span className="h-2 w-2 rounded-full bg-[#F94B6C]" />
              </div>
              <p className="mt-2 text-xs text-[#A1A1AA]">
                Module boundary ready under{" "}
                <code className="text-[#F8F8FA]">src/modules/{mod}</code>
              </p>
            </div>
          ))}
        </section>
      </main>
    </div>
  );
}
