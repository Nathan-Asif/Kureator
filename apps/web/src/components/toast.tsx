"use client";

import Link from "next/link";
import { createContext, useCallback, useContext, useEffect, useRef, useState } from "react";
import type { ReactNode } from "react";
import { Icon, type IconName } from "./icons";
import styles from "./toast.module.css";

type ToastVariant = "success" | "error" | "warning" | "info";

type ToastAction = { label: string } & ({ href: string } | { onClick: () => void });

interface ToastInput {
  variant: ToastVariant;
  title: string;
  message: string;
  action?: ToastAction;
  dismissKey?: string;
  // Use the existing announcement when the same message also appears in an inline alert.
  announce?: boolean;
}

type Toast = ToastInput & { id: number };

const icons: Record<ToastVariant, IconName> = {
  success: "success",
  error: "error",
  warning: "warning",
  info: "info",
};

const ToastContext = createContext<{
  notify: (toast: ToastInput) => void;
  dismiss: (key: string) => void;
} | null>(null);
const visibleLimit = 3;
const autoDismissMs = 4000;
const exitMs = 160;

export function useToast() {
  const toast = useContext(ToastContext);
  if (!toast) throw new Error("useToast requires ToastProvider");
  return toast;
}

export function ToastProvider({ children }: { children: ReactNode }) {
  const nextId = useRef(0);
  const [state, setState] = useState<{ items: Toast[]; announcement?: Toast }>({ items: [] });

  const notify = useCallback((input: ToastInput) => {
    const toast = { ...input, id: ++nextId.current };
    setState((previous) => {
      const match = previous.items.find((item) =>
        item.variant === toast.variant && item.title === toast.title && item.message === toast.message
      );
      if (match) {
        if (!toast.action) return previous;
        // Keep a single card, with the action from the most recent event.
        return { ...previous, items: previous.items.map((item) => item.id === match.id ? toast : item) };
      }

      return {
        items: [...previous.items, toast].slice(-visibleLimit),
        announcement: toast.announce === false ? previous.announcement : toast,
      };
    });
  }, []);

  const remove = useCallback((id: number) => {
    setState((previous) => ({ ...previous, items: previous.items.filter((item) => item.id !== id) }));
  }, []);

  const dismiss = useCallback((key: string) => {
    setState((previous) => ({
      items: previous.items.filter((item) => item.dismissKey !== key),
      announcement: previous.announcement?.dismissKey === key ? undefined : previous.announcement,
    }));
  }, []);

  const announcement = state.announcement;
  const urgent = announcement?.variant === "error" || announcement?.variant === "warning";

  return (
    <ToastContext.Provider value={{ notify, dismiss }}>
      {children}
      <div className={styles.viewport} aria-label="Notifications" role="region">
        {state.items.map((toast) => <ToastCard key={toast.id} toast={toast} onRemove={remove} />)}
      </div>
      <div className="sr-only" role="status" aria-atomic="true">
        {announcement && !urgent && <span key={announcement.id}>{announcement.title}. {announcement.message}</span>}
      </div>
      <div className="sr-only" role="alert" aria-atomic="true">
        {announcement && urgent && <span key={announcement.id}>{announcement.title}. {announcement.message}</span>}
      </div>
    </ToastContext.Provider>
  );
}

function ToastCard({ toast, onRemove }: { toast: Toast; onRemove: (id: number) => void }) {
  const [closing, setClosing] = useState(false);
  const [hovered, setHovered] = useState(false);
  const [focused, setFocused] = useState(false);
  const autoDismiss = toast.variant === "success" || toast.variant === "info";
  const dismiss = () => setClosing(true);
  const action = toast.action;

  useEffect(() => {
    if (closing) {
      const duration = window.matchMedia("(prefers-reduced-motion: reduce)").matches ? 0 : exitMs;
      const timeout = window.setTimeout(() => onRemove(toast.id), duration);
      return () => window.clearTimeout(timeout);
    }
    if (autoDismiss && !hovered && !focused) {
      const timeout = window.setTimeout(() => setClosing(true), autoDismissMs);
      return () => window.clearTimeout(timeout);
    }
  }, [autoDismiss, closing, focused, hovered, onRemove, toast.id]);

  return (
    <div className={styles.toast} data-variant={toast.variant} data-closing={closing || undefined}
      onMouseEnter={() => setHovered(true)} onMouseLeave={() => setHovered(false)}
      onFocus={() => setFocused(true)}
      onBlur={(event) => { if (!event.currentTarget.contains(event.relatedTarget)) setFocused(false); }}>
      <span className={styles.icon}><Icon name={icons[toast.variant]} /></span>
      <div className={styles.body}>
        <p className={styles.title}>{toast.title}</p>
        <p className={styles.message}>{toast.message}</p>
        {action && (
          "href" in action
            ? <Link className={styles.action} href={action.href} onClick={dismiss}>{action.label}</Link>
            : <button className={styles.action} type="button" onClick={() => {
                action.onClick();
                dismiss();
              }}>{action.label}</button>
        )}
      </div>
      <button className={styles.close} type="button" onClick={dismiss} aria-label={`Dismiss: ${toast.title}`}>
        <Icon name="close" />
      </button>
    </div>
  );
}
