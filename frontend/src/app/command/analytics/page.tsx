"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Download } from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { toast } from "sonner";
import { CommandShell } from "@/components/CommandShell";
import { ErrorState, LoadingPanel } from "@/components/ui/Badges";
import { apiDownloadCsv, apiFetch } from "@/lib/api";
import { DISASTER_CATEGORIES, LIFECYCLE_STATUSES, humanize, priorityColorHex } from "@/lib/utils";

interface AnalyticsReport {
  filters_available: { districts: string[] };
  summary: {
    total_incidents: number;
    resolved_incidents: number;
    resolution_rate_pct: number;
    total_people_affected: number;
    trapped_flagged: number;
    medical_flagged: number;
    avg_time_to_dispatch_minutes: number | null;
    median_time_to_dispatch_minutes: number | null;
    dispatch_sample_count: number;
    avg_time_to_resolve_minutes: number | null;
    median_time_to_resolve_minutes: number | null;
    resolve_sample_count: number;
  };
  response_times?: {
    time_to_dispatch: { avg_minutes: number | null; median_minutes: number | null; sample_count: number };
    time_to_resolve: { avg_minutes: number | null; median_minutes: number | null; sample_count: number };
  };
  by_category: { name: string; value: number }[];
  by_priority: { name: string; key: string; value: number }[];
  by_status: { name: string; value: number }[];
  trend: { date: string; incidents: number }[];
  team_utilization: { code: string; name: string; availability: string; active_assignments: number; members: number }[];
  shelter_occupancy: { code: string; name: string; occupancy: number; capacity: number; available: number }[];
  resource_totals: { type: string; quantity: number; min_threshold: number }[];
}

