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

  const isLibrary = section === "library";

  return (
    <>
      <div className="page-heading">
        <div><h1>{destination.label}</h1><p>{destination.description}</p></div>
        <Badge>{isLibrary ? "Not connected" : "Planned"}</Badge>
      </div>
      <div className="section-stack">
        {isLibrary && (
          <div id="upload" tabIndex={-1}>
            <Card title="Upload media">
              <EmptyState icon="upload" title="Upload is unavailable">
                File selection and upload progress will be enabled when media ingestion is connected.
              </EmptyState>
            </Card>
          </div>
        )}
        <Card title={isLibrary ? "Source media" : "Availability"}>
          <EmptyState icon={destination.icon} title={isLibrary ? "No source media to show" : "Coming in a future release"}
            action={<ButtonLink href="/dashboard" secondary>Back to Home</ButtonLink>}>
            {isLibrary ? "Uploaded recordings will be listed here." : "You can continue from the Home dashboard."}
          </EmptyState>
        </Card>
      </div>
    </>
  );
}
