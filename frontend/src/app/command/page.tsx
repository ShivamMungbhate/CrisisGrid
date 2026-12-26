"use client";

import React, { useCallback, useEffect, useMemo, useState } from "react";
import dynamic from "next/dynamic";
import Link from "next/link";
import {
  AlertTriangle,
  ArrowUpRight,
  CheckCircle2,
  Clock,
  FlaskConical,
  Home,
  PackageX,
  RefreshCw,
  RotateCcw,
  ShieldAlert,
  Truck,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { toast } from "sonner";
import { CommandShell } from "@/components/CommandShell";
import {
  DemoTag,
  EmptyState,
  ErrorState,
  KpiCard,
  LoadingPanel,
  PriorityBadge,
  StatusBadge,
} from "@/components/ui/Badges";
import { apiFetch } from "@/lib/api";
import type {
  CommandOverview,
  DisasterHotspot,
  Facility,
  Incident,
  RescueTeam,
  SatelliteObservation,
  Shelter,
} from "@/lib/types";
import { PRIORITY_RANK, formatRelative, humanize, priorityColorHex } from "@/lib/utils";

const CrisisMap = dynamic(() => import("@/components/CrisisMap"), {
  ssr: false,
  loading: () => (
    <div className="h-[340px] lg:h-[calc(100vh-258px)] lg:min-h-[410px] lg:max-h-[540px] rounded-lg border border-ops-border bg-ops-panel animate-pulse" />
  ),
});

export default function CommandOverviewPage() {
  const [overview, setOverview] = useState<CommandOverview | null>(null);
  const [incidents, setIncidents] = useState<Incident[]>([]);
  const [teams, setTeams] = useState<RescueTeam[]>([]);
  const [shelters, setShelters] = useState<Shelter[]>([]);
  const [observations, setObservations] = useState<SatelliteObservation[]>([]);
  const [hotspots, setHotspots] = useState<DisasterHotspot[]>([]);
  const [facilities, setFacilities] = useState<Facility[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [demoBusy, setDemoBusy] = useState(false);

  const loadAll = useCallback(async () => {
    try {
      const [ov, inc, tm, sh, sat] = await Promise.all([
        apiFetch<CommandOverview>("/analytics/overview"),
        apiFetch<{ incidents: Incident[] }>("/incidents?limit=100"),
        apiFetch<{ teams: RescueTeam[] }>("/teams"),
        apiFetch<{ shelters: Shelter[] }>("/shelters"),
        apiFetch<{
          observations: SatelliteObservation[];
          hotspots: DisasterHotspot[];
          facilities: Facility[];
        }>("/satellite/layers"),
      ]);
      setOverview(ov);
      setIncidents(inc.incidents);
      setTeams(tm.teams);
      setShelters(sh.shelters);
      setObservations(sat.observations);
      setHotspots(sat.hotspots);
      setFacilities(sat.facilities);
      setError(null);
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Failed to load command data";
      setError(msg);
      toast.error(msg);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadAll();
    const id = setInterval(loadAll, 30000);
    return () => clearInterval(id);
  }, [loadAll]);

  const prioritizedFeed = useMemo(() => {
    return [...incidents].sort((a, b) => {
      const aClosed = a.status === "resolved" || a.status === "rejected" || a.status === "duplicate" ? 1 : 0;
      const bClosed = b.status === "resolved" || b.status === "rejected" || b.status === "duplicate" ? 1 : 0;
      if (aClosed !== bClosed) return aClosed - bClosed;
      const aRank = PRIORITY_RANK[a.final_priority || ""] ?? 4;
      const bRank = PRIORITY_RANK[b.final_priority || ""] ?? 4;
      if (aRank !== bRank) return aRank - bRank;
      return new Date(b.submitted_at).getTime() - new Date(a.submitted_at).getTime();
    });
  }, [incidents]);

  const simulateIncident = async (
    scenario: "flood_rooftop" | "medical_boat" | "duplicate_embankment" | "landslide_road"
  ) => {
    setDemoBusy(true);
    try {
      const res = await apiFetch<{
        tracking_code: string;
        ai_analysis: { recommended_priority: string; potential_duplicates: unknown[] };
      }>("/demo/simulate-incident", { method: "POST", body: JSON.stringify({ scenario }) });
      toast.success(
        `Simulated ${res.tracking_code} — AI: ${res.ai_analysis.recommended_priority.toUpperCase()}${
          res.ai_analysis.potential_duplicates.length > 0 ? " (Duplicate flagged)" : ""
        }`
      );
      await loadAll();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Simulation failed");
    } finally {
      setDemoBusy(false);
    }
  };

  const resetDemo = async () => {
    if (!confirm("Reset database to initial Assam Flood DEMO scenario records?")) return;
    setDemoBusy(true);
    try {
      await apiFetch("/demo/reset", { method: "POST" });
      toast.success("Demo scenario reset cleanly.");
      await loadAll();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Reset failed");
    } finally {
      setDemoBusy(false);
    }
  };

  const k = overview?.kpis;

  return (
    <CommandShell
      title="Command Overview"
      compactHeader
      allowedRoles={["admin"]}
      actions={
        <>
          <button onClick={loadAll} className="ops-btn-secondary text-xs py-1.5 px-2.5">
            <RefreshCw className="h-3.5 w-3.5" /> Refresh
          </button>
          <button onClick={resetDemo} disabled={demoBusy} className="ops-btn-secondary text-xs py-1.5 px-2.5 text-amber-300 border-amber-500/35">
            <RotateCcw className="h-3.5 w-3.5" /> Reset Demo
          </button>
          <Link href="/command/incidents" className="ops-btn-primary text-xs py-1.5 px-3">
            Incident Queue <ArrowUpRight className="h-3.5 w-3.5" />
          </Link>
        </>
      }
    >
      {loading ? (
        <LoadingPanel label="Loading command-centre telemetry..." />
      ) : error || !overview || !k ? (
        <ErrorState message={error || "Command overview data unavailable."} onRetry={loadAll} />
      ) : (
        <div className="space-y-3">
          {/* Compact Single-Row KPI Strip (short non-truncating labels) */}
          <div className="grid grid-cols-2 sm:grid-cols-4 xl:grid-cols-8 gap-2">
            <KpiCard label="Total" value={k.total_incidents} icon={<AlertTriangle className="h-3.5 w-3.5" />} tone="neutral" />
            <KpiCard label="Critical" value={k.critical_incidents} icon={<ShieldAlert className="h-3.5 w-3.5" />} tone="critical" />
            <KpiCard label="High" value={k.high_priority_incidents} icon={<AlertTriangle className="h-3.5 w-3.5" />} tone="high" />
            <KpiCard label="Pending" value={k.awaiting_verification} icon={<Clock className="h-3.5 w-3.5" />} tone="warning" />
            <KpiCard label="Deployed" value={`${k.active_rescue_teams}/${k.total_rescue_teams}`} icon={<Truck className="h-3.5 w-3.5" />} tone="accent" />
            <KpiCard label="Shelters" value={k.operational_shelters} icon={<Home className="h-3.5 w-3.5" />} tone="safe" />
            <KpiCard label="Shortages" value={k.resource_shortage_alerts} icon={<PackageX className="h-3.5 w-3.5" />} tone={k.resource_shortage_alerts > 0 ? "critical" : "safe"} />
            <KpiCard label="Resolved" value={k.resolved_incidents} icon={<CheckCircle2 className="h-3.5 w-3.5" />} tone="safe" />
          </div>

          {/* Primary Above-The-Fold Workspace: Map + Priority-First Incident Queue */}
          <div className="grid gap-3 lg:grid-cols-12 items-stretch">
            <div className="lg:col-span-8 flex flex-col min-w-0">
              <CrisisMap
                incidents={incidents}
                teams={teams}
                shelters={shelters}
                observations={observations}
                hotspots={hotspots}
                facilities={facilities}
                heightClass="h-[340px] lg:h-[calc(100vh-248px)] lg:min-h-[410px] lg:max-h-[540px]"
              />
            </div>

            <div className="lg:col-span-4 ops-card flex flex-col h-[380px] lg:h-[calc(100vh-248px)] lg:min-h-[410px] lg:max-h-[540px] min-w-0">
              <div className="flex items-center justify-between border-b border-ops-border px-3.5 py-2.5 shrink-0">
                <div className="flex items-center gap-2 min-w-0">
                  <h2 className="text-xs font-semibold uppercase tracking-wider text-white truncate">
                    Priority Queue
                  </h2>
                  <span className="rounded bg-ops-surface px-1.5 py-0.5 font-mono text-[10px] text-ops-muted tabular-nums">
                    {incidents.length}
                  </span>
                </div>
                <Link href="/command/incidents" className="text-[11px] font-medium text-blue-400 hover:underline whitespace-nowrap">
                  Manage all →
                </Link>
              </div>
              <div className="flex-1 overflow-y-auto divide-y divide-ops-border">
                {prioritizedFeed.length === 0 ? (
                  <div className="p-4">
                    <EmptyState
                      icon={<AlertTriangle className="h-4 w-4" />}
                      title="No active incidents"
                      description="New citizen reports or simulated alerts will appear here."
                    />
                  </div>
                ) : (
                  prioritizedFeed.slice(0, 14).map((inc) => (
                    <Link
                      key={inc.id}
                      href={`/command/incidents?id=${inc.id}`}
                      className="block px-3.5 py-2.5 hover:bg-ops-surface/75 transition"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-mono text-[11px] font-semibold text-blue-400">{inc.tracking_code}</span>
                        <span className="text-[10px] font-mono text-ops-dim tabular-nums">{formatRelative(inc.submitted_at)}</span>
                      </div>
                      <p className="mt-0.5 text-xs font-medium text-ops-text line-clamp-1">{inc.title}</p>
                      <p className="text-[11px] text-ops-muted line-clamp-1">{inc.location_address}</p>
                      <div className="mt-1.5 flex flex-wrap items-center gap-1.5">
                        <PriorityBadge priority={inc.final_priority} />
                        <StatusBadge status={inc.status} />
                        {inc.ai_analysis?.potential_duplicates && inc.ai_analysis.potential_duplicates.length > 0 && (
                          <span className="rounded border border-amber-500/40 bg-amber-500/10 px-1.5 py-0.5 text-[10px] font-medium text-amber-300 leading-none">
                            Possible Dup
                          </span>
                        )}
                        {inc.is_demo && <DemoTag label="DEMO" />}
                      </div>
                    </Link>
                  ))
                )}
              </div>
            </div>
          </div>

          {/* Compact Demo Scenario Simulator Bar (moved right below map+queue so above-the-fold stays clean) */}
          <div className="ops-card px-3.5 py-2.5 border-amber-500/30 bg-amber-500/5 flex flex-wrap items-center justify-between gap-2.5">
            <div className="flex items-center gap-2 text-xs">
              <FlaskConical className="h-4 w-4 text-amber-300 shrink-0" />
              <span className="font-semibold text-amber-200">Demo Simulator</span>
              <span className="hidden md:inline text-ops-muted text-[11px]">
                Inject a clearly labeled simulated report to run live AI triage and duplicate detection:
              </span>
            </div>
            <div className="flex flex-wrap items-center gap-1.5">
              <button disabled={demoBusy} onClick={() => simulateIncident("flood_rooftop")} className="ops-btn-secondary text-[11px] py-1 px-2.5">
                + Rooftop Trapped
              </button>
              <button disabled={demoBusy} onClick={() => simulateIncident("medical_boat")} className="ops-btn-secondary text-[11px] py-1 px-2.5">
                + Medical Boat
              </button>
              <button disabled={demoBusy} onClick={() => simulateIncident("duplicate_embankment")} className="ops-btn-secondary text-[11px] py-1 px-2.5 border-amber-500/40 text-amber-200">
                + Duplicate Report
              </button>
            </div>
          </div>

          {/* Operational Charts Row */}
          <div className="grid gap-3 lg:grid-cols-3">
            <div className="ops-card p-4">
              <h3 className="text-[11px] font-semibold uppercase tracking-wider text-ops-muted mb-3">
                Priority Distribution
              </h3>
              <div className="h-48">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={overview.charts.by_priority}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#1E293B" />
                    <XAxis dataKey="name" tick={{ fill: "#94A3B8", fontSize: 11 }} />
                    <YAxis allowDecimals={false} tick={{ fill: "#94A3B8", fontSize: 11 }} />
                    <Tooltip contentStyle={{ background: "#0F1627", border: "1px solid #2B3A55", fontSize: 12 }} />
                    <Bar dataKey="value" radius={[3, 3, 0, 0]}>
                      {overview.charts.by_priority.map((entry) => (
                        <Cell key={entry.key} fill={priorityColorHex(entry.key)} />
                      ))}
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="ops-card p-4">
              <h3 className="text-[11px] font-semibold uppercase tracking-wider text-ops-muted mb-3">
                Reports by Category
              </h3>
              <div className="h-48">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={overview.charts.by_category.slice(0, 6)} layout="vertical" margin={{ left: 10 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#1E293B" />
                    <XAxis type="number" allowDecimals={false} tick={{ fill: "#94A3B8", fontSize: 11 }} />
                    <YAxis type="category" dataKey="name" width={110} tick={{ fill: "#CBD5E1", fontSize: 10.5 }} />
                    <Tooltip contentStyle={{ background: "#0F1627", border: "1px solid #2B3A55", fontSize: 12 }} />
                    <Bar dataKey="value" fill="#3B82F6" radius={[0, 3, 3, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="ops-card p-4">
              <h3 className="text-[11px] font-semibold uppercase tracking-wider text-ops-muted mb-3">
                Reporting Trend
              </h3>
              <div className="h-48">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={overview.charts.trend}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#1E293B" />
                    <XAxis dataKey="period" tick={{ fill: "#94A3B8", fontSize: 10 }} />
                    <YAxis allowDecimals={false} tick={{ fill: "#94A3B8", fontSize: 11 }} />
                    <Tooltip contentStyle={{ background: "#0F1627", border: "1px solid #2B3A55", fontSize: 12 }} />
                    <Line type="monotone" dataKey="incidents" stroke="#3B82F6" strokeWidth={2} dot={{ r: 3 }} />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </div>
          </div>

          {/* Operational Readiness Row */}
          <div className="grid gap-3 lg:grid-cols-3">
            <div className="ops-card p-4 space-y-2.5">
              <div className="flex items-center justify-between">
                <h3 className="text-[11px] font-semibold uppercase tracking-wider text-ops-muted">Rescue Units</h3>
                <Link href="/command/teams" className="text-[11px] text-blue-400 hover:underline">Manage →</Link>
              </div>
              <div className="space-y-1.5">
                {teams.map((t) => (
                  <div key={t.id} className="flex items-center justify-between gap-2 rounded border border-ops-border bg-ops-surface/60 px-3 py-2 text-xs">
                    <div className="min-w-0">
                      <div className="font-medium text-ops-text truncate">{t.code} — {t.name}</div>
                      <div className="text-[10px] text-ops-dim truncate">{t.location_label || "Station unset"}</div>
                    </div>
                    <span
                      className={`shrink-0 rounded border px-2 py-0.5 text-[10px] font-semibold uppercase leading-none ${
                        t.availability === "available"
                          ? "border-emerald-500/35 bg-emerald-500/15 text-emerald-400"
                          : t.availability === "deployed"
                          ? "border-blue-500/35 bg-blue-500/15 text-blue-300"
                          : "border-slate-500/35 bg-slate-500/15 text-slate-300"
                      }`}
                    >
                      {t.availability}
                    </span>
                  </div>
                ))}
              </div>
            </div>

            <div className="ops-card p-4 space-y-2.5">
              <div className="flex items-center justify-between">
                <h3 className="text-[11px] font-semibold uppercase tracking-wider text-ops-muted">Shelter Occupancy</h3>
                <Link href="/command/shelters" className="text-[11px] text-blue-400 hover:underline">Manage →</Link>
              </div>
              <div className="space-y-2.5">
                {shelters.map((s) => (
                  <div key={s.id} className="space-y-1 text-xs">
                    <div className="flex justify-between gap-2">
                      <span className="font-medium text-ops-text truncate">{s.code} — {s.name}</span>
                      <span className="font-mono text-[11px] text-ops-muted shrink-0 tabular-nums">
                        {s.current_occupancy}/{s.total_capacity}
                      </span>
                    </div>
                    <div className="h-1.5 w-full rounded-full bg-ops-surface overflow-hidden">
                      <div
                        className={`h-full rounded-full ${
                          s.occupancy_pct >= 95 ? "bg-red-500" : s.occupancy_pct >= 80 ? "bg-orange-400" : "bg-emerald-500"
                        }`}
                        style={{ width: `${Math.min(100, s.occupancy_pct)}%` }}
                      />
                    </div>
                    <div className="flex justify-between text-[10px] text-ops-dim">
                      <span>{humanize(s.operational_status)}</span>
                      <span>{s.available_space} spaces free</span>
                    </div>
                  </div>
                ))}
              </div>
            </div>

            <div className="ops-card p-4 space-y-2.5">
              <div className="flex items-center justify-between">
                <h3 className="text-[11px] font-semibold uppercase tracking-wider text-red-400">Resource Shortage Alerts</h3>
                <span className="font-mono text-xs text-red-400 font-bold tabular-nums">{overview.shortage_alerts.length}</span>
              </div>
              {overview.shortage_alerts.length === 0 ? (
                <p className="text-xs text-ops-muted py-4">All shelter resources are above minimum thresholds.</p>
              ) : (
                <div className="space-y-1.5 max-h-56 overflow-y-auto pr-1">
                  {overview.shortage_alerts.map((al) => (
                    <div key={al.id} className="rounded border border-red-500/35 bg-red-500/10 px-3 py-2 text-xs">
                      <div className="flex items-center justify-between gap-2 font-medium text-red-300">
                        <span className="truncate">{al.item_name}</span>
                        <span className="font-mono text-[10.5px] shrink-0">{al.shelter_code}</span>
                      </div>
                      <div className="mt-0.5 text-[11px] text-ops-muted tabular-nums">
                        Stock: <strong className="text-white">{al.quantity} {al.unit}</strong> (Min: {al.min_threshold})
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        </div>
      )}
    </CommandShell>
  );
}
