"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useRef } from "react";

import { Icon, type IconName } from "./icons";

export const adminDestinations = [
  { href: "/admin/dashboard", label: "Dashboard", icon: "home" },
  { href: "/admin/users", label: "Users", icon: "users" },
  { href: "/admin/packages", label: "Packages", icon: "packages" },
  { href: "/admin/subscriptions", label: "Subscriptions", icon: "subscriptions" },
  { href: "/admin/settings", label: "Settings", icon: "settings" },
] satisfies { href: string; label: string; icon: IconName }[];

export function AdminNavigation({ mobile = false }: { mobile?: boolean }) {
  const pathname = usePathname();
  const menu = useRef<HTMLDetailsElement>(null);
  const menuButton = useRef<HTMLElement>(null);

  function closeMenu() {
    if (!menu.current?.open) return;
    menu.current.open = false;
    menuButton.current?.focus();
  }

  const navigation = (
    <nav aria-label="Admin navigation" className="workspace-nav">
      <ul>
        {adminDestinations.map(({ href, label, icon }) => {
          const isActive = pathname === href || pathname.startsWith(`${href}/`);
          return (
            <li key={href}>
              <Link
                href={href}
                aria-current={isActive ? "page" : undefined}
                onClick={closeMenu}
              >
                <Icon name={icon} />
                {label}
              </Link>
            </li>
          );
        })}
      </ul>
    </nav>
  );

  if (!mobile) return navigation;

  return (
    <details
      className="mobile-nav"
      ref={menu}
      onKeyDown={(event) => {
        if (event.key === "Escape") closeMenu();
      }}
    >
      <summary className="button button-secondary" ref={menuButton}>
        <Icon name="menu" /> Menu
      </summary>
      {navigation}
    </details>
  );
}
