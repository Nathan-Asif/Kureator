import Image from "next/image";
import Link from "next/link";
import type { ReactNode } from "react";
import { Icon, type IconName } from "./icons";

export function Brand({ href = "/" }: { href?: string }) {
  return (
    <Link className="brand" href={href} aria-label="Kureator landing page">
      <Image className="logo-dark" src="/assets/imgs/primary-logo-white.png" width={144} height={48} alt="" />
      <Image className="logo-light" src="/assets/imgs/primary-logo-black.png" width={144} height={48} alt="" />
    </Link>
  );
}

export function ButtonLink({ href, children, secondary = false }: {
  href: string;
  children: ReactNode;
  secondary?: boolean;
}) {
  return <Link className={secondary ? "button button-secondary" : "button button-primary"} href={href}>{children}</Link>;
}

export function Badge({ children }: { children: ReactNode }) {
  return <span className="badge">{children}</span>;
}

export function Card({ title, children, action }: { title: string; children: ReactNode; action?: ReactNode }) {
  return (
    <section className="card">
      <div className="card-heading"><h2>{title}</h2>{action}</div>
      {children}
    </section>
  );
}

export function EmptyState({ icon, title, children, action }: {
  icon: IconName;
  title: string;
  children: ReactNode;
  action?: ReactNode;
}) {
  return (
    <div className="empty">
      <span className="icon-tile"><Icon name={icon} /></span>
      <div><h3>{title}</h3><p>{children}</p></div>
      {action}
    </div>
  );
}

export function LoadingState({ children }: { children: ReactNode }) {
  return <div className="loading" role="status"><span className="loading-dot" aria-hidden="true" />{children}</div>;
}
