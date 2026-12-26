"use client";

import React, { useEffect, useRef } from "react";
import L from "leaflet";

export default function LocationPickerMap({
  lat,
  lng,
  onPick,
}: {
  lat: number | null;
  lng: number | null;
  onPick: (lat: number, lng: number) => void;
}) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<L.Map | null>(null);
  const markerRef = useRef<L.CircleMarker | null>(null);

  useEffect(() => {
    if (!containerRef.current || mapRef.current) return;
    const map = L.map(containerRef.current, {
      center: [lat ?? 26.165, lng ?? 91.68],
      zoom: lat ? 14 : 11,
    });
    L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
      attribution: "&copy; OpenStreetMap contributors",
      maxZoom: 18,
    }).addTo(map);
    map.on("click", (e: L.LeafletMouseEvent) => {
      onPick(Number(e.latlng.lat.toFixed(6)), Number(e.latlng.lng.toFixed(6)));
    });
    mapRef.current = map;
    return () => {
      map.remove();
      mapRef.current = null;
    };
  }, []);

  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    if (lat === null || lng === null) return;
    if (markerRef.current) {
      markerRef.current.setLatLng([lat, lng]);
    } else {
      markerRef.current = L.circleMarker([lat, lng], {
        radius: 9,
        color: "#ffffff",
        weight: 2,
        fillColor: "#ef4444",
        fillOpacity: 0.9,
      }).addTo(map);
    }
    map.panTo([lat, lng], { animate: true });
  }, [lat, lng]);

  return (
    <div className="relative h-56 w-full overflow-hidden rounded-md border border-ops-border">
      <div ref={containerRef} className="h-full w-full z-0" />
      <div className="pointer-events-none absolute left-2 top-2 z-[400] rounded bg-ops-panel/90 px-2 py-1 text-[10px] text-ops-muted border border-ops-border">
        Click map to place exact emergency pin
      </div>
    </div>
  );
}
