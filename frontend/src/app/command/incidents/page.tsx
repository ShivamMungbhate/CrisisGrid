"use client";

import React, { Suspense, useCallback, useEffect, useMemo, useState } from "react";
import { useSearchParams } from "next/navigation";
import {
  AlertTriangle,
  CheckCircle2,
  Copy,
  MapPin,
  Satellite,
  Sparkles,
  Truck,
  Users,
  X,
  XCircle,
} from "lucide-react";
import { toast } from "sonner";
import { CommandShell } from "@/components/CommandShell";
import {
  DemoTag,
  EmptyState,
  ErrorState,
  LoadingPanel,
  PriorityBadge,
  StatusBadge,
} from "@/components/ui/Badges";
import { apiFetch } from "@/lib/api";
import type { Incident, IncidentHotspotCorrelation, PriorityLevel, RescueTeam } from "@/lib/types";
import {
  DISASTER_CATEGORIES,
  LIFECYCLE_STATUSES,
  PRIORITY_RANK,
  formatDateTime,
  humanize,
} from "@/lib/utils";

function IncidentsContent() {
  const params = useSearchParams();
  const [incidents, setIncidents] = useState<Incident[]>([]);
  const [teams, setTeams] = useState<RescueTeam[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [selected, setSelected] = useState<Incident | null>(null);

  const [statusFilter, setStatusFilter] = useState("all");
  const [priorityFilter, setPriorityFilter] = useState("all");
  const [categoryFilter, setCategoryFilter] = useState("all");
  const [onlyDuplicates, setOnlyDuplicates] = useState(false);
  const [sortBy, setSortBy] = useState<"priority" | "newest">("priority");
  const [search, setSearch] = useState(params.get("search") || "");

  // Action states inside drawer
  const [overridePrio, setOverridePrio] = useState<PriorityLevel>("high");
  const [overrideReason, setOverrideReason] = useState("");
  const [internalNotes, setInternalNotes] = useState("");
  const [assignTeamId, setAssignTeamId] = useState("");
  const [dispatchNotes, setDispatchNotes] = useState("");
  const [busy, setBusy] = useState(false);
  const [nearbyHotspots, setNearbyHotspots] = useState<IncidentHotspotCorrelation | null>(null);

  const openIncident = useCallback(
    (inc: Incident, availableTeams?: RescueTeam[]) => {
      setSelected(inc);
      setOverridePrio(inc.final_priority || "medium");
      setOverrideReason(inc.priority_override_reason || "");
      setInternalNotes(inc.internal_notes || "");
      const list = availableTeams ?? teams;
      const avail = list.find((t) => t.availability === "available");
      setAssignTeamId(avail?.id || list[0]?.id || "");
      setDispatchNotes("");
      setNearbyHotspots(null);
      apiFetch<IncidentHotspotCorrelation>(`/satellite/correlations/incident/${inc.id}`)
        .then(setNearbyHotspots)
        .catch(() => setNearbyHotspots(null));
    },
    [teams]
  );

  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      const qs = new URLSearchParams();
      if (statusFilter !== "all") qs.set("status", statusFilter);
      if (priorityFilter !== "all") qs.set("priority", priorityFilter);
      if (categoryFilter !== "all") qs.set("category", categoryFilter);
      if (search.trim()) qs.set("search", search.trim());
      if (onlyDuplicates) qs.set("has_duplicates", "true");
      const [incRes, teamRes] = await Promise.all([
        apiFetch<{ incidents: Incident[] }>(`/incidents?${qs.toString()}`),
        apiFetch<{ teams: RescueTeam[] }>("/teams"),
      ]);
      setIncidents(incRes.incidents);
      setTeams(teamRes.teams);
      setError(null);
      if (selected) {
        const refreshed = incRes.incidents.find((i) => i.id === selected.id);
        if (refreshed) setSelected(refreshed);
      } else if (params.get("id")) {
        const match = incRes.incidents.find((i) => i.id === params.get("id"));
        if (match) openIncident(match, teamRes.teams);
      }
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Failed to load incidents";
      setError(msg);
      toast.error(msg);
    } finally {
      setLoading(false);
    }
  }, [statusFilter, priorityFilter, categoryFilter, onlyDuplicates, search]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const sortedIncidents = useMemo(() => {
    return [...incidents].sort((a, b) => {
      if (sortBy === "priority") {
        const aRank = PRIORITY_RANK[a.final_priority || ""] ?? 4;
        const bRank = PRIORITY_RANK[b.final_priority || ""] ?? 4;
        if (aRank !== bRank) return aRank - bRank;
      }
      return new Date(b.submitted_at).getTime() - new Date(a.submitted_at).getTime();
    });
  }, [incidents, sortBy]);

  const updateIncident = async (payload: Record<string, unknown>, successMsg: string) => {
    if (!selected) return;
    setBusy(true);
    try {
      const res = await apiFetch<{ incident: Incident }>(`/incidents/${selected.id}`, {
        method: "PATCH",
        body: JSON.stringify(payload),
      });
      setSelected(res.incident);
      setIncidents((prev) => prev.map((i) => (i.id === res.incident.id ? res.incident : i)));
      toast.success(successMsg);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Update failed");
    } finally {
      setBusy(false);
    }
  };

  const handleAssignTeam = async () => {
    if (!selected || !assignTeamId) return;
    setBusy(true);
    try {
      await apiFetch(`/incidents/${selected.id}/assign`, {
        method: "POST",
        body: JSON.stringify({
          team_id: assignTeamId,
          dispatch_notes: dispatchNotes || "Administrator-approved dispatch",
        }),
      });
      toast.success("Rescue team assigned (human-approved).");
      await loadData();
      const refreshed = await apiFetch<{ incident: Incident }>(`/incidents/${selected.id}`);
      setSelected(refreshed.incident);
      setDispatchNotes("");
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Assignment failed");
    } finally {
      setBusy(false);
    }
  };

  const clearFilters = () => {
    setStatusFilter("all");
    setPriorityFilter("all");
    setCategoryFilter("all");
    setOnlyDuplicates(false);
    setSearch("");
  };

  return (
    <CommandShell
      title="Incident Queue & AI Triage"
      subtitle="Verify reports, inspect explainable AI scores, review duplicate flags, and approve rescue dispatch"
      breadcrumbs={[{ label: "Command Centre", href: "/command" }, { label: "Incident Queue" }]}
      allowedRoles={["admin"]}
    >
      {/* Horizontal Filter Toolbar (fixed ops-select class so filters stay in ONE row on desktop) */}
      <div className="ops-card p-3 mb-3 flex flex-col lg:flex-row lg:items-center gap-2.5">
        <input
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          placeholder="Search ID, title, location..."
          className="ops-input py-1.5 text-xs lg:w-64 shrink-0"
        />
        <div className="grid grid-cols-2 sm:flex sm:flex-wrap items-center gap-2 flex-1">
          <select value={priorityFilter} onChange={(e) => setPriorityFilter(e.target.value)} className="ops-select">
            <option value="all">All Priorities</option>
            <option value="critical">Critical</option>
            <option value="high">High</option>
            <option value="medium">Medium</option>
            <option value="low">Low</option>
          </select>
          <select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)} className="ops-select">
            <option value="all">All Statuses</option>
            {LIFECYCLE_STATUSES.map((s) => (
              <option key={s} value={s}>{humanize(s)}</option>
            ))}
          </select>
          <select value={categoryFilter} onChange={(e) => setCategoryFilter(e.target.value)} className="ops-select">
            <option value="all">All Categories</option>
            {DISASTER_CATEGORIES.map((c) => (
              <option key={c.value} value={c.value}>{c.label}</option>
            ))}
          </select>
          <select value={sortBy} onChange={(e) => setSortBy(e.target.value as "priority" | "newest")} className="ops-select">
            <option value="priority">Sort: Highest Priority</option>
            <option value="newest">Sort: Newest First</option>
          </select>
          <label className="col-span-2 sm:col-span-1 inline-flex items-center gap-1.5 text-xs text-amber-300 cursor-pointer px-1.5 py-1 whitespace-nowrap">
            <input
              type="checkbox"
              checked={onlyDuplicates}
              onChange={(e) => setOnlyDuplicates(e.target.checked)}
              className="accent-blue-500"
            />
            Duplicates only
          </label>
        </div>
        {(statusFilter !== "all" || priorityFilter !== "all" || categoryFilter !== "all" || onlyDuplicates || search) && (
          <button onClick={clearFilters} className="text-[11px] text-blue-400 hover:underline whitespace-nowrap self-start lg:self-center">
            Reset filters
          </button>
        )}
      </div>

      {loading ? (
        <LoadingPanel label="Loading incident queue..." />
      ) : error ? (
        <ErrorState message={error} onRetry={loadData} />
      ) : sortedIncidents.length === 0 ? (
        <EmptyState
          icon={<AlertTriangle className="h-5 w-5" />}
          title="No matching incidents"
          description="Try clearing or broadening your priority, status, or search filters."
          action={
            <button onClick={clearFilters} className="ops-btn-secondary text-xs py-1.5">
              Clear Filters
            </button>
          }
        />
      ) : (
        <>
          {/* Mobile Stacked Cards (zero horizontal overflow at 390px) */}
          <div className="md:hidden space-y-2.5">
            {sortedIncidents.map((inc) => {
              const dups = inc.ai_analysis?.potential_duplicates || [];
              return (
                <button
                  key={inc.id}
                  type="button"
                  onClick={() => openIncident(inc)}
                  className="ops-card w-full p-3.5 text-left space-y-2 hover:border-blue-500/50 transition"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-mono text-xs font-bold text-blue-400">{inc.tracking_code}</span>
                    <PriorityBadge priority={inc.final_priority} />
                  </div>
                  <div>
                    <div className="text-sm font-medium text-white leading-snug">{inc.title}</div>
                    <div className="mt-0.5 text-xs text-ops-muted">{inc.location_address}</div>
                  </div>
                  <div className="flex flex-wrap items-center gap-1.5 pt-0.5">
                    <StatusBadge status={inc.status} />
                    <span className="rounded border border-ops-border bg-ops-surface px-1.5 py-0.5 text-[10px] text-ops-muted">
                      {humanize(inc.ai_analysis?.predicted_category || inc.reported_category)}
                    </span>
                    {dups.length > 0 && (
                      <span className="rounded border border-amber-500/40 bg-amber-500/10 px-1.5 py-0.5 text-[10px] text-amber-300">
                        {dups.length} Dup
                      </span>
                    )}
                    {inc.is_demo && <DemoTag label="DEMO" />}
                  </div>
                  <div className="flex items-center justify-between text-[10.5px] font-mono text-ops-dim pt-1 border-t border-ops-border/70">
                    <span>Score: {inc.ai_analysis?.priority_score ?? "—"}/100</span>
                    <span>{formatDateTime(inc.submitted_at)}</span>
                  </div>
                </button>
              );
            })}
          </div>

          {/* Desktop / Tablet Scannable Table */}
          <div className="hidden md:block ops-card overflow-hidden">
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-ops-border bg-ops-surface/85 text-[10.5px] uppercase tracking-wider text-ops-dim">
                  <tr>
                    <th className="px-4 py-2.5">ID</th>
                    <th className="px-4 py-2.5">Priority / Score</th>
                    <th className="px-4 py-2.5">Incident &amp; Location</th>
                    <th className="px-4 py-2.5">AI Category</th>
                    <th className="px-4 py-2.5">Status</th>
                    <th className="px-4 py-2.5">Flags</th>
                    <th className="px-4 py-2.5">Submitted</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-ops-border">
                  {sortedIncidents.map((inc) => {
                    const dups = inc.ai_analysis?.potential_duplicates || [];
                    return (
                      <tr
                        key={inc.id}
                        onClick={() => openIncident(inc)}
                        className="cursor-pointer hover:bg-ops-surface/65 transition"
                      >
                        <td className="px-4 py-2.5 font-mono font-semibold text-blue-400 whitespace-nowrap">
                          <div>{inc.tracking_code}</div>
                          {inc.is_demo && <DemoTag label="DEMO" className="mt-1" />}
                        </td>
                        <td className="px-4 py-2.5 whitespace-nowrap">
                          <PriorityBadge priority={inc.final_priority} />
                          <div className="mt-1 font-mono text-[10px] text-ops-dim tabular-nums">
                            {inc.ai_analysis?.priority_score ?? "—"}/100
                            {inc.priority_overridden && " (override)"}
                          </div>
                        </td>
                        <td className="px-4 py-2.5 max-w-sm">
                          <div className="font-medium text-ops-text line-clamp-1">{inc.title}</div>
                          <div className="text-[11px] text-ops-muted line-clamp-1">{inc.location_address}</div>
                        </td>
                        <td className="px-4 py-2.5 whitespace-nowrap">
                          <div className="text-ops-text">{humanize(inc.ai_analysis?.predicted_category || inc.reported_category)}</div>
                          {inc.ai_analysis?.category_confidence !== undefined && (
                            <div className="text-[10px] font-mono text-ops-dim tabular-nums">
                              {Math.round(inc.ai_analysis.category_confidence * 100)}% conf.
                            </div>
                          )}
                        </td>
                        <td className="px-4 py-2.5 whitespace-nowrap">
                          <StatusBadge status={inc.status} />
                        </td>
                        <td className="px-4 py-2.5 whitespace-nowrap">
                          <div className="flex flex-wrap gap-1">
                            {inc.anyone_trapped && (
                              <span className="rounded border border-red-500/35 bg-red-500/15 px-1.5 py-0.5 text-[10px] font-medium text-red-300">
                                Trapped
                              </span>
                            )}
                            {inc.medical_required && (
                              <span className="rounded border border-orange-500/35 bg-orange-500/15 px-1.5 py-0.5 text-[10px] font-medium text-orange-300">
                                Medical
                              </span>
                            )}
                            {dups.length > 0 && (
                              <span className="rounded border border-amber-500/40 bg-amber-500/10 px-1.5 py-0.5 text-[10px] font-medium text-amber-300">
                                {dups.length} Dup
                              </span>
                            )}
                          </div>
                        </td>
                        <td className="px-4 py-2.5 font-mono text-[11px] text-ops-muted whitespace-nowrap tabular-nums">
                          {formatDateTime(inc.submitted_at)}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </div>
        </>
      )}

      {/* Incident Detail Dossier Drawer */}
      {selected && (
        <div className="fixed inset-0 z-50 flex justify-end">
          <div className="fixed inset-0 bg-black/70" onClick={() => setSelected(null)} />
          <div className="relative z-10 flex h-full w-full max-w-2xl flex-col border-l border-ops-borderStrong bg-ops-panel shadow-2xl">
            <div className="flex items-start justify-between border-b border-ops-border px-4 sm:px-5 py-3.5">
              <div className="min-w-0 pr-2">
                <div className="flex flex-wrap items-center gap-1.5">
                  <span className="font-mono text-sm font-bold text-blue-400">{selected.tracking_code}</span>
                  <PriorityBadge priority={selected.final_priority} />
                  <StatusBadge status={selected.status} />
                  {selected.is_demo && <DemoTag />}
                </div>
                <h2 className="mt-1 text-sm sm:text-base font-semibold text-white leading-snug">{selected.title}</h2>
              </div>
              <button
                onClick={() => setSelected(null)}
                aria-label="Close drawer"
                className="rounded p-1.5 text-ops-muted hover:bg-ops-surface hover:text-white shrink-0"
              >
                <X className="h-5 w-5" />
              </button>
            </div>

            <div className="flex-1 overflow-y-auto p-4 sm:p-5 space-y-4 text-xs">
              {/* Quick Verification Actions at Top so operators don't scroll past everything */}
              <section className="rounded-lg border border-ops-borderStrong bg-ops-surface/70 p-3.5 space-y-2.5">
                <div className="text-[10px] font-mono uppercase tracking-wider text-ops-dim">
                  Quick Actions (Human Verification)
                </div>
                <div className="flex flex-wrap gap-2">
                  <button
                    disabled={busy}
                    onClick={() => updateIncident({ status: "verified", reason: "Verified by administrator" }, "Incident verified")}
                    className="ops-btn-primary text-xs py-1.5"
                  >
                    <CheckCircle2 className="h-3.5 w-3.5" /> Verify
                  </button>
                  <button
                    disabled={busy}
                    onClick={() => updateIncident({ status: "under_verification", reason: "Flagged for field verification" }, "Moved to Under Verification")}
                    className="ops-btn-secondary text-xs py-1.5"
                  >
                    Under Verification
                  </button>
                  <button
                    disabled={busy}
                    onClick={() => updateIncident({ status: "resolved", reason: "Closed by command administrator" }, "Incident marked resolved")}
                    className="ops-btn-secondary text-xs py-1.5 text-emerald-400 border-emerald-500/35"
                  >
                    Mark Resolved
                  </button>
                  <button
                    disabled={busy}
                    onClick={() => updateIncident({ status: "rejected", reason: "Rejected as invalid/unverifiable" }, "Incident rejected")}
                    className="ops-btn-secondary text-xs py-1.5 text-red-400 border-red-500/35"
                  >
                    <XCircle className="h-3.5 w-3.5" /> Reject
                  </button>
                </div>
              </section>

              {/* Potential Duplicates (prominently surfaced right under actions) */}
              {selected.ai_analysis?.potential_duplicates && selected.ai_analysis.potential_duplicates.length > 0 && (
                <section className="rounded-lg border border-amber-500/40 bg-amber-500/10 p-3.5 space-y-2">
                  <div className="flex items-center gap-1.5 font-semibold text-amber-300">
                    <Copy className="h-4 w-4" /> Potential Duplicate Detected (Human Review Required)
                  </div>
                  <p className="text-[11px] text-ops-muted">
                    Engine: {selected.ai_analysis.similarity_engine}. Reports are never auto-deleted.
                  </p>
                  <div className="space-y-2">
                    {selected.ai_analysis.potential_duplicates.map((dup) => (
                      <div key={dup.incident_id} className="flex flex-wrap items-center justify-between gap-2 rounded border border-amber-500/30 bg-ops-panel p-2.5">
                        <div className="min-w-0">
                          <div className="font-mono text-amber-300 font-semibold">
                            {dup.tracking_code} — Match {Math.round(dup.combined_score * 100)}%
                          </div>
                          <div className="text-ops-text">{dup.title}</div>
                          <div className="text-[10px] font-mono text-ops-dim">
                            Text: {dup.text_similarity} • Dist: {dup.distance_km ?? "n/a"} km • Time diff: {dup.time_diff_hours ?? "n/a"}h
                          </div>
                        </div>
                        <button
                          disabled={busy}
                          onClick={() =>
                            updateIncident(
                              {
                                status: "duplicate",
                                duplicate_of_incident_id: dup.incident_id,
                                reason: `Verified duplicate of ${dup.tracking_code}`,
                              },
                              "Marked as duplicate"
                            )
                          }
                          className="ops-btn-secondary text-[11px] py-1 px-2.5"
                        >
                          Mark Duplicate
                        </button>
                      </div>
                    ))}
                  </div>
                </section>
              )}

              {/* Citizen Submitted Section */}
              <section className="rounded-lg border border-ops-border bg-ops-surface/45 p-3.5 space-y-2">
                <div className="text-[10px] font-mono uppercase tracking-wider text-ops-dim">
                  Citizen-Submitted Information ({selected.data_source})
                </div>
                <p className="text-sm text-ops-text leading-relaxed">{selected.description}</p>
                <div className="grid sm:grid-cols-2 gap-2 pt-1.5 text-ops-muted">
                  <div className="flex items-center gap-1.5">
                    <MapPin className="h-3.5 w-3.5 text-blue-400 shrink-0" />
                    <span>{selected.location_address}</span>
                  </div>
                  <div className="font-mono text-[11px]">
                    {selected.lat !== null && selected.lng !== null
                      ? `${selected.lat.toFixed(5)}, ${selected.lng.toFixed(5)} (${selected.location_source})`
                      : "No GPS coordinates provided"}
                  </div>
                  <div className="flex items-center gap-1.5">
                    <Users className="h-3.5 w-3.5 shrink-0" />
                    {selected.people_affected} person(s) affected
                  </div>
                  <div>
                    Reporter: {selected.reporter_name || "Anonymous"}{" "}
                    {selected.reporter_contact ? `(${selected.reporter_contact})` : ""}
                  </div>
                </div>
                {selected.attachments.length > 0 && (
                  <div className="pt-2 flex flex-wrap gap-2">
                    {selected.attachments.map((att) => (
                      <span key={att.id} className="rounded border border-ops-borderStrong bg-ops-panel px-2 py-1 text-[11px] font-mono text-blue-300">
                        Attachment: {att.original_filename} ({Math.round(att.size_bytes / 1024)} KB)
                      </span>
                    ))}
                  </div>
                )}
              </section>

              {/* AI Analysis Section */}
              {selected.ai_analysis && (
                <section className="rounded-lg border border-blue-500/30 bg-blue-500/5 p-3.5 space-y-2.5">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-1.5 font-semibold text-blue-300">
                      <Sparkles className="h-4 w-4" /> AI Triage Recommendation (Advisory Only)
                    </div>
                    <span className="font-mono text-[10px] text-ops-dim">{selected.ai_analysis.model_name}</span>
                  </div>
                  <p className="text-ops-text leading-relaxed">{selected.ai_analysis.ai_summary}</p>
                  <div className="rounded border border-amber-500/25 bg-amber-500/10 px-2.5 py-1.5 text-[11px] text-amber-200">
                    {selected.ai_analysis.disclaimer}
                  </div>
                  {selected.ai_analysis.top_categories && (
                    <div className="flex flex-wrap gap-1.5">
                      {selected.ai_analysis.top_categories.map((tc) => (
                        <span key={tc.category} className="rounded border border-ops-border bg-ops-panel px-2 py-1 font-mono text-[10.5px]">
                          {humanize(tc.category)}: <strong className="text-blue-400">{Math.round(tc.confidence * 100)}%</strong>
                        </span>
                      ))}
                    </div>
                  )}
                  <div className="space-y-1.5 pt-1">
                    <div className="flex justify-between text-[11px] font-semibold">
                      <span className="text-ops-muted">Explainable Priority Breakdown</span>
                      <span className="font-mono text-white tabular-nums">Total: {selected.ai_analysis.priority_score}/100</span>
                    </div>
                    {(selected.ai_analysis.priority_factors || []).map((f) => (
                      <div key={f.factor} className="space-y-0.5">
                        <div className="flex justify-between gap-2 text-[11px]">
                          <span className="text-ops-text">
                            {f.factor} <span className="text-ops-dim">— {f.detail}</span>
                          </span>
                          <span className="font-mono text-ops-muted shrink-0 tabular-nums">{f.points}/{f.max_points}</span>
                        </div>
                        <div className="h-1.5 w-full rounded bg-ops-surface overflow-hidden">
                          <div className="h-full bg-blue-500" style={{ width: `${(f.points / f.max_points) * 100}%` }} />
                        </div>
                      </div>
                    ))}
                  </div>
                </section>
              )}

              {/* Advisory Nearby Satellite Hotspots (never confirms incident) */}
              {nearbyHotspots && nearbyHotspots.matches.length > 0 && (
                <section className="rounded-lg border border-ops-borderStrong bg-ops-surface/50 p-3.5 space-y-2">
                  <div className="flex items-center justify-between gap-2">
                    <div className="flex items-center gap-1.5 font-semibold text-white">
                      <Satellite className="h-4 w-4 text-blue-400" /> Nearby Satellite Hotspots ({nearbyHotspots.radius_km} km)
                    </div>
                    <span className="font-mono text-[10px] text-ops-dim">
                      Live: {nearbyHotspots.live_match_count} &bull; Demo: {nearbyHotspots.demo_match_count}
                    </span>
                  </div>
                  <p className="text-[11px] text-amber-200/90">{nearbyHotspots.disclaimer}</p>
                  <div className="space-y-1.5">
                    {nearbyHotspots.matches.map((m) => (
                      <div key={m.hotspot_id} className="flex flex-wrap items-center justify-between gap-2 rounded border border-ops-border bg-ops-panel px-2.5 py-2 text-[11px]">
                        <div className="min-w-0">
                          <div className="font-medium text-ops-text">{m.label}</div>
                          <div className="text-[10px] text-ops-dim">
                            {m.source_provider} &bull; {m.distance_km} km away
                            {m.time_diff_hours !== null ? ` • Δt ${m.time_diff_hours}h` : ""}
                            {m.confidence !== null ? ` • Conf ${Math.round(m.confidence * 100)}%` : ""}
                          </div>
                        </div>
                        <div className="flex items-center gap-1 shrink-0">
                          {m.is_demo ? (
                            <DemoTag label="DEMO" />
                          ) : (
                            <span className="rounded border border-red-500/40 bg-red-500/15 px-1.5 py-0.5 font-mono text-[9px] font-semibold text-red-300">
                              LIVE
                            </span>
                          )}
                          {m.is_stale && (
                            <span className="rounded border border-amber-500/40 bg-amber-500/10 px-1.5 py-0.5 font-mono text-[9px] text-amber-300">
                              STALE
                            </span>
                          )}
                        </div>
                      </div>
                    ))}
                  </div>
                </section>
              )}

              {/* Human-Approved Rescue Team Assignment */}
              <section className="rounded-lg border border-blue-500/30 bg-ops-surface/40 p-3.5 space-y-2.5">
                <div className="flex items-center gap-1.5 font-semibold text-white">
                  <Truck className="h-4 w-4 text-blue-400" /> Assign Rescue Team (Admin Approval Required)
                </div>
                {selected.assignments.length > 0 && (
                  <div className="space-y-1.5">
                    {selected.assignments.map((a) => (
                      <div key={a.id} className="rounded border border-blue-500/25 bg-blue-500/10 p-2 text-[11px]">
                        <div className="font-semibold text-blue-300">
                          {a.team_code} — {a.team_name} ({humanize(a.assignment_status)})
                        </div>
                        {a.field_notes && <div className="text-ops-muted mt-0.5">Field note: {a.field_notes}</div>}
                      </div>
                    ))}
                  </div>
                )}
                <div className="grid sm:grid-cols-2 gap-2">
                  <select value={assignTeamId} onChange={(e) => setAssignTeamId(e.target.value)} className="ops-select py-2">
                    {teams.map((t) => (
                      <option key={t.id} value={t.id}>
                        {t.code} — {t.name} ({t.availability})
                      </option>
                    ))}
                  </select>
                  <input
                    value={dispatchNotes}
                    onChange={(e) => setDispatchNotes(e.target.value)}
                    placeholder="Dispatch instruction..."
                    className="ops-input text-xs py-1.5"
                  />
                </div>
                <button disabled={busy || !assignTeamId} onClick={handleAssignTeam} className="ops-btn-primary text-xs py-1.5">
                  Approve &amp; Dispatch Team
                </button>
              </section>

              {/* Priority Override & Internal Notes */}
              <section className="rounded-lg border border-ops-border bg-ops-surface/40 p-3.5 space-y-3">
                <div className="text-[10px] font-mono uppercase tracking-wider text-ops-dim">Priority Override &amp; Notes</div>
                <div className="grid sm:grid-cols-3 gap-2">
                  <select value={overridePrio} onChange={(e) => setOverridePrio(e.target.value as PriorityLevel)} className="ops-select py-2">
                    <option value="critical">Critical</option>
                    <option value="high">High</option>
                    <option value="medium">Medium</option>
                    <option value="low">Low</option>
                  </select>
                  <input
                    value={overrideReason}
                    onChange={(e) => setOverrideReason(e.target.value)}
                    placeholder="Reason for priority override..."
                    className="ops-input text-xs py-1.5 sm:col-span-2"
                  />
                </div>
                <button
                  disabled={busy}
                  onClick={() =>
                    updateIncident(
                      { final_priority: overridePrio, priority_override_reason: overrideReason || "Admin judgment" },
                      "Priority overridden & logged"
                    )
                  }
                  className="ops-btn-secondary text-xs py-1.5"
                >
                  Save Priority Override
                </button>

                <div className="pt-2 border-t border-ops-border space-y-2">
                  <label className="block text-[11px] text-ops-muted">Internal Command Notes (hidden from public tracker)</label>
                  <textarea rows={2} value={internalNotes} onChange={(e) => setInternalNotes(e.target.value)} className="ops-input text-xs" />
                  <button
                    disabled={busy}
                    onClick={() => updateIncident({ internal_notes: internalNotes }, "Internal notes saved")}
                    className="ops-btn-secondary text-xs py-1"
                  >
                    Save Notes
                  </button>
                </div>
              </section>

              {/* Status History */}
              <section>
                <div className="text-[10px] font-mono uppercase tracking-wider text-ops-dim mb-2">Audit Lifecycle History</div>
                <div className="space-y-1.5 border-l border-ops-borderStrong pl-3">
                  {selected.status_history.map((h) => (
                    <div key={h.id} className="text-[11px]">
                      <span className="font-semibold text-ops-text">{humanize(h.to_status)}</span>{" "}
                      <span className="font-mono text-ops-dim">({formatDateTime(h.created_at)} • {h.changed_by_role || "system"})</span>
                      {h.reason && <div className="text-ops-muted">{h.reason}</div>}
                    </div>
                  ))}
                </div>
              </section>
            </div>
          </div>
        </div>
      )}
    </CommandShell>
  );
}

export default function IncidentsPage() {
  return (
    <Suspense fallback={<div className="min-h-screen bg-ops-bg" />}>
      <IncidentsContent />
    </Suspense>
  );
}
