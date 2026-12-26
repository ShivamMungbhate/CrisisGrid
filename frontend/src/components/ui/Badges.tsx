"use client";

import React from "react";
import { AlertCircle, RefreshCw } from "lucide-react";
import { cn, humanize, priorityBadgeClass, statusBadgeClass } from "@/lib/utils";
import type { IncidentStatus, PriorityLevel } from "@/lib/types";

export function PriorityBadge({
  priority,
  className,
}: {
  priority?: PriorityLevel | string | null;
  className?: string;
}) {
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1.5 rounded border px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wider whitespace-nowrap leading-none",
        priorityBadgeClass(priority),
        className
      )}
    >
      <span
        className={cn(
          "h-1.5 w-1.5 shrink-0 rounded-full",
          priority === "critical" && "bg-red-400",
          priority === "high" && "bg-orange-400",
          priority === "medium" && "bg-amber-300",
          priority === "low" && "bg-emerald-400",
          !priority && "bg-slate-400"
        )}
      />
      {priority ? priority : "Pending"}
    </span>
  );
}

export function StatusBadge({
  status,
  className,
}: {
  status?: IncidentStatus | string | null;
  className?: string;
}) {
  return (
    <span
      className={cn(
        "inline-flex items-center rounded border px-2 py-0.5 text-[10px] font-medium whitespace-nowrap leading-none",
        statusBadgeClass(status),
        className
      )}
    >
      {humanize(status)}
    </span>
  );
}

export function DemoTag({
  label = "DEMO DATA",
  className,
}: {
  label?: string;
  className?: string;
}) {
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 rounded border border-amber-500/40 bg-amber-500/10 px-1.5 py-0.5 font-mono text-[9px] font-semibold uppercase tracking-wider text-amber-300 whitespace-nowrap leading-none",
        className
      )}
    >
      {label}
    </span>
  );
}

export function KpiCard({
  label,
  value,
  icon,
  tone = "neutral",
}: {
  label: string;
  value: string | number;
  icon: React.ReactNode;
  tone?: "neutral" | "critical" | "high" | "warning" | "safe" | "accent";
}) {
  const toneClass =
    tone === "critical"
      ? "text-red-400"
      : tone === "high"
      ? "text-orange-400"
      : tone === "warning"
      ? "text-amber-300"
      : tone === "safe"
      ? "text-emerald-400"
      : tone === "accent"
      ? "text-blue-400"
      : "text-ops-text";

  return (
    <div className="ops-card px-3 py-2 flex flex-col justify-between min-w-0">
      <div className="flex items-center justify-between gap-1 text-ops-dim">
        <span className="text-[10px] font-medium uppercase tracking-wider whitespace-nowrap">
          {label}
        </span>
        <span className={cn("shrink-0 opacity-85", toneClass)}>{icon}</span>
      </div>
      <div className={cn("mt-1 font-mono text-lg font-bold leading-none tabular-nums", toneClass)}>
        {value}
      </div>
    </div>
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
    <div className="flex flex-col items-center justify-center rounded-lg border border-dashed border-ops-borderStrong bg-ops-panel/50 px-6 py-10 text-center">
      <div className="mb-2.5 rounded-full bg-ops-surface p-2.5 text-ops-muted">{icon}</div>
      <h3 className="text-sm font-semibold text-ops-text">{title}</h3>
      <p className="mt-1 max-w-sm text-xs text-ops-muted">{description}</p>
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}

export function ErrorState({
  title = "Unable to load operational data",
  message,
  onRetry,
}: {
  title?: string;
  message: string;
  onRetry?: () => void;
}) {
  return (
    <div className="flex flex-col items-center justify-center rounded-lg border border-red-500/35 bg-red-500/10 px-6 py-10 text-center">
      <AlertCircle className="mb-2.5 h-6 w-6 text-red-400" />
      <h3 className="text-sm font-semibold text-red-300">{title}</h3>
      <p className="mt-1 max-w-md text-xs text-ops-muted">{message}</p>
      {onRetry && (
        <button onClick={onRetry} className="ops-btn-secondary mt-4 text-xs py-1.5">
          <RefreshCw className="h-3.5 w-3.5" /> Retry
        </button>
      )}
    </div>
  );
}

export function LoadingPanel({ label = "Loading operational data..." }: { label?: string }) {
  return (
    <div className="flex items-center justify-center gap-2.5 py-12 text-xs text-ops-muted">
      <span className="h-4 w-4 animate-spin rounded-full border-2 border-ops-borderStrong border-t-blue-500" />
      <span>{label}</span>
    </div>
  );
}
