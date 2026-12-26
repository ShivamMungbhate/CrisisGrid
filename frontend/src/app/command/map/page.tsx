"use client";

import React, { useCallback, useEffect, useState } from "react";
import dynamic from "next/dynamic";
import { AlertCircle, CheckCircle2, Globe2, Satellite } from "lucide-react";
import { toast } from "sonner";
import { CommandShell } from "@/components/CommandShell";
import { DemoTag, ErrorState, LoadingPanel } from "@/components/ui/Badges";
import { apiFetch } from "@/lib/api";
import type {
  DisasterHotspot,
  Facility,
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
  const [incidents, setIncidents] = useState<Incident[]>([]);
  const [teams, setTeams] = useState<RescueTeam[]>([]);
  const [shelters, setShelters] = useState<Shelter[]>([]);
  const [observations, setObservations] = useState<SatelliteObservation[]>([]);
  const [hotspots, setHotspots] = useState<DisasterHotspot[]>([]);
  const [facilities, setFacilities] = useState<Facility[]>([]);
  const [providers, setProviders] = useState<SatelliteProviderStatus[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadLayers = useCallback(async () => {
    setLoading(true);
    try {
      const [inc, tm, sh, sat, prov] = await Promise.all([
        apiFetch<{ incidents: Incident[] }>("/incidents?limit=200"),
        apiFetch<{ teams: RescueTeam[] }>("/teams"),
        apiFetch<{ shelters: Shelter[] }>("/shelters"),
        apiFetch<{ observations: SatelliteObservation[]; hotspots: DisasterHotspot[]; facilities: Facility[] }>("/satellite/layers"),
        apiFetch<{ providers: SatelliteProviderStatus[] }>("/satellite/providers"),
      ]);
      setIncidents(inc.incidents);
      setTeams(tm.teams);
      setShelters(sh.shelters);
      setObservations(sat.observations);
      setHotspots(sat.hotspots);
      setFacilities(sat.facilities);
      setProviders(prov.providers);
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

  return (
    <CommandShell
      title="Geospatial & Satellite Intelligence"
      subtitle="Multi-layer operations map with explicit acquisition timestamps, provider attribution, and verification status"
      breadcrumbs={[{ label: "Command Centre", href: "/command" }, { label: "Geospatial Map" }]}
      compactHeader
    >
      {loading ? (
        <LoadingPanel label="Loading geospatial overlays..." />
      ) : error ? (
        <ErrorState message={error} onRetry={loadLayers} />
      ) : (
        <div className="space-y-3">
          <div className="rounded-md border border-amber-500/35 bg-amber-500/10 px-3.5 py-2 text-xs text-amber-200 flex items-start gap-2">
            <AlertCircle className="h-4 w-4 shrink-0 mt-0.5 text-amber-300" />
            <span>
              <strong>Imagery Provenance Notice:</strong> Satellite basemaps are not live real-time feeds. Flood extent polygons and thermal hotspots shown below are clearly labeled <strong>DEMONSTRATION DATA</strong> until external API keys (NASA FIRMS / Copernicus CDSE) are configured.
            </span>
          </div>

          <CrisisMap
            incidents={incidents}
            teams={teams}
            shelters={shelters}
            observations={observations}
            hotspots={hotspots}
            facilities={facilities}
            heightClass="h-[380px] lg:h-[calc(100vh-215px)] lg:min-h-[460px] lg:max-h-[660px]"
          />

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
                      {obs.is_demo && <DemoTag label="DEMO SIMULATED" />}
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