export default function AnalyticsPage() {
  const [data, setData] = useState<AnalyticsReport | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [category, setCategory] = useState("all");
  const [priority, setPriority] = useState("all");
  const [status, setStatus] = useState("all");
  const [district, setDistrict] = useState("all");

  const loadReport = useCallback(async () => {
    setLoading(true);
    try {
      const qs = new URLSearchParams();
      if (category !== "all") qs.set("category", category);
      if (priority !== "all") qs.set("priority", priority);
      if (status !== "all") qs.set("status", status);
      if (district !== "all") qs.set("district", district);
      const res = await apiFetch<AnalyticsReport>(`/analytics/report?${qs.toString()}`);
      setData(res);
      setError(null);
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Failed to load analytics";
      setError(msg);
      toast.error(msg);
    } finally {
      setLoading(false);
    }
  }, [category, priority, status, district]);

  useEffect(() => {
    loadReport();
  }, [loadReport]);

  const handleExport = async () => {
    try {
      const qs = new URLSearchParams();
      if (category !== "all") qs.set("category", category);
      if (priority !== "all") qs.set("priority", priority);
      if (status !== "all") qs.set("status", status);
      await apiDownloadCsv(`/analytics/export/csv?${qs.toString()}`, "crisisgrid_incidents_export.csv");
      toast.success("CSV export downloaded.");
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Export failed (Admin only)");
    }
  };

  return (
    <CommandShell
      title="Analytics & Reporting"
      subtitle="Live database-computed metrics across incidents, response units, shelter occupancy, and relief inventory"
      breadcrumbs={[{ label: "Command Centre", href: "/command" }, { label: "Analytics" }]}
      allowedRoles={["admin", "shelter_manager"]}
      compactHeader
      actions={
        <button onClick={handleExport} className="ops-btn-primary text-xs py-1.5 px-3">
          <Download className="h-3.5 w-3.5" /> Export CSV
        </button>
      }
    >
      {/* Horizontal Filter Row (uses ops-select so filters never stack full-width on desktop!) */}
      <div className="ops-card p-2.5 mb-3 grid grid-cols-2 sm:flex sm:flex-wrap items-center gap-2">
        <select value={category} onChange={(e) => setCategory(e.target.value)} className="ops-select">
          <option value="all">All Categories</option>
          {DISASTER_CATEGORIES.map((c) => <option key={c.value} value={c.value}>{c.label}</option>)}
        </select>
        <select value={priority} onChange={(e) => setPriority(e.target.value)} className="ops-select">
          <option value="all">All Priorities</option>
          <option value="critical">Critical</option>
          <option value="high">High</option>
          <option value="medium">Medium</option>
          <option value="low">Low</option>
        </select>
        <select value={status} onChange={(e) => setStatus(e.target.value)} className="ops-select">
          <option value="all">All Statuses</option>
          {LIFECYCLE_STATUSES.map((s) => <option key={s} value={s}>{humanize(s)}</option>)}
        </select>
        <select value={district} onChange={(e) => setDistrict(e.target.value)} className="ops-select">
          <option value="all">All Districts</option>
          {(data?.filters_available.districts || []).map((d) => <option key={d} value={d}>{d}</option>)}
        </select>
      </div>

      {loading ? (
        <LoadingPanel label="Computing analytics from database..." />
      ) : error || !data ? (
        <ErrorState message={error || "Analytics unavailable."} onRetry={loadReport} />
      ) : (
        <div className="space-y-3.5">
          <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-8 gap-2.5">
            {[
              { label: "Incidents", val: data.summary.total_incidents },
              { label: "Resolved", val: data.summary.resolved_incidents },
              { label: "Resolution", val: `${data.summary.resolution_rate_pct}%` },
              { label: "Affected", val: data.summary.total_people_affected },
              { label: "Trapped", val: data.summary.trapped_flagged },
              { label: "Medical", val: data.summary.medical_flagged },
              {
                label: "Avg Dispatch",
                val:
                  data.summary.avg_time_to_dispatch_minutes !== null
                    ? data.summary.avg_time_to_dispatch_minutes >= 60
                      ? `${(data.summary.avg_time_to_dispatch_minutes / 60).toFixed(1)}h`
                      : `${Math.round(data.summary.avg_time_to_dispatch_minutes)}m`
                    : "—",
                sub: `n=${data.summary.dispatch_sample_count}`,
              },
              {
                label: "Avg Resolve",
                val:
                  data.summary.avg_time_to_resolve_minutes !== null
                    ? data.summary.avg_time_to_resolve_minutes >= 60
                      ? `${(data.summary.avg_time_to_resolve_minutes / 60).toFixed(1)}h`
                      : `${Math.round(data.summary.avg_time_to_resolve_minutes)}m`
                    : "—",
                sub: `n=${data.summary.resolve_sample_count}`,
              },
            ].map((k) => (
              <div key={k.label} className="ops-card px-3 py-2.5">
                <div className="text-[10px] uppercase tracking-wider text-ops-dim">{k.label}</div>
                <div className="mt-1 font-mono text-lg font-bold text-white tabular-nums">{k.val}</div>
                {"sub" in k && k.sub && (
                  <div className="text-[9.5px] font-mono text-ops-dim">{k.sub}</div>
                )}
              </div>
            ))}
          </div>

          <div className="grid gap-3 lg:grid-cols-2">
            <div className="ops-card p-4">
              <h3 className="text-[11px] font-semibold uppercase tracking-wider text-ops-muted mb-2.5">
                Incidents Over Time
              </h3>
              <div className="h-56">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={data.trend}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#1E293B" />
                    <XAxis dataKey="date" tick={{ fill: "#94A3B8", fontSize: 11 }} />
                    <YAxis allowDecimals={false} tick={{ fill: "#94A3B8", fontSize: 11 }} />
                    <Tooltip contentStyle={{ background: "#0F1627", border: "1px solid #2B3A55", fontSize: 12 }} />
                    <Line type="monotone" dataKey="incidents" stroke="#3B82F6" strokeWidth={2.5} dot={{ r: 4 }} />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="ops-card p-4">
              <h3 className="text-[11px] font-semibold uppercase tracking-wider text-ops-muted mb-2.5">
                Priority Breakdown
              </h3>
              <div className="h-56">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={data.by_priority}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#1E293B" />
                    <XAxis dataKey="name" tick={{ fill: "#94A3B8", fontSize: 11 }} />
                    <YAxis allowDecimals={false} tick={{ fill: "#94A3B8", fontSize: 11 }} />
                    <Tooltip contentStyle={{ background: "#0F1627", border: "1px solid #2B3A55", fontSize: 12 }} />
                    <Bar dataKey="value" radius={[3, 3, 0, 0]}>
                      {data.by_priority.map((e) => <Cell key={e.key} fill={priorityColorHex(e.key)} />)}
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="ops-card p-4">
              <h3 className="text-[11px] font-semibold uppercase tracking-wider text-ops-muted mb-2.5">
                Shelter Occupancy vs Capacity
              </h3>
              <div className="h-56">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={data.shelter_occupancy}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#1E293B" />
                    <XAxis dataKey="code" tick={{ fill: "#94A3B8", fontSize: 11 }} />
                    <YAxis tick={{ fill: "#94A3B8", fontSize: 11 }} />
                    <Tooltip contentStyle={{ background: "#0F1627", border: "1px solid #2B3A55", fontSize: 12 }} />
                    <Legend wrapperStyle={{ fontSize: 11 }} />
                    <Bar dataKey="occupancy" name="Occupied" fill="#3B82F6" radius={[3, 3, 0, 0]} />
                    <Bar dataKey="capacity" name="Capacity" fill="#334155" radius={[3, 3, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="ops-card p-4">
              <h3 className="text-[11px] font-semibold uppercase tracking-wider text-ops-muted mb-2.5">
                Aggregate Relief Stock vs Threshold
              </h3>
              <div className="h-56">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={data.resource_totals}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#1E293B" />
                    <XAxis dataKey="type" tick={{ fill: "#94A3B8", fontSize: 10 }} />
                    <YAxis tick={{ fill: "#94A3B8", fontSize: 11 }} />
                    <Tooltip contentStyle={{ background: "#0F1627", border: "1px solid #2B3A55", fontSize: 12 }} />
                    <Legend wrapperStyle={{ fontSize: 11 }} />
                    <Bar dataKey="quantity" name="Current Stock" fill="#22C55E" radius={[3, 3, 0, 0]} />
                    <Bar dataKey="min_threshold" name="Min Threshold" fill="#EF4444" radius={[3, 3, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>
          </div>
        </div>
      )}
    </CommandShell>
  );
}
