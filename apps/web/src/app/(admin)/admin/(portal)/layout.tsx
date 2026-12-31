import { AdminNavigation } from "@/components/admin-navigation";
import { ThemeToggle } from "@/components/theme-toggle";
import { Brand } from "@/components/ui";
import { requireAdminSession } from "@/lib/session";
import { LogoutButton } from "@/modules/auth/components/LogoutButton";

export default async function AdminPortalLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  const session = await requireAdminSession();

  return (
    <div className="workspace">
      <a href="#admin-main-content" className="skip-link">
        Skip to content
      </a>
      <aside className="sidebar">
        <Brand href="/admin/dashboard" />
        <AdminNavigation />
      </aside>
      <div className="workspace-body">
        <header className="workspace-header">
          <div className="mobile-brand">
            <Brand href="/admin/dashboard" />
          </div>
          <span className="workspace-label">Platform Administration</span>
          <div className="header-actions">
            <span className="text-xs text-[var(--muted)]">
              {session.user.display_name
                ? `${session.user.display_name} (${session.user.email})`
                : session.user.email}
            </span>
            <ThemeToggle />
            <LogoutButton redirectTo="/admin/login" />
            <AdminNavigation mobile />
          </div>
        </header>
        <main id="admin-main-content" tabIndex={-1} className="workspace-content">
          {children}
        </main>
      </div>
    </div>
  );
}
