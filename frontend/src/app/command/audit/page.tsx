"use client";

import React, { useCallback, useEffect, useState } from "react";
import { ClipboardList, Globe2 } from "lucide-react";
import { toast } from "sonner";
import { CommandShell } from "@/components/CommandShell";
import { EmptyState, ErrorState, LoadingPanel } from "@/components/ui/Badges";
import { apiFetch } from "@/lib/api";
import type { SatelliteProviderStatus } from "@/lib/types";
import { formatDateTime, humanize } from "@/lib/utils";

interface AuditLogEntry {
  id: string;
  actor_email: string;
  actor_role: string;
  action: string;
  entity_type: string;
  entity_id: string | null;
  details: Record<string, unknown>;
  created_at: string;
}

export default function AuditPage() {
  const [logs, setLogs] = useState<AuditLogEntry[]>([]);
  const [providers, setProviders] = useState<SatelliteProviderStatus[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadAudit = useCallback(async () => {
    setLoading(true);
    try {
      const [a, p] = await Promise.all([
        apiFetch<{ logs: AuditLogEntry[] }>("/audit-logs"),
        apiFetch<{ providers: SatelliteProviderStatus[] }>("/satellite/providers"),
      ]);
      setLogs(a.logs);
      setProviders(p.providers);
      setError(null);
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Failed to load audit logs";
      setError(msg);
      toast.error(msg);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadAudit();
  }, [loadAudit]);

  return (
    <CommandShell
      title="Audit Log & Integration Adapters"
      subtitle="Accountability ledger for administrative actions, AI overrides, and satellite provider configurations"
      breadcrumbs={[{ label: "Command Centre", href: "/command" }, { label: "Audit & Adapters" }]}
      allowedRoles={["admin"]}
    >
      {loading ? (
        <LoadingPanel label="Loading audit ledger..." />
      ) : error ? (
        <ErrorState message={error} onRetry={loadAudit} />
      ) : (
        <div className="space-y-4">
          <div className="ops-card p-4 space-y-3">
            <h2 className="text-[11px] font-semibold uppercase tracking-wider text-ops-muted flex items-center gap-1.5">
              <Globe2 className="h-4 w-4 text-blue-400" /> External Satellite Data Integrations
            </h2>
            <div className="grid gap-3 md:grid-cols-3">
              {providers.map((p) => (
                <div key={p.id} className="rounded-md border border-ops-border bg-ops-surface/60 p-3 text-xs space-y-1.5">
                  <div className="font-semibold text-white">{p.name}</div>
                  <div className="text-[11px] text-ops-dim">{p.provider}</div>
                  <span
                    className={`inline-block rounded border px-2 py-0.5 text-[10px] font-mono leading-none ${
                      p.configured
                        ? "border-emerald-500/35 bg-emerald-500/15 text-emerald-400"
                        : "border-amber-500/35 bg-amber-500/10 text-amber-300"
                    }`}
                  >
                    {humanize(p.status)}
                  </span>
                  <p className="text-ops-muted text-[11px] leading-snug">{p.notes}</p>
                  <div className="font-mono text-[10px] text-ops-dim break-all">
                    Env: {p.required_env.join(", ")}
                  </div>
                </div>
              ))}
            </div>
          </div>

          <div className="ops-card overflow-hidden">
            <div className="flex items-center gap-2 border-b border-ops-border px-4 py-3">
              <ClipboardList className="h-4 w-4 text-blue-400" />
              <h2 className="text-[11px] font-semibold uppercase tracking-wider text-white">
                Recent Audit Events ({logs.length})
              </h2>
            </div>

            {logs.length === 0 ? (
              <div className="p-4">
                <EmptyState
                  icon={<ClipboardList className="h-5 w-5" />}
                  title="No audit events recorded"
                  description="Administrative actions will be recorded here automatically."
                />
              </div>
            ) : (
              <>
                {/* Mobile Cards */}
                <div className="md:hidden divide-y divide-ops-border">
                  {logs.map((l) => (
                    <div key={l.id} className="p-3.5 space-y-1 text-xs">
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-mono font-semibold text-blue-300">{l.action}</span>
                        <span className="font-mono text-[10px] text-ops-dim">{formatDateTime(l.created_at)}</span>
                      </div>
                      <div className="text-ops-muted">
                        {l.actor_email} <span className="font-mono text-[10px] text-ops-dim">({l.actor_role})</span> &bull; {l.entity_type}
                      </div>
                      <div className="rounded bg-ops-surface px-2 py-1 font-mono text-[10px] text-ops-dim break-all">
                        {JSON.stringify(l.details)}
                      </div>
                    </div>
                  ))}
                </div>

                {/* Desktop Table (fixed Details wrapping — no right-edge clipping!) */}
                <div className="hidden md:block overflow-x-auto">
                  <table className="w-full table-fixed text-left text-xs">
                    <thead className="border-b border-ops-border bg-ops-surface/75 text-[10px] uppercase tracking-wider text-ops-dim">
                      <tr>
                        <th className="w-32 px-4 py-2.5">Timestamp</th>
                        <th className="w-48 px-4 py-2.5">Action</th>
                        <th className="w-56 px-4 py-2.5">Actor</th>
                        <th className="w-28 px-4 py-2.5">Entity</th>
                        <th className="px-4 py-2.5">Details</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-ops-border">
                      {logs.map((l) => (
                        <tr key={l.id} className="hover:bg-ops-surface/40 align-top">
                          <td className="px-4 py-2.5 font-mono text-[11px] text-ops-muted whitespace-nowrap tabular-nums">
                            {formatDateTime(l.created_at)}
                          </td>
                          <td className="px-4 py-2.5 font-mono text-[11px] font-semibold text-blue-300 break-words">
                            {l.action}
                          </td>
                          <td className="px-4 py-2.5 break-words">
                            <div className="text-ops-text text-[11.5px]">{l.actor_email}</div>
                            <div className="text-[10px] font-mono text-ops-dim">{l.actor_role}</div>
                          </td>
                          <td className="px-4 py-2.5 text-ops-muted text-[11.5px]">{l.entity_type}</td>
                          <td className="px-4 py-2.5 font-mono text-[10.5px] text-ops-dim break-all whitespace-normal">
                            {JSON.stringify(l.details)}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </>
            )}
          </div>
        </div>
      )}
    </CommandShell>
  );
}
