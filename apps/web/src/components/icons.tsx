const paths = {
  success: "M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0z M8 12l3 3 5-6",
  error: "M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0z M9 9l6 6 M15 9l-6 6",
  warning: "M12 3 2.5 20h19z M12 9v4 M12 16h.01",
  info: "M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0z M12 11v5 M12 8h.01",
  close: "M6 6l12 12 M18 6 6 18",
  home: "M3 10.5 12 3l9 7.5V21h-6v-6H9v6H3z",
  library: "M3 6h18v14H3z M7 3h10 M10 10l5 3-5 3z",
  clips: "M3 8h18v12H3z M3 8l3-5h15l-3 5 M10 3l-3 5 M15 3l-3 5 M10 12l5 2-5 2z",
  studio: "M12 3l2.5 6.5L21 12l-6.5 2.5L12 21l-2.5-6.5L3 12l6.5-2.5z",
  workflows: "M3 4h6v6H3z M15 14h6v6h-6z M6 10v7h9",
  publishing: "M21 3 3 10l7 4 4 7z M10 14 21 3",
  analytics: "M4 4v16h16 M8 16v-4 M13 16V8 M18 16V5",
  live: "M3 6h13v12H3z M16 10l5-3v10l-5-3z",
  users: "M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2 M9 7a4 4 0 1 0 0-8 4 4 0 0 0 0 8z M22 21v-2a4 4 0 0 0-3-3.87 M16 3.13a4 4 0 0 1 0 7.75",
  packages: "M12 2 3 7v10l9 5 9-5V7l-9-5z M3 7l9 5 9-5 M12 22V12",
  subscriptions: "M2 7h20v10H2z M2 11h20 M6 15h4",
  settings: "M4 6h16 M4 12h16 M4 18h16 M8 4v4 M16 10v4 M10 16v4",
  kuro: "M5 6h14a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2h-7l-5 3v-3H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2z M8 12h.01 M12 12h.01 M16 12h.01",
  upload: "M12 16V3m-5 5 5-5 5 5 M4 15v5h16v-5",
  arrow: "M4 12h15m-6-6 6 6-6 6",
  menu: "M4 6h16 M4 12h16 M4 18h16",
  sun: "M12 2v2 M12 20v2 M2 12h2 M20 12h2 M5 5l1 1 M18 18l1 1 M5 19l1-1 M18 6l1-1 M17 12a5 5 0 1 1-10 0 5 5 0 0 1 10 0z",
  moon: "M20.9 13.3A9 9 0 0 1 10.7 3.1a9 9 0 1 0 10.2 10.2z",
} as const;

export type IconName = keyof typeof paths;

export function Icon({ name }: { name: IconName }) {
  return (
    <svg aria-hidden="true" focusable="false" viewBox="0 0 24 24" fill="none" stroke="currentColor"
      strokeWidth="1.65" strokeLinecap="round" strokeLinejoin="round">
      <path d={paths[name]} />
    </svg>
  );
}
