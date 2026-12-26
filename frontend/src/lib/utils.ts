import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";
import type { IncidentStatus, PriorityLevel } from "./types";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

export function formatDateTime(iso?: string | null): string {
  if (!iso) return "—";
  try {
    return new Date(iso).toLocaleString("en-IN", {
      day: "2-digit",
      month: "short",
      hour: "2-digit",
      minute: "2-digit",
      hour12: false,
    });
  } catch {
    return iso;
  }
}

export function formatRelative(iso?: string | null): string {
  if (!iso) return "—";
  const diffMs = Date.now() - new Date(iso).getTime();
  const mins = Math.max(0, Math.round(diffMs / 60000));
  if (mins < 1) return "just now";
  if (mins < 60) return `${mins}m ago`;
  const hrs = Math.round(mins / 60);
  if (hrs < 24) return `${hrs}h ago`;
  return `${Math.round(hrs / 24)}d ago`;
}

export function humanize(value?: string | null): string {
  if (!value) return "—";
  return value.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
}

export function priorityBadgeClass(priority?: PriorityLevel | string | null): string {
  switch (priority) {
    case "critical":
      return "bg-red-500/15 text-red-400 border-red-500/35";
    case "high":
      return "bg-orange-500/15 text-orange-400 border-orange-500/35";
    case "medium":
      return "bg-yellow-500/15 text-yellow-300 border-yellow-500/35";
    case "low":
      return "bg-emerald-500/15 text-emerald-400 border-emerald-500/35";
    default:
      return "bg-slate-500/15 text-slate-300 border-slate-500/30";
  }
}

export function priorityColorHex(priority?: PriorityLevel | string | null): string {
  switch (priority) {
    case "critical":
      return "#EF4444";
    case "high":
      return "#F97316";
    case "medium":
      return "#EAB308";
    case "low":
      return "#22C55E";
    default:
      return "#3B82F6";
  }
}

export function statusBadgeClass(status?: IncidentStatus | string | null): string {
  switch (status) {
    case "resolved":
      return "bg-emerald-500/15 text-emerald-400 border-emerald-500/30";
    case "team_assigned":
    case "in_progress":
      return "bg-blue-500/15 text-blue-400 border-blue-500/30";
    case "verified":
      return "bg-cyan-500/15 text-cyan-300 border-cyan-500/30";
    case "under_verification":
    case "ai_analysed":
      return "bg-amber-500/15 text-amber-300 border-amber-500/30";
    case "duplicate":
      return "bg-purple-500/15 text-purple-300 border-purple-500/30";
    case "rejected":
      return "bg-slate-600/25 text-slate-400 border-slate-500/30";
    default:
      return "bg-slate-500/15 text-slate-300 border-slate-500/30";
  }
}

export const DISASTER_CATEGORIES = [
  { value: "flood", label: "Flood" },
  { value: "cyclone", label: "Cyclone" },
  { value: "landslide", label: "Landslide" },
  { value: "fire", label: "Fire" },
  { value: "earthquake", label: "Earthquake" },
  { value: "medical_emergency", label: "Medical Emergency" },
  { value: "trapped_person", label: "Trapped Person" },
  { value: "infrastructure_damage", label: "Infrastructure Damage" },
  { value: "food_water_shortage", label: "Food / Water Shortage" },
  { value: "other", label: "Other Emergency" },
] as const;

export const LIFECYCLE_STATUSES: IncidentStatus[] = [
  "reported",
  "ai_analysed",
  "under_verification",
  "verified",
  "team_assigned",
  "in_progress",
  "resolved",
  "duplicate",
  "rejected",
];
