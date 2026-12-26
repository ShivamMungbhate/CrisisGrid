"use client";

import React, { Suspense, useCallback, useEffect, useState } from "react";
import { useSearchParams } from "next/navigation";
import {
  AlertTriangle,
  CheckCircle2,
  Copy,
  MapPin,
  Sparkles,
  Truck,
  Users,
  X,
  XCircle,
} from "lucide-react";
import { toast } from "sonner";
import { CommandShell } from "@/components/CommandShell";
import { DemoTag, EmptyState, LoadingPanel, PriorityBadge, StatusBadge } from "@/components/ui/Badges";
import { apiFetch, getStoredToken } from "@/lib/api";
import type { Incident, PriorityLevel, RescueTeam } from "@/lib/types";
import { DISASTER_CATEGORIES, LIFECYCLE_STATUSES, formatDateTime, humanize } from "@/lib/utils";

function IncidentsContent() {
  const params = useSearchParams();
  const [incidents, setIncidents] = useState<Incident[]>([]);
  const [teams, setTeams] = useState<RescueTeam[]>([]);
  const [loading, setLoading] = useState(true);
  const [selected, setSelected] = useState<Incident | null>(null);

  const [statusFilter, setStatusFilter] = useState("all");
  const [priorityFilter, setPriorityFilter] = useState("all");
  const [categoryFilter, setCategoryFilter] = useState("all");
  const [onlyDuplicates, setOnlyDuplicates] = useState(false);
  const [search, setSearch] = useState(params.get("search") || "");

  // Action states inside drawer
  const [overridePrio, setOverridePrio] = useState<PriorityLevel>("high");
  const [overrideReason, setOverrideReason] = useState("");
  const [internalNotes, setInternalNotes] = useState("");
  const [assignTeamId, setAssignTeamId] = useState("");
  const [dispatchNotes, setDispatchNotes] = useState("");
  const [busy, setBusy] = useState(false);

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
      if (selected) {
        const refreshed = incRes.incidents.find((i) => i.id === selected.id);
        if (refreshed) setSelected(refreshed);
      } else if (params.get("id")) {
        const match = incRes.incidents.find((i) => i.id === params.get("id"));
        if (match) openIncident(match);
      }
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Failed to load incidents");
    } finally {
      setLoading(false);
    }
  }, [statusFilter, priorityFilter, categoryFilter, onlyDuplicates, search]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const openIncident = (inc: Incident) => {
    setSelected(inc);
    setOverridePrio(inc.final_priority || "medium");
    setOverrideReason(inc.priority_override_reason || "");
    setInternalNotes(inc.internal_notes || "");
    const avail = teams.find((t) => t.availability === "available");
    setAssignTeamId(avail?.id || teams[0]?.id || "");
    setDispatchNotes("");
  };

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
        body: JSON.stringify({ team_id: assignTeamId, dispatch_notes: dispatchNotes || "Administrator-approved dispatch" }),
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

  const authImageUrl = (url: string) => {
    const token = getStoredToken();
    return token ? `${url}` : url;
  };

  return (
    <CommandShell
      title="Incident Queue & AI Triage"
      subtitle="Verify incoming citizen reports, inspect explainable AI recommendations, review duplicate flags, and approve rescue dispatch"
      breadcrumbs={[{ label: "Command Centre", href: "/command" }, { label: "Incident Queue" }]}
      allowedRoles={["admin"]}
    >
      {/* Filters Bar */}
      <div className="ops-card p-3 mb-4 flex flex-wrap items-center gap-2.5">
        <input
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          placeholder="Search tracking ID, title, address..."
          className="ops-input w-full sm:w-64 text-xs py-1.5"
        />
        <select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)} className="ops-input w-auto text-xs py-1.5">
          <option value="all">All Statuses</option>
          {LIFECYCLE_STATUSES.map((s) => (
            <option key={s} value={s}>{humanize(s)}</option>
          ))}
        </select>
        <select value={priorityFilter} onChange={(e) => setPriorityFilter(e.target.value)} className="ops-input w-auto text-xs py-1.5">
          <option value="all">All Priorities</option>
          <option value="critical">Critical</option>
          <option value="high">High</option>
          <option value="medium">Medium</option>
          <option value="low">Low</option>
        </select>
        <select value={categoryFilter} onChange={(e) => setCategoryFilter(e.target.value)} className="ops-input w-auto text-xs py-1.5">
          <option value="all">All Categories</option>
          {DISASTER_CATEGORIES.map((c) => (
            <option key={c.value} value={c.value}>{c.label}</option>
          ))}
        </select>
        <label className="inline-flex items-center gap-1.5 text-xs text-purple-300 cursor-pointer px-2">
          <input type="checkbox" checked={onlyDuplicates} onChange={(e) => setOnlyDuplicates(e.target.checked)} className="accent-purple-500" />
          Duplicates flagged only
        </label>
      </div>

      {loading ? (
        <LoadingPanel />
      ) : incidents.length === 0 ? (
        <EmptyState
          icon={<AlertTriangle className="h-5 w-5" />}
          title="No matching incidents"
          description="Try broadening your status, priority, or search filters."
        />
      ) : (
        <div className="ops-card overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-ops-border bg-ops-surface/80 text-[11px] uppercase tracking-wider text-ops-dim">
                <tr>
                  <th className="px-4 py-3">ID</th>
                  <th className="px-4 py-3">Incident &amp; Location</th>
                  <th className="px-4 py-3">AI Category</th>
                  <th className="px-4 py-3">Priority / Score</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3">Flags</th>
                  <th className="px-4 py-3">Submitted</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-ops-border">
                {incidents.map((inc) => {
                  const dups = inc.ai_analysis?.potential_duplicates || [];
                  return (
                    <tr
                      key={inc.id}
                      onClick={() => openIncident(inc)}
                      className="cursor-pointer hover:bg-ops-surface/60 transition"
                    >
                      <td className="px-4 py-3 font-mono font-semibold text-blue-400 whitespace-nowrap">
                        <div>{inc.tracking_code}</div>
                        {inc.is_demo && <DemoTag label="DEMO" className="mt-1" />}
                      </td>
                      <td className="px-4 py-3 max-w-xs">
                        <div className="font-medium text-ops-text line-clamp-1">{inc.title}</div>
                        <div className="text-[11px] text-ops-muted line-clamp-1">{inc.location_address}</div>
                      </td>
                      <td className="px-4 py-3 whitespace-nowrap">
                        <div className="text-ops-text">{humanize(inc.ai_analysis?.predicted_category || inc.reported_category)}</div>
                        {inc.ai_analysis?.category_confidence !== undefined && (
                          <div className="text-[10px] font-mono text-ops-dim">
                            {Math.round(inc.ai_analysis.category_confidence * 100)}% conf.
                          </div>
                        )}
                      </td>
                      <td className="px-4 py-3 whitespace-nowrap">
                        <PriorityBadge priority={inc.final_priority} />
                        <div className="mt-0.5 font-mono text-[10px] text-ops-dim">
                          {inc.ai_analysis?.priority_score ?? "—"}/100
                          {inc.priority_overridden && " (override)"}
                        </div>
                      </td>
                      <td className="px-4 py-3 whitespace-nowrap">
                        <StatusBadge status={inc.status} />
                      </td>
                      <td className="px-4 py-3 whitespace-nowrap">
                        <div className="flex flex-wrap gap-1">
                          {inc.anyone_trapped && <span className="rounded bg-red-500/20 px-1.5 py-0.5 text-[10px] text-red-300">Trapped</span>}
                          {inc.medical_required && <span className="rounded bg-orange-500/20 px-1.5 py-0.5 text-[10px] text-orange-300">Medical</span>}
                          {dups.length > 0 && <span className="rounded bg-purple-500/20 px-1.5 py-0.5 text-[10px] text-purple-300">{dups.length} Dup</span>}
                        </div>
                      </td>
                      <td className="px-4 py-3 font-mono text-[11px] text-ops-muted whitespace-nowrap">
                        {formatDateTime(inc.submitted_at)}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Incident Detail Dossier Drawer */}
      {selected && (
        <div className="fixed inset-0 z-50 flex justify-end">
          <div className="fixed inset-0 bg-black/65" onClick={() => setSelected(null)} />
          <div className="relative z-10 flex h-full w-full max-w-2xl flex-col border-l border-ops-borderStrong bg-ops-panel shadow-2xl">
            <div className="flex items-start justify-between border-b border-ops-border px-5 py-4">
              <div>
                <div className="flex items-center gap-2">
                  <span className="font-mono text-sm font-bold text-blue-400">{selected.tracking_code}</span>
                  <PriorityBadge priority={selected.final_priority} />
                  <StatusBadge status={selected.status} />
                  {selected.is_demo && <DemoTag />}
                </div>
                <h2 className="mt-1 text-base font-semibold text-white">{selected.title}</h2>
              </div>
              <button onClick={() => setSelected(null)} className="rounded p-1 text-ops-muted hover:bg-ops-surface hover:text-white">
                <X className="h-5 w-5" />
              </button>
            </div>

            <div className="flex-1 overflow-y-auto p-5 space-y-5 text-xs">
              {/* Citizen Submitted Section */}
              <section className="rounded-lg border border-ops-border bg-ops-surface/50 p-4 space-y-2.5">
                <div className="text-[10px] font-mono uppercase tracking-wider text-ops-dim">
                  Citizen-Submitted Information ({selected.data_source})
                </div>
                <p className="text-sm text-ops-text leading-relaxed">{selected.description}</p>
                <div className="grid sm:grid-cols-2 gap-2 pt-2 text-ops-muted">
                  <div className="flex items-center gap-1.5">
                    <MapPin className="h-3.5 w-3.5 text-blue-400 shrink-0" />
                    <span>{selected.location_address}</span>
                  </div>
                  <div className="font-mono">
                    {selected.lat !== null && selected.lng !== null
                      ? `${selected.lat.toFixed(5)}, ${selected.lng.toFixed(5)} (${selected.location_source})`
                      : "No GPS coordinates provided"}
                  </div>
                  <div className="flex items-center gap-1.5">
                    <Users className="h-3.5 w-3.5 shrink-0" />
                    {selected.people_affected} person(s) affected
                  </div>
                  <div>
                    Reporter: {selected.reporter_name || "Anonymous"} {selected.reporter_contact ? `(${selected.reporter_contact})` : ""}
                  </div>
                </div>
                {selected.attachments.length > 0 && (
                  <div className="pt-2 flex flex-wrap gap-2">
                    {selected.attachments.map((att) => (
                      <span key={att.id} className="rounded border border-ops-borderStrong bg-ops-panel px-2 py-1 text-[11px] font-mono text-blue-300">
                        📎 {att.original_filename} ({Math.round(att.size_bytes / 1024)} KB) — stored via {authImageUrl(att.url)}
                      </span>
                    ))}
                  </div>
                )}
              </section>

              {/* AI Analysis Section (strictly separated) */}
              {selected.ai_analysis && (
                <section className="rounded-lg border border-blue-500/30 bg-blue-500/5 p-4 space-y-3">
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

                  {/* Top Categories */}
                  {selected.ai_analysis.top_categories && (
                    <div className="flex flex-wrap gap-2">
                      {selected.ai_analysis.top_categories.map((tc) => (
                        <span key={tc.category} className="rounded border border-ops-border bg-ops-panel px-2 py-1 font-mono text-[11px]">
                          {humanize(tc.category)}: <strong className="text-blue-400">{Math.round(tc.confidence * 100)}%</strong>
                        </span>
                      ))}
                    </div>
                  )}

                  {/* Explainable Priority Factors */}
                  <div className="space-y-1.5 pt-1">
                    <div className="flex justify-between text-[11px] font-semibold">
                      <span className="text-ops-muted">Explainable Priority Breakdown</span>
                      <span className="font-mono text-white">Total: {selected.ai_analysis.priority_score}/100</span>
                    </div>
                    {(selected.ai_analysis.priority_factors || []).map((f) => (
                      <div key={f.factor} className="space-y-0.5">
                        <div className="flex justify-between text-[11px]">
                          <span className="text-ops-text">{f.factor} <span className="text-ops-dim">— {f.detail}</span></span>
                          <span className="font-mono text-ops-muted shrink-0">{f.points}/{f.max_points}</span>
                        </div>
                        <div className="h-1.5 w-full rounded bg-ops-surface overflow-hidden">
                          <div className="h-full bg-blue-500" style={{ width: `${(f.points / f.max_points) * 100}%` }} />
                        </div>
                      </div>
                    ))}
                  </div>
                </section>
              )}

              {/* Duplicate Candidates */}
              {selected.ai_analysis?.potential_duplicates && selected.ai_analysis.potential_duplicates.length > 0 && (
                <section className="rounded-lg border border-purple-500/35 bg-purple-500/10 p-4 space-y-2">
                  <div className="flex items-center gap-1.5 font-semibold text-purple-300">
                    <Copy className="h-4 w-4" /> Potential Duplicate Reports Detected (Human Review Required)
                  </div>
                  <p className="text-[11px] text-ops-muted">Engine: {selected.ai_analysis.similarity_engine}. No reports were auto-deleted.</p>
                  <div className="space-y-2">
                    {selected.ai_analysis.potential_duplicates.map((dup) => (
                      <div key={dup.incident_id} className="flex flex-wrap items-center justify-between gap-2 rounded border border-purple-500/30 bg-ops-panel p-2.5">
                        <div>
                          <div className="font-mono text-purple-300 font-semibold">{dup.tracking_code} — Match {Math.round(dup.combined_score * 100)}%</div>
                          <div className="text-ops-text">{dup.title}</div>
                          <div className="text-[10px] font-mono text-ops-dim">
                            Text: {dup.text_similarity} • Dist: {dup.distance_km ?? "n/a"} km • Time diff: {dup.time_diff_hours ?? "n/a"}h
                          </div>
                        </div>
                        <button
                          disabled={busy}
                          onClick={() => updateIncident({ status: "duplicate", duplicate_of_incident_id: dup.incident_id, reason: `Verified duplicate of ${dup.tracking_code}` }, "Marked as duplicate")}
                          className="ops-btn-secondary text-[11px] py-1 px-2.5"
                        >
                          Mark Duplicate
                        </button>
                      </div>
                    ))}
                  </div>
                </section>
              )}

              {/* Human Verification & Priority Override */}
              <section className="rounded-lg border border-ops-border bg-ops-surface/40 p-4 space-y-3">
                <div className="text-[10px] font-mono uppercase tracking-wider text-ops-dim">Human Verification &amp; Decisions</div>
                <div className="flex flex-wrap gap-2">
                  <button
                    disabled={busy}
                    onClick={() => updateIncident({ status: "verified", reason: "Verified by administrator" }, "Incident verified")}
                    className="ops-btn-primary text-xs py-1.5"
                  >
                    <CheckCircle2 className="h-3.5 w-3.5" /> Verify Incident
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

                <div className="grid sm:grid-cols-3 gap-2 pt-2 border-t border-ops-border">
                  <select value={overridePrio} onChange={(e) => setOverridePrio(e.target.value as PriorityLevel)} className="ops-input text-xs py-1.5">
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
                  onClick={() => updateIncident({ final_priority: overridePrio, priority_override_reason: overrideReason || "Admin judgment" }, "Priority overridden & logged")}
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

              {/* Human-Approved Rescue Team Assignment */}
              <section className="rounded-lg border border-blue-500/30 bg-ops-surface/40 p-4 space-y-3">
                <div className="flex items-center gap-1.5 font-semibold text-white">
                  <Truck className="h-4 w-4 text-blue-400" /> Assign Rescue Team (Admin Approval Required)
                </div>
                {selected.assignments.length > 0 && (
                  <div className="space-y-1.5">
                    {selected.assignments.map((a) => (
                      <div key={a.id} className="rounded border border-blue-500/25 bg-blue-500/10 p-2 text-[11px]">
                        <div className="font-semibold text-blue-300">{a.team_code} — {a.team_name} ({humanize(a.assignment_status)})</div>
                        {a.field_notes && <div className="text-ops-muted mt-0.5">Field note: {a.field_notes}</div>}
                      </div>
                    ))}
                  </div>
                )}
                <div className="grid sm:grid-cols-2 gap-2">
                  <select value={assignTeamId} onChange={(e) => setAssignTeamId(e.target.value)} className="ops-input text-xs py-1.5">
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
