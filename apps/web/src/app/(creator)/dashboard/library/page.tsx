import type { Metadata } from "next";
import { ButtonLink } from "@/components/ui";
import { MediaLibrary } from "@/modules/media/MediaLibrary";

export const metadata: Metadata = { title: "Media Library" };

export default function LibraryPage() {
  return (
    <>
      <div className="page-heading">
        <div><h1>Media Library</h1><p>Upload and review recordings in your workspace.</p></div>
        <ButtonLink href="/dashboard/library#upload" secondary>Go to upload</ButtonLink>
      </div>
      <MediaLibrary />
    </>
  );
}
