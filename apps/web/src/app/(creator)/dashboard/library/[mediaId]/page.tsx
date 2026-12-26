import type { Metadata } from "next";
import { ButtonLink } from "@/components/ui";
import { MediaDetails } from "@/modules/media/MediaDetails";

export const metadata: Metadata = { title: "Media details" };

export default async function MediaDetailsPage({ params }: { params: Promise<{ mediaId: string }> }) {
  const { mediaId } = await params;
  return (
    <div className="grid gap-4">
      <div><ButtonLink href="/dashboard/library" secondary>Back to Library</ButtonLink></div>
      <MediaDetails mediaId={mediaId} />
    </div>
  );
}
