"""Spatial incident-to-hotspot correlation engine (advisory decision support only).

Matches active (pending or verified) incidents that have valid GPS/map coordinates
against nearby satellite disaster_hotspots using Haversine distance and time window.

CRITICAL INVARIANTS:
  - A spatial match NEVER confirms an incident.
  - NEVER modifies incident status, priority, or AI analysis.
  - NEVER dispatches rescue teams.
  - Clearly distinguishes live observations (is_demo=False) from simulated demo data (is_demo=True).
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from app.core.config import settings
from app.services.ai.duplicate_detector import haversine_km
from app.services.satellite.firms import compute_staleness

CORRELATION_DISCLAIMER = (
    "Spatial proximity only — a satellite hotspot does NOT confirm an incident or trigger "
    "automatic dispatch. Human administrator review required."
)

ACTIVE_INCIDENT_STATUSES = (
    "reported",
    "ai_analysed",
    "under_verification",
    "verified",
    "team_assigned",
    "in_progress",
)


def _parse_iso(ts: Optional[str]) -> Optional[datetime]:
    if not ts:
        return None
    try:
        dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except ValueError:
        return None


def find_nearby_hotspots_for_incident(
    incident: Dict[str, Any],
    hotspots: List[Dict[str, Any]],
    radius_km: Optional[float] = None,
    max_hours: Optional[float] = None,
    include_demo: bool = True,
) -> Dict[str, Any]:
    """Compute nearby hotspots for a single incident without mutating any state."""
    r_km = float(settings.HOTSPOT_CORRELATION_RADIUS_KM if radius_km is None else radius_km)
    t_hrs = float(settings.HOTSPOT_CORRELATION_MAX_HOURS if max_hours is None else max_hours)

    inc_lat = incident.get("lat")
    inc_lng = incident.get("lng")
    if inc_lat is None or inc_lng is None:
        return {
            "incident_id": incident["id"],
            "tracking_code": incident.get("tracking_code"),
            "has_coordinates": False,
            "radius_km": r_km,
            "max_hours": t_hrs,
            "matches": [],
            "live_match_count": 0,
            "demo_match_count": 0,
            "disclaimer": CORRELATION_DISCLAIMER,
        }

    inc_dt = _parse_iso(incident.get("submitted_at"))
    matches: List[Dict[str, Any]] = []

    for h in hotspots:
        is_demo = bool(h.get("is_demo"))
        if not include_demo and is_demo:
            continue
        h_lat = h.get("lat")
        h_lng = h.get("lng")
        if h_lat is None or h_lng is None:
            continue

        dist = haversine_km(float(inc_lat), float(inc_lng), float(h_lat), float(h_lng))
        if dist > r_km:
            continue

        h_dt = _parse_iso(h.get("detected_at"))
        time_diff_hours: Optional[float] = None
        if inc_dt and h_dt:
            time_diff_hours = abs((inc_dt - h_dt).total_seconds()) / 3600.0
            if t_hrs > 0 and time_diff_hours > t_hrs:
                continue

        age_hours, is_stale = compute_staleness(h.get("detected_at"))
        meta = h.get("metadata")
        if meta is None and h.get("metadata_json"):
            try:
                meta = json.loads(h["metadata_json"] or "{}")
            except Exception:
                meta = {}

        matches.append(
            {
                "hotspot_id": h["id"],
                "label": h.get("label"),
                "hazard_type": h.get("hazard_type"),
                "severity": h.get("severity"),
                "confidence": h.get("confidence"),
                "source_provider": h.get("source_provider"),
                "verification_status": h.get("verification_status"),
                "is_demo": is_demo,
                "lat": h_lat,
                "lng": h_lng,
                "detected_at": h.get("detected_at"),
                "age_hours": age_hours,
                "is_stale": is_stale,
                "distance_km": round(dist, 2),
                "time_diff_hours": round(time_diff_hours, 1) if time_diff_hours is not None else None,
                "metadata": meta or {},
            }
        )

    # Prefer closest matches first, surfacing live detections before demo at equal distance
    matches.sort(key=lambda m: (m["distance_km"], 1 if m["is_demo"] else 0))
    live_count = sum(1 for m in matches if not m["is_demo"])
    demo_count = sum(1 for m in matches if m["is_demo"])

    return {
        "incident_id": incident["id"],
        "tracking_code": incident.get("tracking_code"),
        "title": incident.get("title"),
        "incident_status": incident.get("status"),
        "incident_priority": incident.get("final_priority"),
        "incident_category": incident.get("reported_category"),
        "incident_lat": float(inc_lat),
        "incident_lng": float(inc_lng),
        "has_coordinates": True,
        "radius_km": r_km,
        "max_hours": t_hrs,
        "matches": matches,
        "live_match_count": live_count,
        "demo_match_count": demo_count,
        "disclaimer": CORRELATION_DISCLAIMER,
    }


def correlate_incidents_with_hotspots(
    incidents: List[Dict[str, Any]],
    hotspots: List[Dict[str, Any]],
    radius_km: Optional[float] = None,
    max_hours: Optional[float] = None,
    include_demo: bool = True,
) -> Dict[str, Any]:
    """Correlate all active (verified or pending) incidents against stored hotspots."""
    r_km = float(settings.HOTSPOT_CORRELATION_RADIUS_KM if radius_km is None else radius_km)
    t_hrs = float(settings.HOTSPOT_CORRELATION_MAX_HOURS if max_hours is None else max_hours)

    active = [i for i in incidents if i.get("status") in ACTIVE_INCIDENT_STATUSES]
    correlated: List[Dict[str, Any]] = []
    total_live_pairs = 0
    total_demo_pairs = 0

    for inc in active:
        res = find_nearby_hotspots_for_incident(
            incident=inc,
            hotspots=hotspots,
            radius_km=r_km,
            max_hours=t_hrs,
            include_demo=include_demo,
        )
        if res["matches"]:
            total_live_pairs += res["live_match_count"]
            total_demo_pairs += res["demo_match_count"]
            correlated.append(res)

    correlated.sort(
        key=lambda c: (
            0 if c["live_match_count"] > 0 else 1,
            c["matches"][0]["distance_km"],
        )
    )

    return {
        "radius_km": r_km,
        "max_hours": t_hrs,
        "include_demo": include_demo,
        "active_incidents_checked": len(active),
        "hotspots_checked": len([h for h in hotspots if include_demo or not h.get("is_demo")]),
        "correlated_incident_count": len(correlated),
        "live_match_count": total_live_pairs,
        "demo_match_count": total_demo_pairs,
        "correlations": correlated,
        "disclaimer": CORRELATION_DISCLAIMER,
    }
