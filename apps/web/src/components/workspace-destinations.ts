import type { IconName } from "./icons";

export const destinations = [
  { href: "/dashboard", label: "Home", icon: "home", description: "Overview of media and workflow activity." },
  { href: "/dashboard/library", label: "Library", icon: "library", description: "Upload and review your source recordings." },
  { href: "/dashboard/clips", label: "Clips Studio", icon: "clips", description: "Review exported highlight clips and download completed MP4 files." },
  { href: "/dashboard/ai-studio", label: "AI Studio", icon: "studio", description: "AI-assisted content planning is planned." },
  { href: "/dashboard/workflows", label: "Workflows", icon: "workflows", description: "Processing job status and workflow history will appear here when connected." },
  { href: "/dashboard/publishing", label: "Publishing", icon: "publishing", description: "Publishing drafts and scheduling are planned." },
  { href: "/dashboard/analytics", label: "Analytics", icon: "analytics", description: "Connected performance reporting is planned." },
  { href: "/dashboard/live", label: "Live Center", icon: "live", description: "Livestream monitoring and integrations are planned." },
  { href: "/dashboard/billing", label: "Billing", icon: "subscriptions", description: "Manage your workspace plan, billing cycle, and Stripe Sandbox subscription." },
  { href: "/settings", label: "Settings", icon: "settings", description: "Manage your profile and workspace." },
] satisfies { href: string; label: string; icon: IconName; description: string }[];

export const kuro = {
  href: "/dashboard/kuro",
  label: "Kuro",
  icon: "kuro",
  description: "The AI companion is planned for content planning and clip review.",
} as const;
