import { Brand } from "@/components/ui";
import { ThemeToggle } from "@/components/theme-toggle";
import { WorkspaceNavigation } from "@/components/workspace-navigation";
import { requireServerSession } from "@/lib/session";
import { LogoutButton } from "@/modules/auth/components/LogoutButton";

export default async function CreatorLayout({ children }: { children: React.ReactNode }) {
  const session = await requireServerSession();
  const isAdmin = session.platform_role === "platform_admin";

  return (
    <div className="workspace">
      <a href="#main-content" className="skip-link">Skip to content</a>
      <aside className="sidebar">
        <Brand />
        <WorkspaceNavigation isAdmin={isAdmin} />
      </aside>
      <div className="workspace-body">
        <header className="workspace-header">
          <div className="mobile-brand"><Brand /></div>
          <span className="workspace-label">{session.workspace.name}</span>
          <div className="header-actions">
            <ThemeToggle />
            <LogoutButton />
            <WorkspaceNavigation mobile isAdmin={isAdmin} />
          </div>
        </header>
        <main id="main-content" tabIndex={-1} className="workspace-content">{children}</main>
      </div>
    </div>
  );
}
