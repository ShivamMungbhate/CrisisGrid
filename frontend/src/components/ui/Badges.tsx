"use client";

import React from "react";
import { cn, humanize, priorityBadgeClass, statusBadgeClass } from "@/lib/utils";
import type { IncidentStatus, PriorityLevel } from "@/lib/types";

export function PriorityBadge({ priority, className }: { priority?: PriorityLevel | string | null; className?: string }) {
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1.5 rounded border px-2 py-0.5 text-[11px] font-semibold uppercase tracking-wider whitespace-nowrap",
        priorityBadgeClass(priority),
        className
      )}
    >
      <span
        className={cn(
          "h-1.5 w-1.5 rounded-full",
          priority === "critical" && "bg-red-400",
          priority === "high" && "bg-orange-400",
          priority === "medium" && "bg-yellow-300",
          priority === "low" && "bg-emerald-400",
          !priority && "bg-slate-400"
        )}
      />
      {priority ? priority : "Pending"}
    </span>
  );
}

export function StatusBadge({ status, className }: { status?: IncidentStatus | string | null; className?: string }) {
  return (
    <span
      className={cn(
        "inline-flex items-center rounded border px-2 py-0.5 text-[11px] font-medium whitespace-nowrap",
        statusBadgeClass(status),
        className
      )}
    >
      {humanize(status)}
    </span>
  );
}

export function DemoTag({ label = "DEMO DATA", className }: { label?: string; className?: string }) {
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 rounded border border-amber-500/40 bg-amber-500/10 px-1.5 py-0.5 font-mono text-[10px] font-semibold uppercase tracking-wider text-amber-300",
        className
      )}
    >
      {label}
    </span>
  );
}

export function EmptyState({
  icon,
  title,
  description,
  action,
}: {
  icon: React.ReactNode;
  title: string;
  description: string;
  action?: React.ReactNode;
}) {
  return (
    <div className="flex flex-col items-center justify-center rounded-lg border border-dashed border-ops-borderStrong bg-ops-panel/50 px-6 py-12 text-center">
      <div className="mb-3 rounded-full bg-ops-surface p-3 text-ops-muted">{icon}</div>
      <h3 className="text-sm font-semibold text-ops-text">{title}</h3>
      <p className="mt-1 max-w-sm text-xs text-ops-muted">{description}</p>
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}

export function LoadingPanel({ label = "Loading operational data..." }: { label?: string }) {
  return (
    <div className="flex items-center justify-center gap-2.5 py-14 text-sm text-ops-muted">
      <span className="h-4 w-4 animate-spin rounded-full border-2 border-ops-borderStrong border-t-blue-500" />
      <span>{label}</span>
    </div>
  );
}
