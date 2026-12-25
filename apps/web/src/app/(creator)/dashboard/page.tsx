import type { Metadata } from "next";
import { Icon, type IconName } from "@/components/icons";
import { Badge, ButtonLink, Card, EmptyState } from "@/components/ui";
import { requireServerSession } from "@/lib/session";

export const metadata: Metadata = { title: "Home" };

const stages: { title: string; icon: IconName; detail: string }[] = [
  { title: "Transcription", icon: "live", detail: "Timecoded transcript" },
  { title: "Highlight ranking", icon: "analytics", detail: "Ranked clip candidates" },
  { title: "Clip rendering", icon: "clips", detail: "Captioned vertical video" },
];

export default async function DashboardPage() {
  const session = await requireServerSession();
  return (
    <>
      <div className="page-heading">
        <div>
          <h1>Home</h1>
          <p>Welcome, {session.user.display_name}. Review your media and track processing activity.</p>
          <p>{session.workspace.name} · {session.workspace_role}</p>
        </div>
        <ButtonLink href="/dashboard/library#upload"><Icon name="upload" /> Upload media</ButtonLink>
      </div>

      <div className="dashboard-grid">
        <Card title="Workflow activity" action={<Badge>Not connected</Badge>}>
          <EmptyState icon="workflows" title="No workflow activity to show">
            Job status will appear here when media processing is connected.
          </EmptyState>
          <ul className="stage-list" aria-label="Planned processing stages">
            {stages.map(({ title, icon, detail }) => (
              <li key={title}>
                <span className="icon-tile"><Icon name={icon} /></span>
                <div><strong>{title}</strong><small>{detail}</small></div>
              </li>
            ))}
          </ul>
        </Card>

        <Card title="Media overview">
          <EmptyState icon="library" title="No source media to show"
            action={<ButtonLink href="/dashboard/library" secondary>Open Library <Icon name="arrow" /></ButtonLink>}>
            Your recordings and their metadata will appear here once the Library is connected.
          </EmptyState>
        </Card>
      </div>
    </>
  );
}
