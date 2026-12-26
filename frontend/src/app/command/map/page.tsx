"use client";

import React, { useEffect, useState } from "react";
import dynamic from "next/dynamic";
import { AlertCircle, CheckCircle2, Globe2, Satellite } from "lucide-react";
import { toast } from "sonner";
import { CommandShell } from "@/components/CommandShell";
import { DemoTag, LoadingPanel } from "@/components/ui/Badges";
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
  loading: () => <div className="h-[580px] rounded-lg border border-ops-border bg-ops-panel animate-pulse" />,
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

  useEffect(() => {
    Promise.all([
      apiFetch<{ incidents: Incident[] }>("/incidents?limit=200"),
      apiFetch<{ teams: RescueTeam[] }>("/teams"),
      apiFetch<{ shelters: Shelter[] }>("/shelters"),
      apiFetch<{ observations: SatelliteObservation[]; hotspots: DisasterHotspot[]; facilities: Facility[] }>("/satellite/layers"),
      apiFetch<{ providers: SatelliteProviderStatus[] }>("/satellite/providers"),
    ])
      .then(([inc, tm, sh, sat, prov]) => {
        setIncidents(inc.incidents);
        setTeams(tm.teams);
        setShelters(sh.shelters);
        setObservations(sat.observations);
        setHotspots(sat.hotspots);
        setFacilities(sat.facilities);
        setProviders(prov.providers);
      })
      .catch((err) => toast.error(err instanceof Error ? err.message : "Map load error"))
      .finally(() => setLoading(false));
  }, []);

  return (
    <CommandShell
      title="Geospatial & Satellite Intelligence"
      subtitle="Interactive multi-layer map with explicit acquisition timestamps, provider attribution, and verification status"
      breadcrumbs={[{ label: "Command Centre", href: "/command" }, { label: "Geospatial Map" }]}
    >
      {loading ? (
        <LoadingPanel label="Loading geospatial overlays..." />
      ) : (
        <div className="space-y-4">
          <div className="rounded-md border border-amber-500/35 bg-amber-500/10 px-4 py-2.5 text-xs text-amber-200 flex items-start gap-2">
            <AlertCircle className="h-4 w-4 shrink-0 mt-0.5 text-amber-300" />
            <span>
              <strong>Imagery Accuracy Notice:</strong> Satellite imagery and basemaps are not live real-time feeds. Flood extent polygons and thermal hotspots shown below are currently clearly labeled <strong>DEMONSTRATION DATA</strong> until external API keys (NASA FIRMS / Copernicus CDSE) are configured.
            </span>
          </div>

          <CrisisMap
            incidents={incidents}
            teams={teams}
            shelters={shelters}
            observations={observations}
            hotspots={hotspots}
            facilities={facilities}
            heightClass="h-[580px]"
          />

          {/* Observation Provenance Table */}
          <div className="grid gap-4 lg:grid-cols-2">
            <div className="ops-card p-4 space-y-3">
              <h2 className="text-xs font-semibold uppercase tracking-wider text-ops-muted flex items-center gap-1.5">
                <Satellite className="h-4 w-4 text-sky-400" /> Active Observation Layers &amp; Provenance
              </h2>
              <div className="space-y-2.5">
                {observations.map((obs) => (
                  <div key={obs.id} className="rounded-md border border-ops-border bg-ops-surface/60 p-3 text-xs space-y-1">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="font-semibold text-white">{obs.region_name}</span>
                      {obs.is_demo && <DemoTag label="DEMO SIMULATED" />}
                    </div>
                    <div className="text-ops-muted">{obs.provider} • {obs.mission_or_product}</div>
                    <div className="flex flex-wrap gap-3 font-mono text-[10px] text-ops-dim pt-1">
                      <span>Acquired: {formatDateTime(obs.acquisition_date)}</span>
                      <span>Updated: {formatDateTime(obs.last_updated)}</span>
                      <span>Verification: {humanize(obs.verification_status)}</span>
                    </div>
                    <div className="text-[11px] text-amber-300/90">{obs.confidence_label}</div>
                  </div>
                ))}
              </div>
            </div>

            <div className="ops-card p-4 space-y-3">
              <h2 className="text-xs font-semibold uppercase tracking-wider text-ops-muted flex items-center gap-1.5">
                <Globe2 className="h-4 w-4 text-blue-400" /> Satellite Provider Adapters
              </h2>
              <div className="space-y-2.5">
                {providers.map((p) => (
                  <div key={p.id} className="rounded-md border border-ops-border bg-ops-surface/60 p-3 text-xs space-y-1">
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-semibold text-white">{p.name}</span>
                      <span className={`inline-flex items-center gap-1 rounded px-2 py-0.5 text-[10px] font-mono ${p.configured ? "bg-emerald-500/15 text-emerald-400" : "bg-amber-500/15 text-amber-300"}`}>
                        {p.configured && <CheckCircle2 className="h-3 w-3" />}
                        {humanize(p.status)}
                      </span>
                    </div>
                    <div className="text-ops-muted">{p.notes}</div>
                    <div className="font-mono text-[10px] text-ops-dim break-all">Env: {p.required_env.join(", ")}</div>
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
