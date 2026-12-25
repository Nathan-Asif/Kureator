import { requireServerSession } from "@/lib/session";
import { SettingsForms } from "@/modules/users/components/SettingsForms";

export default async function SettingsPage() {
  const session = await requireServerSession();

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Settings</h1>
        <p className="mt-1 text-sm text-[var(--muted)]">
          Update your creator profile and current workspace details.
        </p>
      </div>

      <SettingsForms
        initialUser={session.user}
        initialWorkspace={session.workspace}
      />
    </div>
  );
}
