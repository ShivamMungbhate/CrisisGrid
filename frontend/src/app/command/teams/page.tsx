"use client";

import React, { useCallback, useEffect, useState } from "react";
import { MapPin, Phone, Plus, Truck, Users, X } from "lucide-react";
import { toast } from "sonner";
import { CommandShell } from "@/components/CommandShell";
import {
  DemoTag,
  EmptyState,
  ErrorState,
  LoadingPanel,
  PriorityBadge,
} from "@/components/ui/Badges";
import { apiFetch } from "@/lib/api";
import type { RescueTeam } from "@/lib/types";
import { humanize } from "@/lib/utils";

const ALL_CAPABILITIES = [
  "Flood Rescue",
  "Medical Assistance",
  "Fire Response",
  "Evacuation",
  "Search and Rescue",
  "Relief Distribution",
];

export default function RescueTeamsAdminPage() {
  const [teams, setTeams] = useState<RescueTeam[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [modalOpen, setModalOpen] = useState(false);

  const [code, setCode] = useState("");
  const [name, setName] = useState("");
  const [leaderName, setLeaderName] = useState("");
  const [phone, setPhone] = useState("");
  const [memberCount, setMemberCount] = useState(8);
  const [locationLabel, setLocationLabel] = useState("");
  const [capabilities, setCapabilities] = useState<string[]>(["Flood Rescue"]);
  const [saving, setSaving] = useState(false);

  const loadTeams = useCallback(async () => {
    try {
      const res = await apiFetch<{ teams: RescueTeam[] }>("/teams");
      setTeams(res.teams);
      setError(null);
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Failed to load rescue teams";
      setError(msg);
      toast.error(msg);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadTeams();
  }, [loadTeams]);

  const toggleCapability = (cap: string) => {
    setCapabilities((prev) =>
      prev.includes(cap) ? prev.filter((c) => c !== cap) : [...prev, cap]
    );
  };

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    try {
      await apiFetch("/teams", {
        method: "POST",
        body: JSON.stringify({
          code,
          name,
          leader_name: leaderName,
          contact_phone: phone,
          member_count: memberCount,
          location_label: locationLabel || undefined,
          capabilities,
          availability: "available",
        }),
      });
      toast.success(`Registered rescue team ${code.toUpperCase()}`);
      setModalOpen(false);
      setCode("");
      setName("");
      setLeaderName("");
      setPhone("");
      setLocationLabel("");
      await loadTeams();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Failed to register team");
    } finally {
      setSaving(false);
    }
  };

  const updateAvailability = async (teamId: string, availability: RescueTeam["availability"]) => {
    try {
      await apiFetch(`/teams/${teamId}`, {
        method: "PATCH",
        body: JSON.stringify({ availability }),
      });
      toast.success(`Availability updated to ${availability}`);
      loadTeams();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Update failed");
    }
  };

  return (
    <CommandShell
      title="Rescue Team Management"
      subtitle="Register emergency response units, capabilities, availability, and active human-approved assignments"
      breadcrumbs={[{ label: "Command Centre", href: "/command" }, { label: "Rescue Teams" }]}
      allowedRoles={["admin"]}
      actions={
        <button onClick={() => setModalOpen(true)} className="ops-btn-primary text-xs py-1.5 px-3">
          <Plus className="h-3.5 w-3.5" /> Register Team
        </button>
      }
    >
      {loading ? (
        <LoadingPanel label="Loading rescue units..." />
      ) : error ? (
        <ErrorState message={error} onRetry={loadTeams} />
      ) : teams.length === 0 ? (
        <EmptyState
          icon={<Truck className="h-5 w-5" />}
          title="No rescue teams registered"
          description="Register response units to assign them to verified incidents."
          action={<button onClick={() => setModalOpen(true)} className="ops-btn-primary text-xs">Register Team</button>}
        />
      ) : (
        <div className="grid gap-3.5 md:grid-cols-2 xl:grid-cols-3">
          {teams.map((t) => (
            <div key={t.id} className="ops-card p-4 flex flex-col justify-between space-y-3.5">
              <div className="space-y-3">
                <div className="flex items-start justify-between gap-2">
                  <div className="min-w-0">
                    <div className="flex items-center gap-1.5">
                      <span className="font-mono text-xs font-bold text-blue-400">{t.code}</span>
                      {t.is_demo && <DemoTag label="DEMO" />}
                    </div>
                    <h2 className="mt-0.5 text-sm font-semibold text-white truncate">{t.name}</h2>
                  </div>
                  <select
                    value={t.availability}
                    onChange={(e) => updateAvailability(t.id, e.target.value as RescueTeam["availability"])}
                    className="ops-select py-1 text-[11px] font-medium shrink-0"
                  >
                    <option value="available">Available</option>
                    <option value="deployed">Deployed</option>
                    <option value="standby">Standby</option>
                    <option value="offline">Offline</option>
                  </select>
                </div>

                <div className="space-y-1 text-xs text-ops-muted">
                  <div className="flex items-center gap-1.5">
                    <Users className="h-3.5 w-3.5 text-ops-dim shrink-0" />
                    <span className="truncate">Leader: <span className="text-ops-text">{t.leader_name}</span> ({t.member_count})</span>
                  </div>
                  <div className="flex items-center gap-1.5">
                    <Phone className="h-3.5 w-3.5 text-ops-dim shrink-0" /> {t.contact_phone}
                  </div>
                  <div className="flex items-center gap-1.5">
                    <MapPin className="h-3.5 w-3.5 text-ops-dim shrink-0" />
                    <span className="truncate">{t.location_label || "Location unset"}</span>
                  </div>
                </div>

                <div className="flex flex-wrap gap-1.5">
                  {t.capabilities.map((cap) => (
                    <span key={cap} className="rounded border border-blue-500/30 bg-blue-500/10 px-2 py-0.5 text-[10px] font-medium text-blue-300">
                      {cap}
                    </span>
                  ))}
                </div>
              </div>

              <div className="border-t border-ops-border pt-2.5">
                <div className="text-[10px] font-mono uppercase tracking-wider text-ops-dim mb-1.5">
                  Active Assignments ({t.active_assignments.length})
                </div>
                {t.active_assignments.length === 0 ? (
                  <div className="text-xs text-ops-dim italic">No active dispatch</div>
                ) : (
                  <div className="space-y-1.5">
                    {t.active_assignments.map((a) => (
                      <div key={a.id} className="rounded border border-ops-border bg-ops-surface px-2.5 py-1.5 text-[11px]">
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-mono text-blue-400 font-semibold">{a.tracking_code}</span>
                          <PriorityBadge priority={a.final_priority} />
                        </div>
                        <div className="text-ops-text truncate mt-0.5">{a.title}</div>
                        <div className="text-[10px] text-ops-dim">Status: {humanize(a.assignment_status)}</div>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </div>
          ))}
        </div>
      )}

      {modalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
          <div className="fixed inset-0 bg-black/75" onClick={() => setModalOpen(false)} />
          <form onSubmit={handleCreate} className="relative z-10 w-full max-w-lg ops-card p-5 space-y-4 border-ops-borderStrong">
            <div className="flex items-center justify-between border-b border-ops-border pb-3">
              <h3 className="text-sm font-semibold text-white flex items-center gap-2">
                <Truck className="h-4 w-4 text-blue-400" /> Register New Rescue Team
              </h3>
              <button type="button" onClick={() => setModalOpen(false)} className="text-ops-muted p-1" aria-label="Close">
                <X className="h-4 w-4" />
              </button>
            </div>
            <div className="grid sm:grid-cols-2 gap-3 text-xs">
              <div>
                <label className="block text-ops-muted mb-1">Unit Code *</label>
                <input required value={code} onChange={(e) => setCode(e.target.value)} placeholder="e.g., NDRF-F6" className="ops-input font-mono uppercase" />
              </div>
              <div>
                <label className="block text-ops-muted mb-1">Team Size *</label>
                <input type="number" min={1} max={200} value={memberCount} onChange={(e) => setMemberCount(Number(e.target.value))} className="ops-input font-mono" />
              </div>
              <div className="sm:col-span-2">
                <label className="block text-ops-muted mb-1">Team Name *</label>
                <input required value={name} onChange={(e) => setName(e.target.value)} placeholder="e.g., Foxtrot Swift-Water Unit" className="ops-input" />
              </div>
              <div>
                <label className="block text-ops-muted mb-1">Team Leader *</label>
                <input required value={leaderName} onChange={(e) => setLeaderName(e.target.value)} className="ops-input" />
              </div>
              <div>
                <label className="block text-ops-muted mb-1">Contact Phone *</label>
                <input required value={phone} onChange={(e) => setPhone(e.target.value)} className="ops-input" />
              </div>
              <div className="sm:col-span-2">
                <label className="block text-ops-muted mb-1">Staging Location Label</label>
                <input value={locationLabel} onChange={(e) => setLocationLabel(e.target.value)} placeholder="e.g., Guwahati River Station" className="ops-input" />
              </div>
            </div>
            <div>
              <label className="block text-xs text-ops-muted mb-1.5">Capabilities</label>
              <div className="flex flex-wrap gap-1.5">
                {ALL_CAPABILITIES.map((cap) => (
                  <button
                    key={cap}
                    type="button"
                    onClick={() => toggleCapability(cap)}
                    className={`rounded border px-2.5 py-1.5 text-[11px] transition ${
                      capabilities.includes(cap)
                        ? "border-blue-500 bg-blue-600/20 text-white"
                        : "border-ops-borderStrong bg-ops-surface text-ops-muted"
                    }`}
                  >
                    {cap}
                  </button>
                ))}
              </div>
            </div>
            <div className="flex justify-end gap-2 pt-2">
              <button type="button" onClick={() => setModalOpen(false)} className="ops-btn-secondary text-xs">Cancel</button>
              <button type="submit" disabled={saving} className="ops-btn-primary text-xs">
                {saving ? "Registering..." : "Create Rescue Team"}
              </button>
            </div>
          </form>
        </div>
      )}
    </CommandShell>
  );
}
