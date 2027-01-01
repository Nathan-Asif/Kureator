import { Suspense } from "react";

import { Card, LoadingState } from "@/components/ui";
import { requireServerSession } from "@/lib/session";
import { CreatorBillingPortal } from "@/modules/billing/components/CreatorBillingPortal";

export const metadata = {
  title: "Billing",
};

export default async function CreatorBillingPage() {
  const session = await requireServerSession();

  return (
    <Suspense
      fallback={
        <Card title="Billing & Subscription">
          <LoadingState>Loading billing portal...</LoadingState>
        </Card>
      }
    >
      <CreatorBillingPortal
        workspaceName={session.workspace.name}
        workspaceRole={session.workspace_role}
      />
    </Suspense>
  );
}
