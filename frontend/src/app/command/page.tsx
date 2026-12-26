"use client";

import React, { useCallback, useEffect, useState } from "react";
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
import { DemoTag, LoadingPanel, PriorityBadge, StatusBadge } from "@/components/ui/Badges";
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
import { formatRelative, humanize, priorityColorHex } from "@/lib/utils";

const CrisisMap = dynamic(() => import("@/components/CrisisMap"), {
  ssr: false,
  loading: () => <div className="h-[460px] rounded-lg border border-ops-border bg-ops-panel animate-pulse" />,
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
  const [demoBusy, setDemoBusy] = useState(false);

  const loadAll = useCallback(async () => {
    try {
      const [ov, inc, tm, sh, sat] = await Promise.all([
        apiFetch<CommandOverview>("/analytics/overview"),
        apiFetch<{ incidents: Incident[] }>("/incidents?limit=100"),
        apiFetch<{ teams: RescueTeam[] }>("/teams"),
        apiFetch<{ shelters: Shelter[] }>("/shelters"),
        apiFetch<{ observations: SatelliteObservation[]; hotspots: DisasterHotspot[]; facilities: Facility[] }>("/satellite/layers"),
      ]);
      setOverview(ov);
      setIncidents(inc.incidents);
      setTeams(tm.teams);
      setShelters(sh.shelters);
      setObservations(sat.observations);
      setHotspots(sat.hotspots);
      setFacilities(sat.facilities);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Failed to load command data");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadAll();
    const id = setInterval(loadAll, 30000);
    return () => clearInterval(id);
  }, [loadAll]);

  const simulateIncident = async (scenario: "flood_rooftop" | "medical_boat" | "duplicate_embankment" | "landslide_road") => {
    setDemoBusy(true);
    try {
      const res = await apiFetch<{ tracking_code: string; ai_analysis: { recommended_priority: string; potential_duplicates: unknown[] } }>(
        "/demo/simulate-incident",
        { method: "POST", body: JSON.stringify({ scenario }) }
      );
      toast.success(
        `Simulated ${res.tracking_code} • AI priority: ${res.ai_analysis.recommended_priority.toUpperCase()}${
          res.ai_analysis.potential_duplicates.length > 0 ? " • Duplicate flagged!" : ""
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
      title="Disaster Command Centre"
      subtitle="Unified operational picture — AI triage, geospatial hazards, rescue units & relief resources"
      breadcrumbs={[{ label: "CrisisGrid", href: "/" }, { label: "Command Overview" }]}
      allowedRoles={["admin"]}
      actions={
        <>
          <button onClick={loadAll} className="ops-btn-secondary text-xs py-1.5">
            <RefreshCw className="h-3.5 w-3.5" /> Refresh
          </button>
          <button onClick={resetDemo} disabled={demoBusy} className="ops-btn-secondary text-xs py-1.5 text-amber-300 border-amber-500/35">
            <RotateCcw className="h-3.5 w-3.5" /> Reset Demo
          </button>
          <Link href="/command/incidents" className="ops-btn-primary text-xs py-1.5">
            Review Queue <ArrowUpRight className="h-3.5 w-3.5" />
          </Link>
        </>
      }
    >
      {loading || !overview || !k ? (
        <LoadingPanel label="Loading command-centre telemetry..." />
      ) : (
        <div className="space-y-5">
          {/* KPI Strip */}
          <div className="grid grid-cols-2 md:grid-cols-4 xl:grid-cols-8 gap-3">
            {[
              { label: "Total Incidents", val: k.total_incidents, icon: AlertTriangle, color: "text-white" },
              { label: "Critical Active", val: k.critical_incidents, icon: ShieldAlert, color: "text-red-400" },
              { label: "High Priority", val: k.high_priority_incidents, icon: AlertTriangle, color: "text-orange-400" },
              { label: "Awaiting Review", val: k.awaiting_verification, icon: Clock, color: "text-amber-300" },
              { label: "Teams Deployed", val: `${k.active_rescue_teams}/${k.total_rescue_teams}`, icon: Truck, color: "text-blue-400" },
              { label: "Shelters Open", val: k.operational_shelters, icon: Home, color: "text-emerald-400" },
              { label: "Stock Alerts", val: k.resource_shortage_alerts, icon: PackageX, color: "text-red-400" },
              { label: "Resolved", val: k.resolved_incidents, icon: CheckCircle2, color: "text-emerald-400" },
            ].map((item) => {
              const Icon = item.icon;
              return (
                <div key={item.label} className="ops-card px-3.5 py-3">
                  <div className="flex items-center justify-between text-ops-dim">
                    <span className="text-[10px] font-medium uppercase tracking-wider truncate">{item.label}</span>
                    <Icon className={`h-3.5 w-3.5 shrink-0 ${item.color}`} />
                  </div>
                  <div className={`mt-1.5 font-mono text-xl font-bold ${item.color}`}>{item.val}</div>
                </div>
              );
            })}
          </div>

          {/* Demo Simulator Toolbar */}
          <div className="ops-card p-3 border-amber-500/30 bg-amber-500/5 flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-2 text-xs">
              <FlaskConical className="h-4 w-4 text-amber-300 shrink-0" />
              <span className="font-semibold text-amber-200">Demo Scenario Simulator</span>
              <span className="hidden md:inline text-ops-muted">
                Inject a clearly labeled simulated report to watch live AI classification, priority scoring &amp; duplicate detection:
              </span>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <button disabled={demoBusy} onClick={() => simulateIncident("flood_rooftop")} className="ops-btn-secondary text-[11px] py-1 px-2.5">
                + Rooftop Trapped
              </button>
              <button disabled={demoBusy} onClick={() => simulateIncident("medical_boat")} className="ops-btn-secondary text-[11px] py-1 px-2.5">
                + Medical Boat
              </button>
              <button disabled={demoBusy} onClick={() => simulateIncident("duplicate_embankment")} className="ops-btn-secondary text-[11px] py-1 px-2.5 border-purple-500/40 text-purple-300">
                + Duplicate Report
              </button>
            </div>
          </div>

          {/* Primary Map + Live Incident Feed */}
          <div className="grid gap-4 lg:grid-cols-12">
            <div className="lg:col-span-8 space-y-2">
              <div className="flex items-center justify-between px-0.5">
                <h2 className="text-xs font-semibold uppercase tracking-wider text-ops-muted">
                  Operational Intelligence Map — Kamrup / Brahmaputra Corridor
                </h2>
                <Link href="/command/map" className="text-xs text-blue-400 hover:underline">
                  Full-Screen Map &amp; Provenance →
                </Link>
              </div>
              <CrisisMap
                incidents={incidents}
                teams={teams}
                shelters={shelters}
                observations={observations}
                hotspots={hotspots}
                facilities={facilities}
                heightClass="h-[460px]"
              />
            </div>

            <div className="lg:col-span-4 ops-card flex flex-col h-[488px]">
              <div className="flex items-center justify-between border-b border-ops-border px-4 py-3">
                <h2 className="text-xs font-semibold uppercase tracking-wider text-white">Live Incident Feed</h2>
                <Link href="/command/incidents" className="text-[11px] text-blue-400 hover:underline">
                  View all ({incidents.length})
                </Link>
              </div>
              <div className="flex-1 overflow-y-auto divide-y divide-ops-border">
                {incidents.slice(0, 12).map((inc) => (
                  <Link
                    key={inc.id}
                    href={`/command/incidents?id=${inc.id}`}
                    className="block px-4 py-3 hover:bg-ops-surface/70 transition"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-mono text-[11px] font-semibold text-blue-400">{inc.tracking_code}</span>
                      <span className="text-[10px] font-mono text-ops-dim">{formatRelative(inc.submitted_at)}</span>
                    </div>
                    <p className="mt-1 text-xs font-medium text-ops-text line-clamp-1">{inc.title}</p>
                    <p className="text-[11px] text-ops-muted line-clamp-1">{inc.location_address}</p>
                    <div className="mt-2 flex flex-wrap items-center gap-1.5">
                      <PriorityBadge priority={inc.final_priority} />
                      <StatusBadge status={inc.status} />
                      {inc.ai_analysis?.potential_duplicates && inc.ai_analysis.potential_duplicates.length > 0 && (
                        <span className="rounded border border-purple-500/40 bg-purple-500/15 px-1.5 py-0.5 text-[10px] font-medium text-purple-300">
                          Dup Flag
                        </span>
                      )}
                      {inc.is_demo && <DemoTag label="DEMO" />}
                    </div>
                  </Link>
                ))}
              </div>
            </div>
          </div>

          {/* Analytics Charts Row */}
          <div className="grid gap-4 lg:grid-cols-3">
            <div className="ops-card p-4">
              <h3 className="text-xs font-semibold uppercase tracking-wider text-ops-muted mb-3">Priority Distribution</h3>
              <div className="h-52">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={overview.charts.by_priority}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#1E293B" />
                    <XAxis dataKey="name" tick={{ fill: "#94A3B8", fontSize: 11 }} />
                    <YAxis allowDecimals={false} tick={{ fill: "#94A3B8", fontSize: 11 }} />
                    <Tooltip contentStyle={{ background: "#0F1627", border: "1px solid #2B3A55", fontSize: 12 }} />
                    <Bar dataKey="value" radius={[4, 4, 0, 0]}>
                      {overview.charts.by_priority.map((entry) => (
                        <Cell key={entry.key} fill={priorityColorHex(entry.key)} />
                      ))}
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="ops-card p-4">
              <h3 className="text-xs font-semibold uppercase tracking-wider text-ops-muted mb-3">Reports by Category</h3>
              <div className="h-52">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={overview.charts.by_category.slice(0, 6)} layout="vertical" margin={{ left: 16 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#1E293B" />
                    <XAxis type="number" allowDecimals={false} tick={{ fill: "#94A3B8", fontSize: 11 }} />
                    <YAxis type="category" dataKey="name" width={105} tick={{ fill: "#CBD5E1", fontSize: 10 }} />
                    <Tooltip contentStyle={{ background: "#0F1627", border: "1px solid #2B3A55", fontSize: 12 }} />
                    <Bar dataKey="value" fill="#3B82F6" radius={[0, 4, 4, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="ops-card p-4">
              <h3 className="text-xs font-semibold uppercase tracking-wider text-ops-muted mb-3">Incident Reporting Trend</h3>
              <div className="h-52">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={overview.charts.trend}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#1E293B" />
                    <XAxis dataKey="period" tick={{ fill: "#94A3B8", fontSize: 10 }} />
                    <YAxis allowDecimals={false} tick={{ fill: "#94A3B8", fontSize: 11 }} />
                    <Tooltip contentStyle={{ background: "#0F1627", border: "1px solid #2B3A55", fontSize: 12 }} />
                    <Line type="monotone" dataKey="incidents" stroke="#38BDF8" strokeWidth={2} dot={{ r: 3 }} />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </div>
          </div>

          {/* Operational Readiness Row */}
          <div className="grid gap-4 lg:grid-cols-3">
            {/* Rescue Team Availability */}
            <div className="ops-card p-4 space-y-3">
              <div className="flex items-center justify-between">
                <h3 className="text-xs font-semibold uppercase tracking-wider text-ops-muted">Rescue Units</h3>
                <Link href="/command/teams" className="text-[11px] text-blue-400 hover:underline">Manage →</Link>
              </div>
              <div className="space-y-2">
                {teams.map((t) => (
                  <div key={t.id} className="flex items-center justify-between rounded border border-ops-border bg-ops-surface/60 px-3 py-2 text-xs">
                    <div className="min-w-0">
                      <div className="font-medium text-ops-text truncate">{t.code} — {t.name}</div>
                      <div className="text-[10px] text-ops-dim truncate">{t.location_label || "Station unset"}</div>
                    </div>
                    <span
                      className={`shrink-0 rounded px-2 py-0.5 text-[10px] font-semibold uppercase ${
                        t.availability === "available"
                          ? "bg-emerald-500/15 text-emerald-400"
                          : t.availability === "deployed"
                          ? "bg-blue-500/15 text-blue-400"
                          : "bg-slate-500/20 text-slate-300"
                      }`}
                    >
                      {t.availability}
                    </span>
                  </div>
                ))}
              </div>
            </div>

            {/* Shelter Capacity */}
            <div className="ops-card p-4 space-y-3">
              <div className="flex items-center justify-between">
                <h3 className="text-xs font-semibold uppercase tracking-wider text-ops-muted">Shelter Occupancy</h3>
                <Link href="/command/shelters" className="text-[11px] text-blue-400 hover:underline">Manage →</Link>
              </div>
              <div className="space-y-3">
                {shelters.map((s) => (
                  <div key={s.id} className="space-y-1 text-xs">
                    <div className="flex justify-between">
                      <span className="font-medium text-ops-text truncate pr-2">{s.code} — {s.name}</span>
                      <span className="font-mono text-[11px] text-ops-muted shrink-0">
                        {s.current_occupancy}/{s.total_capacity}
                      </span>
                    </div>
                    <div className="h-2 w-full rounded-full bg-ops-surface overflow-hidden">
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

            {/* Resource Shortage Alerts */}
            <div className="ops-card p-4 space-y-3">
              <div className="flex items-center justify-between">
                <h3 className="text-xs font-semibold uppercase tracking-wider text-red-400">Resource Shortage Alerts</h3>
                <span className="font-mono text-xs text-red-400 font-bold">{overview.shortage_alerts.length}</span>
              </div>
              {overview.shortage_alerts.length === 0 ? (
                <p className="text-xs text-ops-muted py-4">All shelter resources are above minimum thresholds.</p>
              ) : (
                <div className="space-y-2 max-h-56 overflow-y-auto pr-1">
                  {overview.shortage_alerts.map((al) => (
                    <div key={al.id} className="rounded border border-red-500/30 bg-red-500/10 px-3 py-2 text-xs">
                      <div className="flex items-center justify-between font-medium text-red-300">
                        <span className="truncate">{al.item_name}</span>
                        <span className="font-mono text-[11px] shrink-0">{al.shelter_code}</span>
                      </div>
                      <div className="mt-0.5 text-[11px] text-ops-muted">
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
