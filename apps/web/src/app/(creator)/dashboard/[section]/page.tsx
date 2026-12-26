import { notFound, redirect } from "next/navigation";
import { Badge, ButtonLink, Card, EmptyState } from "@/components/ui";
import { destinations, kuro } from "@/components/workspace-destinations";

function findDestination(section: string) {
  return [...destinations.slice(1), kuro].find(({ href }) => href === `/dashboard/${section}`);
}

export async function generateMetadata({ params }: { params: Promise<{ section: string }> }) {
  const destination = findDestination((await params).section);
  return destination ? { title: destination.label } : {};
}

export default async function SectionPage({ params }: { params: Promise<{ section: string }> }) {
  const { section } = await params;
  if (section === "settings") redirect("/settings");
  const destination = findDestination(section);
  if (!destination) notFound();

  return (
    <>
      <div className="page-heading">
        <div><h1>{destination.label}</h1><p>{destination.description}</p></div>
        <Badge>Planned</Badge>
      </div>
      <div className="section-stack">
        <Card title="Availability">
          <EmptyState icon={destination.icon} title="Coming in a future release"
            action={<ButtonLink href="/dashboard" secondary>Back to Home</ButtonLink>}>
            You can continue from the Home dashboard.
          </EmptyState>
        </Card>
      </div>
    </>
  );
}
