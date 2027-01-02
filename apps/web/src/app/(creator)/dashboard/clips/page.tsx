import type { Metadata } from "next";
import { ClipsStudio } from "@/modules/clips/ClipsStudio";

export const metadata: Metadata = { title: "Clips Studio" };

export default function ClipsStudioPage() {
  return (
    <>
      <div className="page-heading">
        <div>
          <h1>Clips Studio</h1>
          <p>Review exported highlight clips, check render status, and download MP4 files.</p>
        </div>
      </div>
      <ClipsStudio />
    </>
  );
}
