"use client";

import React, { useEffect, useState } from "react";
import { ClipboardList, Globe2 } from "lucide-react";
import { toast } from "sonner";
import { CommandShell } from "@/components/CommandShell";
import { LoadingPanel } from "@/components/ui/Badges";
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

  useEffect(() => {
    Promise.all([
      apiFetch<{ logs: AuditLogEntry[] }>("/audit-logs"),
      apiFetch<{ providers: SatelliteProviderStatus[] }>("/satellite/providers"),
    ])
      .then(([a, p]) => {
        setLogs(a.logs);
        setProviders(p.providers);
      })
      .catch((err) => toast.error(err instanceof Error ? err.message : "Failed to load audit logs"))
      .finally(() => setLoading(false));
  }, []);

  return (
    <CommandShell
      title="Audit Log & Integration Adapters"
      subtitle="Accountability ledger for administrative decisions, AI overrides, and external satellite API configurations"
      breadcrumbs={[{ label: "Command Centre", href: "/command" }, { label: "Audit & Adapters" }]}
      allowedRoles={["admin"]}
    >
      {loading ? (
        <LoadingPanel />
      ) : (
        <div className="space-y-5">
          <div className="ops-card p-4 space-y-3">
            <h2 className="text-xs font-semibold uppercase tracking-wider text-ops-muted flex items-center gap-1.5">
              <Globe2 className="h-4 w-4 text-blue-400" /> External Satellite Data Integrations
            </h2>
            <div className="grid gap-3 md:grid-cols-3">
              {providers.map((p) => (
                <div key={p.id} className="rounded-md border border-ops-border bg-ops-surface/60 p-3 text-xs space-y-1.5">
                  <div className="font-semibold text-white">{p.name}</div>
                  <div className="text-[11px] text-ops-dim">{p.provider}</div>
                  <span className={`inline-block rounded px-2 py-0.5 text-[10px] font-mono ${p.configured ? "bg-emerald-500/15 text-emerald-400" : "bg-amber-500/15 text-amber-300"}`}>
                    {humanize(p.status)}
                  </span>
                  <p className="text-ops-muted text-[11px]">{p.notes}</p>
                  <div className="font-mono text-[10px] text-ops-dim">Env: {p.required_env.join(", ")}</div>
                </div>
              ))}
            </div>
          </div>

          <div className="ops-card overflow-hidden">
            <div className="flex items-center gap-2 border-b border-ops-border px-4 py-3">
              <ClipboardList className="h-4 w-4 text-blue-400" />
              <h2 className="text-xs font-semibold uppercase tracking-wider text-white">Recent Audit Events ({logs.length})</h2>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-ops-border bg-ops-surface/70 text-[10px] uppercase tracking-wider text-ops-dim">
                  <tr>
                    <th className="px-4 py-2.5">Timestamp</th>
                    <th className="px-4 py-2.5">Action</th>
                    <th className="px-4 py-2.5">Actor</th>
                    <th className="px-4 py-2.5">Entity</th>
                    <th className="px-4 py-2.5">Details</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-ops-border">
                  {logs.map((l) => (
                    <tr key={l.id} className="hover:bg-ops-surface/40">
                      <td className="px-4 py-2.5 font-mono text-[11px] text-ops-muted whitespace-nowrap">{formatDateTime(l.created_at)}</td>
                      <td className="px-4 py-2.5 font-mono font-semibold text-blue-300 whitespace-nowrap">{l.action}</td>
                      <td className="px-4 py-2.5 whitespace-nowrap">
                        <span className="text-ops-text">{l.actor_email}</span>{" "}
                        <span className="text-[10px] font-mono text-ops-dim">({l.actor_role})</span>
                      </td>
                      <td className="px-4 py-2.5 text-ops-muted whitespace-nowrap">{l.entity_type}</td>
                      <td className="px-4 py-2.5 font-mono text-[10px] text-ops-dim max-w-md truncate">
                        {JSON.stringify(l.details)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}
    </CommandShell>
  );
}
