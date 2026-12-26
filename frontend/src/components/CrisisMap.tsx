"use client";

import React, { useEffect, useRef, useState } from "react";
import L from "leaflet";
import { Crosshair, Layers } from "lucide-react";
import type { DisasterHotspot, Facility, Incident, RescueTeam, SatelliteObservation, Shelter } from "@/lib/types";
import { humanize, priorityColorHex } from "@/lib/utils";

export interface CrisisMapProps {
  incidents?: Incident[];
  teams?: RescueTeam[];
  shelters?: Shelter[];
  observations?: SatelliteObservation[];
  hotspots?: DisasterHotspot[];
  facilities?: Facility[];
  heightClass?: string;
  onSelectIncident?: (incident: Incident) => void;
  center?: [number, number];
  zoom?: number;
}

type BasemapKey = "dark" | "street" | "satellite";

export default function CrisisMap({
  incidents = [],
  teams = [],
  shelters = [],
  observations = [],
  hotspots = [],
  facilities = [],
  heightClass = "h-[440px]",
  onSelectIncident,
  center = [26.165, 91.63],
  zoom = 11,
}: CrisisMapProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<L.Map | null>(null);
  const basemapRef = useRef<L.TileLayer | null>(null);
  const layerGroupsRef = useRef<Record<string, L.LayerGroup>>({});

  const [basemap, setBasemap] = useState<BasemapKey>("dark");
  const [controlsOpen, setControlsOpen] = useState(false);
  const [visible, setVisible] = useState({
    flood_extent: true,
    hotspots: true,
    incidents: true,
    teams: true,
    shelters: true,
    facilities: true,
  });

  // Initialize Leaflet map once
  useEffect(() => {
    if (!containerRef.current || mapRef.current) return;
    const map = L.map(containerRef.current, {
      center,
      zoom,
      zoomControl: true,
      preferCanvas: true,
    });
    mapRef.current = map;

    layerGroupsRef.current = {
      flood_extent: L.layerGroup().addTo(map),
      hotspots: L.layerGroup().addTo(map),
      incidents: L.layerGroup().addTo(map),
      teams: L.layerGroup().addTo(map),
      shelters: L.layerGroup().addTo(map),
      facilities: L.layerGroup().addTo(map),
    };

    return () => {
      map.remove();
      mapRef.current = null;
    };
  }, []);

  // Switch basemap tiles — OpenStreetMap (CSS dark-ops filter for dark mode) avoids CARTO API-key watermarks
  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    const container = map.getContainer();
    if (basemap === "dark") {
      container.classList.add("crisis-map-dark");
    } else {
      container.classList.remove("crisis-map-dark");
    }

    if (basemapRef.current) {
      map.removeLayer(basemapRef.current);
    }
    const defs: Record<BasemapKey, { url: string; attr: string }> = {
      dark: {
        url: "https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png",
        attr: "&copy; OpenStreetMap contributors (Dark ops filter)",
      },
      street: {
        url: "https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png",
        attr: "&copy; OpenStreetMap contributors",
      },
      satellite: {
        url: "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
        attr: "Tiles &copy; Esri &mdash; NOT live satellite imagery",
      },
    };
    const cfg = defs[basemap];
    basemapRef.current = L.tileLayer(cfg.url, { attribution: cfg.attr, maxZoom: 18 }).addTo(map);
    basemapRef.current.bringToBack();
  }, [basemap]);

  // Toggle layer visibility
  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    Object.entries(visible).forEach(([key, isOn]) => {
      const grp = layerGroupsRef.current[key];
      if (!grp) return;
      if (isOn && !map.hasLayer(grp)) grp.addTo(map);
      if (!isOn && map.hasLayer(grp)) map.removeLayer(grp);
    });
  }, [visible]);

  // Render Flood/Satellite GeoJSON overlays
  useEffect(() => {
    const grp = layerGroupsRef.current.flood_extent;
    if (!grp) return;
    grp.clearLayers();
    observations
      .filter((o) => o.hazard_type === "flood_extent" && o.geojson)
      .forEach((obs) => {
        L.geoJSON(obs.geojson, {
          style: (feature) => {
            const sev = (feature?.properties as Record<string, string>)?.severity;
            return {
              color: sev === "critical" ? "#60a5fa" : "#3b82f6",
              weight: 1.8,
              dashArray: obs.is_demo ? "5,4" : undefined,
              fillColor: "#2563eb",
              fillOpacity: sev === "critical" ? 0.28 : 0.16,
            };
          },
          onEachFeature: (feature, layer) => {
            const props = (feature.properties || {}) as Record<string, unknown>;
            layer.bindPopup(
              `<div style="font-size:12px;line-height:1.45">
                <div style="font-weight:600;color:#60a5fa">${props.name || obs.region_name}</div>
                <div style="color:#94a3b8;margin-top:3px">Provider: ${obs.provider}</div>
                <div style="color:#94a3b8">Product: ${obs.mission_or_product}</div>
                <div style="color:#94a3b8">Status: <strong style="color:#fbbf24">${humanize(obs.verification_status)}</strong></div>
                <div style="color:#94a3b8">Acquired: ${new Date(obs.acquisition_date).toLocaleString("en-IN")}</div>
                ${obs.is_demo ? `<div style="margin-top:4px;color:#fbbf24;font-size:10px;font-weight:600">SIMULATED DEMO POLYGON — NOT LIVE IMAGERY</div>` : ""}
              </div>`
            );
          },
        }).addTo(grp);
      });
  }, [observations]);

  // Render Hotspots (fire / flood)
  useEffect(() => {
    const grp = layerGroupsRef.current.hotspots;
    if (!grp) return;
    grp.clearLayers();
    hotspots.forEach((h) => {
      const isFire = h.hazard_type === "fire";
      L.circleMarker([h.lat, h.lng], {
        radius: isFire ? 9 : 7,
        color: isFire ? "#f97316" : "#60a5fa",
        weight: 2,
        fillColor: isFire ? "#ef4444" : "#2563eb",
        fillOpacity: 0.45,
      })
        .bindPopup(
          `<div style="font-size:12px;line-height:1.45">
            <div style="font-weight:600;color:${isFire ? "#fb923c" : "#60a5fa"}">${h.label}</div>
            <div style="color:#94a3b8;margin-top:2px">Hazard: ${humanize(h.hazard_type)} &bull; Severity: ${h.severity.toUpperCase()}</div>
            <div style="color:#94a3b8">Source: ${h.source_provider}</div>
            <div style="color:#94a3b8">Detected: ${new Date(h.detected_at).toLocaleString("en-IN")}</div>
            <div style="color:#fbbf24;font-size:10px;margin-top:3px">Status: ${humanize(h.verification_status)}</div>
          </div>`
        )
        .addTo(grp);
    });
  }, [hotspots]);

  // Render Citizen Incidents
  useEffect(() => {
    const grp = layerGroupsRef.current.incidents;
    if (!grp) return;
    grp.clearLayers();
    incidents
      .filter((i) => i.lat !== null && i.lng !== null)
      .forEach((inc) => {
        const color = inc.status === "resolved" ? "#22C55E" : priorityColorHex(inc.final_priority);
        const marker = L.circleMarker([inc.lat as number, inc.lng as number], {
          radius: inc.final_priority === "critical" && inc.status !== "resolved" ? 9 : 7,
          color: "#090E1A",
          weight: 2,
          fillColor: color,
          fillOpacity: 0.92,
        });
        marker.bindPopup(
          `<div style="font-size:12px;line-height:1.45;min-width:205px">
            <div style="font-family:monospace;font-size:11px;color:#60a5fa">${inc.tracking_code} ${inc.is_demo ? "[DEMO]" : ""}</div>
            <div style="font-weight:600;margin-top:2px;color:#f1f5f9">${inc.title}</div>
            <div style="color:#94a3b8;margin-top:3px">${inc.location_address}</div>
            <div style="margin-top:4px;font-size:11px">
              <span style="color:${color};font-weight:600">${(inc.final_priority || "pending").toUpperCase()}</span>
              &nbsp;&bull;&nbsp;<span style="color:#cbd5e1">${humanize(inc.status)}</span>
              &nbsp;&bull;&nbsp;<span style="color:#94a3b8">${inc.people_affected} affected</span>
            </div>
          </div>`
        );
        if (onSelectIncident) {
          marker.on("click", () => onSelectIncident(inc));
        }
        marker.addTo(grp);
      });
  }, [incidents, onSelectIncident]);

  // Render Rescue Teams
  useEffect(() => {
    const grp = layerGroupsRef.current.teams;
    if (!grp) return;
    grp.clearLayers();
    teams
      .filter((t) => t.current_lat !== null && t.current_lng !== null)
      .forEach((team) => {
        const icon = L.divIcon({
          className: "",
          html: `<div style="width:22px;height:22px;border-radius:4px;background:#1d4ed8;border:2px solid #93c5fd;color:#fff;font-size:9px;font-weight:700;display:flex;align-items:center;justify-content:center;box-shadow:0 2px 6px rgba(0,0,0,0.5)">T</div>`,
          iconSize: [22, 22],
          iconAnchor: [11, 11],
        });
        L.marker([team.current_lat as number, team.current_lng as number], { icon })
          .bindPopup(
            `<div style="font-size:12px;line-height:1.4">
              <div style="font-family:monospace;color:#60a5fa;font-size:11px">${team.code}</div>
              <div style="font-weight:600">${team.name}</div>
              <div style="color:#94a3b8">Leader: ${team.leader_name}</div>
              <div style="color:#94a3b8">Availability: ${humanize(team.availability)} (${humanize(team.status)})</div>
              <div style="color:#64748b;font-size:10px;margin-top:2px">Loc source: ${humanize(team.location_source)}</div>
            </div>`
          )
          .addTo(grp);
      });
  }, [teams]);

  // Render Shelters
  useEffect(() => {
    const grp = layerGroupsRef.current.shelters;
    if (!grp) return;
    grp.clearLayers();
    shelters.forEach((s) => {
      const bg = s.operational_status === "full" ? "#b45309" : "#15803d";
      const icon = L.divIcon({
        className: "",
        html: `<div style="width:22px;height:22px;border-radius:50%;background:${bg};border:2px solid #dcfce7;color:#fff;font-size:10px;font-weight:700;display:flex;align-items:center;justify-content:center;box-shadow:0 2px 6px rgba(0,0,0,0.5)">S</div>`,
        iconSize: [22, 22],
        iconAnchor: [11, 11],
      });
      L.marker([s.lat, s.lng], { icon })
        .bindPopup(
          `<div style="font-size:12px;line-height:1.4">
            <div style="font-family:monospace;color:#4ade80;font-size:11px">${s.code}</div>
            <div style="font-weight:600">${s.name}</div>
            <div style="color:#94a3b8">Occupancy: ${s.current_occupancy} / ${s.total_capacity} (${s.occupancy_pct}%)</div>
            <div style="color:#94a3b8">Available space: ${s.available_space}</div>
            ${s.low_stock_count > 0 ? `<div style="color:#f87171;font-size:11px;margin-top:2px">${s.low_stock_count} low-stock resource alert(s)</div>` : ""}
          </div>`
        )
        .addTo(grp);
    });
  }, [shelters]);

  // Render Hospitals & Facilities
  useEffect(() => {
    const grp = layerGroupsRef.current.facilities;
    if (!grp) return;
    grp.clearLayers();
    facilities.forEach((f) => {
      const icon = L.divIcon({
        className: "",
        html: `<div style="width:18px;height:18px;border-radius:3px;background:#0f172a;border:1.5px solid #cbd5e1;color:#f8fafc;font-size:10px;font-weight:700;display:flex;align-items:center;justify-content:center">${f.type === "hospital" ? "+" : "H"}</div>`,
        iconSize: [18, 18],
        iconAnchor: [9, 9],
      });
      L.marker([f.lat, f.lng], { icon })
        .bindPopup(`<div style="font-size:12px"><strong>${f.name}</strong><div style="color:#94a3b8">${humanize(f.type)} &bull; ${humanize(f.status)}</div></div>`)
        .addTo(grp);
    });
  }, [facilities]);

  const handleResetView = () => {
    const map = mapRef.current;
    if (!map) return;
    const pts: [number, number][] = [];
    incidents.forEach((i) => {
      if (i.lat !== null && i.lng !== null) pts.push([i.lat, i.lng]);
    });
    shelters.forEach((s) => pts.push([s.lat, s.lng]));
    if (pts.length > 0) {
      map.fitBounds(L.latLngBounds(pts), { padding: [30, 30], maxZoom: 13 });
    } else {
      map.setView(center, zoom);
    }
  };

  return (
    <div className={`relative w-full overflow-hidden rounded-lg border border-ops-border bg-ops-panel ${heightClass}`}>
      <div ref={containerRef} className="h-full w-full z-0" />

      {/* Basemap, Layer Switcher & Fit Control */}
      <div className="absolute right-2.5 top-2.5 z-[400] flex flex-col items-end gap-1.5">
        <div className="flex overflow-hidden rounded-md border border-ops-borderStrong bg-ops-panel/95 text-[11px] font-medium shadow">
          {(["dark", "street", "satellite"] as BasemapKey[]).map((bm) => (
            <button
              key={bm}
              type="button"
              onClick={() => setBasemap(bm)}
              className={`px-2.5 py-1.5 capitalize transition ${
                basemap === bm ? "bg-blue-600 text-white" : "text-ops-muted hover:bg-ops-surface hover:text-ops-text"
              }`}
            >
              {bm}
            </button>
          ))}
        </div>

        <div className="flex items-center gap-1.5">
          <button
            type="button"
            onClick={handleResetView}
            title="Fit map to all incidents and shelters"
            className="flex items-center gap-1 rounded-md border border-ops-borderStrong bg-ops-panel/95 px-2 py-1.5 text-[11px] font-medium text-ops-text shadow hover:bg-ops-surface"
          >
            <Crosshair className="h-3.5 w-3.5 text-blue-400" />
            <span className="hidden sm:inline">Fit</span>
          </button>
          <button
            type="button"
            onClick={() => setControlsOpen((o) => !o)}
            className="flex items-center gap-1.5 rounded-md border border-ops-borderStrong bg-ops-panel/95 px-2.5 py-1.5 text-[11px] font-medium text-ops-text shadow hover:bg-ops-surface"
          >
            <Layers className="h-3.5 w-3.5 text-blue-400" />
            Layers
          </button>
        </div>

        {controlsOpen && (
          <div className="w-48 rounded-md border border-ops-borderStrong bg-ops-panel/95 p-2.5 text-xs shadow-2xl space-y-1.5">
            {[
              { key: "incidents", label: "Citizen Incidents", color: "bg-red-500" },
              { key: "flood_extent", label: "Flood Extent (SAR)", color: "bg-blue-400" },
              { key: "hotspots", label: "Hazard Hotspots", color: "bg-orange-400" },
              { key: "teams", label: "Rescue Teams (T)", color: "bg-blue-600" },
              { key: "shelters", label: "Relief Shelters (S)", color: "bg-emerald-500" },
              { key: "facilities", label: "Hospitals / Helipads", color: "bg-slate-300" },
            ].map((item) => (
              <label key={item.key} className="flex cursor-pointer items-center gap-2 text-ops-muted hover:text-ops-text">
                <input
                  type="checkbox"
                  checked={visible[item.key as keyof typeof visible]}
                  onChange={(e) =>
                    setVisible((prev) => ({ ...prev, [item.key]: e.target.checked }))
                  }
                  className="accent-blue-500"
                />
                <span className={`h-2 w-2 rounded-full ${item.color}`} />
                <span className="truncate">{item.label}</span>
              </label>
            ))}
          </div>
        )}
      </div>

      {/* Provenance & Legend Footer */}
      <div className="pointer-events-none absolute bottom-2.5 left-2.5 z-[400] hidden sm:flex items-center gap-2.5 rounded-md border border-ops-border bg-ops-panel/92 px-2.5 py-1 text-[10px] text-ops-muted shadow">
        <span className="flex items-center gap-1"><span className="h-2 w-2 rounded-full bg-red-500" />Critical</span>
        <span className="flex items-center gap-1"><span className="h-2 w-2 rounded-full bg-orange-500" />High</span>
        <span className="flex items-center gap-1"><span className="h-2 w-2 rounded-full bg-amber-400" />Medium</span>
        <span className="flex items-center gap-1"><span className="h-2 w-2 rounded-full bg-emerald-500" />Resolved</span>
        <span className="text-amber-300 font-mono">DEMO SATELLITE OVERLAY</span>
      </div>
    </div>
  );
}
