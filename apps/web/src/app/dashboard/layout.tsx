import { Brand } from "@/components/ui";
import { ThemeToggle } from "@/components/theme-toggle";
import { WorkspaceNavigation } from "@/components/workspace-navigation";

export default function WorkspaceLayout({ children }: { children: React.ReactNode }) {
  return (
    <div className="workspace">
      <a href="#main-content" className="skip-link">Skip to content</a>
      <aside className="sidebar">
        <Brand />
        <WorkspaceNavigation />
      </aside>
      <div className="workspace-body">
        <header className="workspace-header">
          <div className="mobile-brand"><Brand /></div>
          <span className="workspace-label">Creator workspace</span>
          <div className="header-actions">
            <ThemeToggle />
            <WorkspaceNavigation mobile />
          </div>
        </header>
        <main id="main-content" tabIndex={-1} className="workspace-content">{children}</main>
      </div>
    </div>
  );
}
