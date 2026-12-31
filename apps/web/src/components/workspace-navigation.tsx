"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useRef } from "react";
import { Icon } from "./icons";
import { destinations, kuro } from "./workspace-destinations";

export function WorkspaceNavigation({ mobile = false, isAdmin = false }: { mobile?: boolean; isAdmin?: boolean }) {
  const pathname = usePathname();
  const menu = useRef<HTMLDetailsElement>(null);
  const menuButton = useRef<HTMLElement>(null);

  function closeMenu() {
    if (!menu.current?.open) return;
    menu.current.open = false;
    menuButton.current?.focus();
  }

  const navigation = (
    <nav aria-label="Workspace" className="workspace-nav">
      <ul>
        {destinations.map(({ href, label, icon }) => (
          <li key={href}>
            <Link href={href} aria-current={pathname === href ? "page" : href === "/dashboard/library" && pathname.startsWith(`${href}/`) ? "location" : undefined}
              onClick={closeMenu}>
              <Icon name={icon} />{label}
            </Link>
          </li>
        ))}
        {/* {isAdmin && (
          <li>
            <Link href="/admin" onClick={closeMenu}><Icon name="settings" /> Admin</Link>
          </li>
        )} */}
      </ul>
      <Link className="kuro-link" href={kuro.href} aria-current={pathname === kuro.href ? "page" : undefined}
        onClick={closeMenu}>
        <span className="icon-tile"><Icon name="kuro" /></span>
        <span><strong>Kuro</strong><small>AI companion</small></span>
      </Link>
    </nav>
  );

  if (!mobile) return navigation;

  return (
    <details className="mobile-nav" ref={menu} onKeyDown={(event) => {
      if (event.key === "Escape") closeMenu();
    }}>
      <summary className="button button-secondary" ref={menuButton}><Icon name="menu" /> Menu</summary>
      {navigation}
    </details>
  );
}
