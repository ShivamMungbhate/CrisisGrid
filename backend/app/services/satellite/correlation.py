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
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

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

        # Preserve PostGIS spheroidal distance when precomputed by ST_Distance; else use Haversine
        precomputed_dist = h.get("distance_km")
        if precomputed_dist is not None:
            dist = float(precomputed_dist)
        else:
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


def build_postgis_nearby_sql(
    radius_km: float,
    include_demo: bool = True,
    time_window: Optional[Tuple[str, str]] = None,
) -> Tuple[str, str]:
    """Return parameterized PostGIS ST_DWithin/ST_Distance SQL + engine tag.

    Kept as a pure helper so it can be unit-tested without a live PostgreSQL server.
    Uses geography(Point, 4326) with direct predicate on `h.geom` so PostgreSQL can
    use the GIST index `idx_hotspots_geom`, with an explicit fallback for any row
    whose `geom` has not yet been backfilled.
    """
    demo_clause = "" if include_demo else "AND h.is_demo = FALSE"
    time_clause = "AND h.detected_at BETWEEN ? AND ?" if time_window is not None else ""
    sql = f"""
        SELECT
            h.id, h.observation_id, h.hazard_type, h.lat, h.lng, h.severity,
            h.confidence, h.detected_at, h.source_provider, h.verification_status,
            h.label, h.metadata_json, h.is_demo,
            ST_Distance(
                COALESCE(h.geom, ST_SetSRID(ST_MakePoint(h.lng, h.lat), 4326)::geography),
                ST_SetSRID(ST_MakePoint(?, ?), 4326)::geography
            ) / 1000.0 AS distance_km
        FROM disaster_hotspots h
        WHERE (
            (h.geom IS NOT NULL AND ST_DWithin(
                h.geom,
                ST_SetSRID(ST_MakePoint(?, ?), 4326)::geography,
                ?
            ))
            OR (h.geom IS NULL AND ST_DWithin(
                ST_SetSRID(ST_MakePoint(h.lng, h.lat), 4326)::geography,
                ST_SetSRID(ST_MakePoint(?, ?), 4326)::geography,
                ?
            ))
        )
        {demo_clause}
        {time_clause}
        ORDER BY distance_km ASC, h.is_demo ASC
    """
    return sql, f"postgis_st_dwithin_{radius_km}km"


def query_nearby_hotspots_postgis(
    conn: Any,
    incident: Dict[str, Any],
    radius_km: Optional[float] = None,
    max_hours: Optional[float] = None,
    include_demo: bool = True,
) -> Dict[str, Any]:
    """PostgreSQL/PostGIS path using ST_DWithin + ST_Distance (advisory only)."""
    r_km = float(settings.HOTSPOT_CORRELATION_RADIUS_KM if radius_km is None else radius_km)
    t_hrs = float(settings.HOTSPOT_CORRELATION_MAX_HOURS if max_hours is None else max_hours)
    inc_lat = incident.get("lat")
    inc_lng = incident.get("lng")
    if inc_lat is None or inc_lng is None:
        result = find_nearby_hotspots_for_incident(incident, [], r_km, t_hrs, include_demo)
        result["spatial_engine"] = "postgis"
        return result

    inc_dt = _parse_iso(incident.get("submitted_at"))
    time_window: Optional[Tuple[str, str]] = None
    if inc_dt and t_hrs > 0:
        delta = timedelta(hours=t_hrs)
        time_window = ((inc_dt - delta).isoformat(), (inc_dt + delta).isoformat())

    sql, _ = build_postgis_nearby_sql(
        radius_km=r_km,
        include_demo=include_demo,
        time_window=time_window,
    )
    radius_m = r_km * 1000.0
    params: List[Any] = [
        float(inc_lng), float(inc_lat),
        float(inc_lng), float(inc_lat), radius_m,
        float(inc_lng), float(inc_lat), radius_m,
    ]
    if time_window is not None:
        params.extend([time_window[0], time_window[1]])

    rows = conn.execute(sql, tuple(params)).fetchall()
    hotspots = [dict(r) for r in rows]
    result = find_nearby_hotspots_for_incident(incident, hotspots, r_km, t_hrs, include_demo)
    result["spatial_engine"] = "postgis"
    return result


def correlate_incidents_with_hotspots_postgis(
    conn: Any,
    incidents: List[Dict[str, Any]],
    radius_km: Optional[float] = None,
    max_hours: Optional[float] = None,
    include_demo: bool = True,
) -> Dict[str, Any]:
    """Bulk PostgreSQL/PostGIS correlation across active incidents (advisory only)."""
    r_km = float(settings.HOTSPOT_CORRELATION_RADIUS_KM if radius_km is None else radius_km)
    t_hrs = float(settings.HOTSPOT_CORRELATION_MAX_HOURS if max_hours is None else max_hours)

    active = [i for i in incidents if i.get("status") in ACTIVE_INCIDENT_STATUSES]
    correlated: List[Dict[str, Any]] = []
    total_live_pairs = 0
    total_demo_pairs = 0

    for inc in active:
        res = query_nearby_hotspots_postgis(
            conn=conn,
            incident=inc,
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

    if include_demo:
        hotspots_checked = conn.execute("SELECT COUNT(*) AS cnt FROM disaster_hotspots").fetchone()["cnt"]
    else:
        hotspots_checked = conn.execute(
            "SELECT COUNT(*) AS cnt FROM disaster_hotspots WHERE is_demo = FALSE"
        ).fetchone()["cnt"]

    return {
        "radius_km": r_km,
        "max_hours": t_hrs,
        "include_demo": include_demo,
        "spatial_engine": "postgis",
        "active_incidents_checked": len(active),
        "hotspots_checked": int(hotspots_checked),
        "correlated_incident_count": len(correlated),
        "live_match_count": total_live_pairs,
        "demo_match_count": total_demo_pairs,
        "correlations": correlated,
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
