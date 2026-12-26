"use client";

import React, { useCallback, useEffect, useState } from "react";
import dynamic from "next/dynamic";
import Link from "next/link";
import { AlertCircle, CheckCircle2, Globe2, RefreshCw, Satellite } from "lucide-react";
import { toast } from "sonner";
import { CommandShell } from "@/components/CommandShell";
import { useAuth } from "@/components/AuthContext";
import { DemoTag, ErrorState, LoadingPanel, PriorityBadge } from "@/components/ui/Badges";
import { apiFetch } from "@/lib/api";
import type {
  CorrelationsSummaryResponse,
  DisasterHotspot,
  Facility,
  FirmsHealth,
  FirmsSyncResponse,
  Incident,
  RescueTeam,
  SatelliteObservation,
  SatelliteProviderStatus,
  Shelter,
} from "@/lib/types";
import { formatDateTime, humanize } from "@/lib/utils";

const CrisisMap = dynamic(() => import("@/components/CrisisMap"), {
  ssr: false,
  loading: () => <div className="h-[380px] lg:h-[calc(100vh-215px)] rounded-lg border border-ops-border bg-ops-panel animate-pulse" />,
});

export default function GeospatialMapPage() {
  const { user } = useAuth();
  const [incidents, setIncidents] = useState<Incident[]>([]);
  const [teams, setTeams] = useState<RescueTeam[]>([]);
  const [shelters, setShelters] = useState<Shelter[]>([]);
  const [observations, setObservations] = useState<SatelliteObservation[]>([]);
  const [hotspots, setHotspots] = useState<DisasterHotspot[]>([]);
  const [facilities, setFacilities] = useState<Facility[]>([]);
  const [providers, setProviders] = useState<SatelliteProviderStatus[]>([]);
  const [firmsHealth, setFirmsHealth] = useState<FirmsHealth | null>(null);
  const [correlations, setCorrelations] = useState<CorrelationsSummaryResponse | null>(null);
  const [syncMessage, setSyncMessage] = useState<{ tone: "ok" | "warn" | "error"; text: string } | null>(null);
  const [syncing, setSyncing] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadLayers = useCallback(async () => {
    setLoading(true);
    try {
      const [inc, tm, sh, sat, prov, corr] = await Promise.all([
        apiFetch<{ incidents: Incident[] }>("/incidents?limit=200"),
        apiFetch<{ teams: RescueTeam[] }>("/teams"),
        apiFetch<{ shelters: Shelter[] }>("/shelters"),
        apiFetch<{
          observations: SatelliteObservation[];
          hotspots: DisasterHotspot[];
          facilities: Facility[];
          firms_health?: FirmsHealth;
        }>("/satellite/layers"),
        apiFetch<{ providers: SatelliteProviderStatus[] }>("/satellite/providers"),
        apiFetch<CorrelationsSummaryResponse>("/satellite/correlations"),
      ]);
      setIncidents(inc.incidents);
      setTeams(tm.teams);
      setShelters(sh.shelters);
      setObservations(sat.observations);
      setHotspots(sat.hotspots);
      setFacilities(sat.facilities);
      setFirmsHealth(sat.firms_health || null);
      setProviders(prov.providers);
      setCorrelations(corr);
      setError(null);
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Map load error";
      setError(msg);
      toast.error(msg);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadLayers();
  }, [loadLayers]);

  const handleSyncFirms = async () => {
    setSyncing(true);
    setSyncMessage(null);
    try {
      const res = await apiFetch<FirmsSyncResponse>("/satellite/live/firms/sync", { method: "POST" });
      if (!res.synced) {
        setSyncMessage({
          tone: res.status === "awaiting_api_key" ? "warn" : "error",
          text: res.reason || `NASA FIRMS sync unavailable (${res.status}). Existing demo data preserved.`,
        });
        toast.warning(res.reason || "Live FIRMS sync unavailable");
      } else {
        setSyncMessage({
          tone: res.is_stale ? "warn" : "ok",
          text: `Synced ${res.fetched_count} FIRMS detections (${res.inserted_count} new, ${res.duplicate_skipped_count} duplicates skipped)${res.is_stale ? ` — Warning: latest detection is ${res.latest_age_hours}h old (stale).` : "."}`,
        });
        toast.success(`FIRMS sync: ${res.inserted_count} new hotspot(s) stored`);
        await loadLayers();
      }
    } catch (err) {
      const msg = err instanceof Error ? err.message : "FIRMS sync request failed";
      setSyncMessage({ tone: "error", text: `${msg}. Existing data preserved.` });
      toast.error(msg);
    } finally {
      setSyncing(false);
    }
  };

  return (
    <CommandShell
      title="Geospatial & Satellite Intelligence"
      subtitle="Multi-layer operations map with explicit acquisition timestamps, provider attribution, and advisory spatial proximity"
      breadcrumbs={[{ label: "Command Centre", href: "/command" }, { label: "Geospatial Map" }]}
      compactHeader
      actions={
        user?.role === "admin" ? (
          <button onClick={handleSyncFirms} disabled={syncing} className="ops-btn-primary text-xs py-1.5 px-3">
            <RefreshCw className={`h-3.5 w-3.5 ${syncing ? "animate-spin" : ""}`} />
            {syncing ? "Syncing FIRMS..." : "Sync Live FIRMS"}
          </button>
        ) : undefined
      }
    >
      {loading ? (
        <LoadingPanel label="Loading geospatial overlays..." />
      ) : error ? (
        <ErrorState message={error} onRetry={loadLayers} />
      ) : (
        <div className="space-y-3">
          {/* FIRMS Live Health & Provenance Status Strip */}
          <div className="rounded-md border border-amber-500/35 bg-amber-500/10 px-3.5 py-2 text-xs text-amber-200 flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-start gap-2 min-w-0">
              <AlertCircle className="h-4 w-4 shrink-0 mt-0.5 text-amber-300" />
              <span>
                <strong>Provenance Notice:</strong> Satellite imagery and hotspots do <strong>not</strong> confirm incidents.{" "}
                {firmsHealth && (
                  <span className="font-mono text-[11px]">
                    Live hotspots: {firmsHealth.live_hotspot_count} &bull; Demo hotspots: {firmsHealth.demo_hotspot_count}
                    {firmsHealth.last_live_sync
                      ? ` • Last live sync: ${formatDateTime(firmsHealth.last_live_sync)}${firmsHealth.is_stale ? " (STALE)" : ""}`
                      : firmsHealth.configured
                      ? " • Ready to sync"
                      : " • NASA_FIRMS_MAP_KEY not set"}
                  </span>
                )}
              </span>
            </div>
            {firmsHealth?.is_stale && (
              <span className="rounded border border-amber-400/50 bg-amber-500/20 px-2 py-0.5 font-mono text-[10px] font-semibold uppercase text-amber-200">
                Stale Observation
              </span>
            )}
          </div>

          {syncMessage && (
            <div
              className={`rounded-md border px-3.5 py-2 text-xs ${
                syncMessage.tone === "ok"
                  ? "border-emerald-500/35 bg-emerald-500/10 text-emerald-300"
                  : syncMessage.tone === "warn"
                  ? "border-amber-500/35 bg-amber-500/10 text-amber-200"
                  : "border-red-500/35 bg-red-500/10 text-red-300"
              }`}
            >
              {syncMessage.text}
            </div>
          )}

          <CrisisMap
            incidents={incidents}
            teams={teams}
            shelters={shelters}
            observations={observations}
            hotspots={hotspots}
            facilities={facilities}
            correlations={correlations?.correlations || []}
            heightClass="h-[380px] lg:h-[calc(100vh-235px)] lg:min-h-[440px] lg:max-h-[640px]"
          />

          {/* Incident-to-Hotspot Spatial Proximity (Advisory Only) */}
          {correlations && (
            <div className="ops-card p-4 space-y-2.5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h2 className="text-[11px] font-semibold uppercase tracking-wider text-ops-muted">
                  Incident–Hotspot Spatial Proximity ({correlations.radius_km} km / {correlations.max_hours}h window)
                </h2>
                <div className="flex items-center gap-2 font-mono text-[10.5px]">
                  <span className="rounded border border-red-500/35 bg-red-500/10 px-2 py-0.5 text-red-300">
                    Live Matches: {correlations.live_match_count}
                  </span>
                  <span className="rounded border border-amber-500/35 bg-amber-500/10 px-2 py-0.5 text-amber-300">
                    Demo Matches: {correlations.demo_match_count}
                  </span>
                </div>
              </div>
              <p className="text-[11px] text-amber-200/90">{correlations.disclaimer}</p>
              {correlations.correlations.length === 0 ? (
                <p className="text-xs text-ops-dim py-2">
                  No active incidents fall within {correlations.radius_km} km of stored satellite hotspots.
                </p>
              ) : (
                <div className="grid gap-2 md:grid-cols-2">
                  {correlations.correlations.map((c) => (
                    <div key={c.incident_id} className="rounded-md border border-ops-border bg-ops-surface/60 p-3 text-xs space-y-1.5">
                      <div className="flex items-center justify-between gap-2">
                        <Link href={`/command/incidents?id=${c.incident_id}`} className="font-mono font-semibold text-blue-400 hover:underline">
                          {c.tracking_code}
                        </Link>
                        <PriorityBadge priority={c.incident_priority} />
                      </div>
                      <div className="text-ops-text truncate">{c.title}</div>
                      <div className="space-y-1 pt-0.5">
                        {c.matches.slice(0, 2).map((m) => (
                          <div key={m.hotspot_id} className="flex flex-wrap items-center justify-between gap-1 rounded border border-ops-border bg-ops-panel px-2 py-1 text-[11px]">
                            <span className="truncate text-ops-muted max-w-[65%]">{m.label}</span>
                            <span className="flex items-center gap-1.5 shrink-0 font-mono text-[10px]">
                              <span className="text-ops-text">{m.distance_km} km</span>
                              {m.is_demo ? (
                                <DemoTag label="DEMO" />
                              ) : (
                                <span className="rounded border border-red-500/40 bg-red-500/15 px-1.5 py-0.5 text-[9px] font-semibold text-red-300">
                                  LIVE
                                </span>
                              )}
                              {m.is_stale && <span className="text-amber-300">STALE</span>}
                            </span>
                          </div>
                        ))}
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}

          <div className="grid gap-3 lg:grid-cols-2">
            <div className="ops-card p-4 space-y-2.5">
              <h2 className="text-[11px] font-semibold uppercase tracking-wider text-ops-muted flex items-center gap-1.5">
                <Satellite className="h-4 w-4 text-blue-400" /> Active Observation Layers &amp; Provenance
              </h2>
              <div className="space-y-2">
                {observations.map((obs) => (
                  <div key={obs.id} className="rounded-md border border-ops-border bg-ops-surface/60 p-3 text-xs space-y-1">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="font-semibold text-white">{obs.region_name}</span>
                      <div className="flex items-center gap-1.5">
                        {obs.is_stale && <span className="rounded border border-amber-500/40 bg-amber-500/10 px-1.5 py-0.5 font-mono text-[9px] text-amber-300">STALE</span>}
                        {obs.is_demo ? (
                          <DemoTag label="DEMO SIMULATED" />
                        ) : (
                          <span className="rounded border border-red-500/40 bg-red-500/15 px-1.5 py-0.5 font-mono text-[9px] font-semibold text-red-300">
                            LIVE AUTO-DETECTED
                          </span>
                        )}
                      </div>
                    </div>
                    <div className="text-ops-muted">{obs.provider} &bull; {obs.mission_or_product}</div>
                    <div className="flex flex-wrap gap-3 font-mono text-[10px] text-ops-dim pt-0.5">
                      <span>Acquired: {formatDateTime(obs.acquisition_date)}</span>
                      <span>Updated: {formatDateTime(obs.last_updated)}</span>
                      <span>Status: {humanize(obs.verification_status)}</span>
                    </div>
                    <div className="text-[11px] text-amber-300/90">{obs.confidence_label}</div>
                  </div>
                ))}
              </div>
            </div>

            <div className="ops-card p-4 space-y-2.5">
              <h2 className="text-[11px] font-semibold uppercase tracking-wider text-ops-muted flex items-center gap-1.5">
                <Globe2 className="h-4 w-4 text-blue-400" /> Satellite Provider Adapters
              </h2>
              <div className="space-y-2">
                {providers.map((p) => (
                  <div key={p.id} className="rounded-md border border-ops-border bg-ops-surface/60 p-3 text-xs space-y-1">
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-semibold text-white">{p.name}</span>
                      <span
                        className={`inline-flex items-center gap-1 rounded border px-2 py-0.5 text-[10px] font-mono leading-none ${
                          p.configured
                            ? "border-emerald-500/35 bg-emerald-500/15 text-emerald-400"
                            : "border-amber-500/35 bg-amber-500/10 text-amber-300"
                        }`}
                      >
                        {p.configured && <CheckCircle2 className="h-3 w-3" />}
                        {humanize(p.status)}
                      </span>
                    </div>
                    <div className="text-ops-muted">{p.notes}</div>
                    <div className="font-mono text-[10px] text-ops-dim break-all">
                      Env: {p.required_env.join(", ")}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          </div>
        </div>
      )}
    </CommandShell>
  );
}
