"use client";

import React, { useCallback, useEffect, useState } from "react";
import { CheckCircle2, Crosshair, MapPin, Radio, Users } from "lucide-react";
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
import type { RescueTeam } from "@/lib/types";
import { formatDateTime, humanize } from "@/lib/utils";

interface FieldAssignment {
  id: string;
  incident_id: string;
  team_code: string;
  team_name: string;
  assignment_status: string;
  dispatch_notes: string | null;
  field_notes: string | null;
  assigned_at: string;
  tracking_code: string;
  title: string;
  description: string;
  final_priority: string | null;
  incident_status: string;
  location_address: string;
  lat: number | null;
  lng: number | null;
  people_affected: number;
  anyone_trapped: boolean;
  medical_required: boolean;
  food_water_required: boolean;
  resolution_notes: string | null;
  is_demo: boolean;
}

export default function RescueFieldPortalPage() {
  const [team, setTeam] = useState<RescueTeam | null>(null);
  const [assignments, setAssignments] = useState<FieldAssignment[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [noteDrafts, setNoteDrafts] = useState<Record<string, string>>({});
  const [busyId, setBusyId] = useState<string | null>(null);

  const loadAssignments = useCallback(async () => {
    try {
      const res = await apiFetch<{ team: RescueTeam | null; assignments: FieldAssignment[] }>("/rescue/my-assignments");
      setTeam(res.team);
      setAssignments(res.assignments);
      setError(null);
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Failed to load assignments";
      setError(msg);
      toast.error(msg);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadAssignments();
  }, [loadAssignments]);

  const sendUpdate = async (assignmentId: string, nextStatus: string, useGps = false) => {
    setBusyId(assignmentId);
    const notes = noteDrafts[assignmentId]?.trim() || undefined;
    const execute = async (lat?: number, lng?: number) => {
      try {
        await apiFetch(`/assignments/${assignmentId}`, {
          method: "PATCH",
          body: JSON.stringify({
            assignment_status: nextStatus,
            field_notes: notes,
            resolution_notes: nextStatus === "completed" ? notes || "Resolved by rescue unit" : undefined,
            current_lat: lat,
            current_lng: lng,
          }),
        });
        toast.success(`Assignment updated to ${humanize(nextStatus)}`);
        setNoteDrafts((p) => ({ ...p, [assignmentId]: "" }));
        await loadAssignments();
      } catch (err) {
        toast.error(err instanceof Error ? err.message : "Update failed");
      } finally {
        setBusyId(null);
      }
    };

    if (useGps && navigator.geolocation) {
      navigator.geolocation.getCurrentPosition(
        (pos) => execute(Number(pos.coords.latitude.toFixed(6)), Number(pos.coords.longitude.toFixed(6))),
        () => {
          toast.error("Browser GPS unavailable; submitting note without coordinates.");
          execute();
        },
        { timeout: 8000 }
      );
    } else {
      await execute();
    }
  };

  return (
    <CommandShell
      title="Field Operations"
      subtitle="Assigned rescue missions, active progress updates, and field resolution notes"
      breadcrumbs={[{ label: "CrisisGrid", href: "/" }, { label: "Field Operations" }]}
      allowedRoles={["admin", "rescue_member"]}
    >
      {loading ? (
        <LoadingPanel label="Loading assigned missions..." />
      ) : error ? (
        <ErrorState message={error} onRetry={loadAssignments} />
      ) : (
        <div className="space-y-4">
          {team && (
            <div className="ops-card p-4 flex flex-wrap items-center justify-between gap-3 border-blue-500/30 bg-blue-500/5">
              <div>
                <div className="font-mono text-xs text-blue-400 font-bold">{team.code}</div>
                <div className="text-base font-semibold text-white">{team.name}</div>
                <div className="text-xs text-ops-muted">
                  Station: {team.location_label || "Unset"} &bull; Source: {humanize(team.location_source)}
                </div>
              </div>
              <div className="text-[11px] text-ops-muted max-w-xs sm:text-right">
                GPS coordinates are sent <strong>only when you tap</strong> the On Site GPS button while this page is open (no background tracking).
              </div>
            </div>
          )}

          {assignments.length === 0 ? (
            <EmptyState
              icon={<Radio className="h-5 w-5" />}
              title="No incidents currently assigned"
              description="Human administrators must verify and approve dispatches before missions appear here."
            />
          ) : (
            <div className="space-y-3.5">
              {assignments.map((a) => (
                <div key={a.id} className="ops-card p-4 sm:p-5 space-y-3.5">
                  <div className="flex flex-wrap items-start justify-between gap-3 border-b border-ops-border pb-3">
                    <div className="min-w-0">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <span className="font-mono text-sm font-bold text-blue-400">{a.tracking_code}</span>
                        <PriorityBadge priority={a.final_priority} />
                        <StatusBadge status={a.incident_status} />
                        {a.is_demo && <DemoTag label="DEMO" />}
                      </div>
                      <h2 className="mt-1.5 text-sm sm:text-base font-semibold text-white">{a.title}</h2>
                      <div className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-ops-muted">
                        <span className="flex items-center gap-1">
                          <MapPin className="h-3.5 w-3.5 text-blue-400 shrink-0" /> {a.location_address}
                        </span>
                        {a.lat !== null && a.lng !== null && (
                          <span className="font-mono text-[11px] text-ops-dim">
                            {a.lat.toFixed(4)}, {a.lng.toFixed(4)}
                          </span>
                        )}
                        <span className="flex items-center gap-1">
                          <Users className="h-3.5 w-3.5 shrink-0" /> {a.people_affected} affected
                        </span>
                      </div>
                    </div>
                    <div className="sm:text-right text-xs shrink-0">
                      <div className="font-mono text-[11px] text-ops-dim">Unit: {a.team_code}</div>
                      <div className="font-semibold text-blue-300">{humanize(a.assignment_status)}</div>
                      <div className="text-[10px] font-mono text-ops-dim">{formatDateTime(a.assigned_at)}</div>
                    </div>
                  </div>

                  <p className="text-xs text-ops-text leading-relaxed">{a.description}</p>

                  {a.dispatch_notes && (
                    <div className="rounded border border-blue-500/30 bg-blue-500/10 px-3 py-2 text-xs text-blue-200">
                      <strong>Command Dispatch Note:</strong> {a.dispatch_notes}
                    </div>
                  )}

                  {a.field_notes && (
                    <div className="rounded border border-ops-border bg-ops-surface px-3 py-2 text-xs text-ops-muted">
                      <strong>Latest Field Note:</strong> {a.field_notes}
                    </div>
                  )}

                  {a.assignment_status !== "completed" && a.assignment_status !== "cancelled" ? (
                    <div className="space-y-2.5 pt-1">
                      <textarea
                        rows={2}
                        value={noteDrafts[a.id] ?? ""}
                        onChange={(e) => setNoteDrafts((prev) => ({ ...prev, [a.id]: e.target.value }))}
                        placeholder="Add field status update, access hazards, or resolution summary..."
                        className="ops-input text-xs"
                      />
                      <div className="flex flex-col sm:flex-row flex-wrap gap-2">
                        <button disabled={busyId === a.id} onClick={() => sendUpdate(a.id, "en_route")} className="ops-btn-secondary min-h-[42px] sm:min-h-[36px] text-xs">
                          Mark En Route
                        </button>
                        <button disabled={busyId === a.id} onClick={() => sendUpdate(a.id, "on_site", true)} className="ops-btn-primary min-h-[42px] sm:min-h-[36px] text-xs">
                          <Crosshair className="h-3.5 w-3.5" /> On Site (Share Active GPS)
                        </button>
                        <button disabled={busyId === a.id} onClick={() => sendUpdate(a.id, "completed")} className="ops-btn-secondary min-h-[42px] sm:min-h-[36px] text-xs text-emerald-400 border-emerald-500/40">
                          <CheckCircle2 className="h-3.5 w-3.5" /> Mark Resolved
                        </button>
                      </div>
                    </div>
                  ) : (
                    <div className="flex items-center gap-1.5 text-xs text-emerald-400 font-medium">
                      <CheckCircle2 className="h-4 w-4 shrink-0" />
                      <span>Mission completed {a.resolution_notes ? `— ${a.resolution_notes}` : ""}</span>
                    </div>
                  )}
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </CommandShell>
  );
}
