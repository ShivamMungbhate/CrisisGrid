"""Satellite & geospatial intelligence API endpoints."""
from __future__ import annotations

import json
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query

from app.core.config import settings
from app.core.security import require_roles
from app.db.adapter import bool_param, col_geojson, is_postgres_mode, json_value
from app.db.database import get_db
from app.services.satellite import bhuvan, copernicus, correlation, firms, firms_sync
from app.services.satellite.registry import list_provider_statuses

router = APIRouter(prefix="/satellite", tags=["Satellite & Geospatial Intelligence"])


def _load_hotspots(conn) -> List[Dict[str, Any]]:
    rows = conn.execute(
        "SELECT * FROM disaster_hotspots ORDER BY is_demo ASC, detected_at DESC"
    ).fetchall()
    hotspots: List[Dict[str, Any]] = []
    for h in rows:
        age_hours, is_stale = firms.compute_staleness(h["detected_at"])
        hotspots.append({
            "id": h["id"],
            "observation_id": h["observation_id"],
            "hazard_type": h["hazard_type"],
            "lat": h["lat"],
            "lng": h["lng"],
            "severity": h["severity"],
            "confidence": h["confidence"],
            "detected_at": h["detected_at"],
            "age_hours": age_hours,
            "is_stale": is_stale,
            "source_provider": h["source_provider"],
            "verification_status": h["verification_status"],
            "label": h["label"],
            "metadata": json_value(h["metadata_json"], {}),
            "is_demo": bool(h["is_demo"]),
        })
    return hotspots


@router.get("/providers")
def get_providers(user: Dict[str, Any] = Depends(require_roles("admin", "rescue_member", "shelter_manager"))):
    return {"providers": list_provider_statuses()}


@router.get("/layers")
def get_satellite_layers(user: Dict[str, Any] = Depends(require_roles("admin", "rescue_member", "shelter_manager"))):
    """Return stored satellite observations (GeoJSON overlays) and disaster hotspots with provenance."""
    with get_db() as conn:
        obs_rows = conn.execute(
            "SELECT * FROM satellite_observations ORDER BY is_demo ASC, acquisition_date DESC"
        ).fetchall()
        hotspots = _load_hotspots(conn)
        last_live = conn.execute(
            "SELECT last_updated, acquisition_date, provider FROM satellite_observations "
            "WHERE is_demo = ? AND hazard_type = 'active_fire' ORDER BY last_updated DESC LIMIT 1",
            (bool_param(False),),
        ).fetchone()

    geo_col = col_geojson()
    observations = []
    for o_raw in obs_rows:
        o = dict(o_raw)
        age_hours, is_stale = firms.compute_staleness(o["acquisition_date"])
        observations.append({
            "id": o["id"],
            "provider": o["provider"],
            "mission_or_product": o["mission_or_product"],
            "hazard_type": o["hazard_type"],
            "region_name": o["region_name"],
            "acquisition_date": o["acquisition_date"],
            "last_updated": o["last_updated"],
            "age_hours": age_hours,
            "is_stale": is_stale,
            "verification_status": o["verification_status"],
            "confidence_label": o["confidence_label"],
            "geojson": json_value(o.get(geo_col, o.get("geojson_json")), {}),
            "metadata": json_value(o["metadata_json"], {}),
            "is_demo": bool(o["is_demo"]),
        })

    # Reference emergency facilities (demonstration context)
    facilities = [
        {"id": "fac-gmch", "name": "Gauhati Medical College & Hospital (GMCH)", "type": "hospital", "lat": 26.1542, "lng": 91.7705, "status": "operational"},
        {"id": "fac-mmch", "name": "Mahendra Mohan Choudhury Hospital", "type": "hospital", "lat": 26.1835, "lng": 91.7378, "status": "operational"},
        {"id": "fac-heli", "name": "Amingaon Emergency Helipad [DEMO]", "type": "helipad", "lat": 26.1886, "lng": 91.6682, "status": "standby"},
    ]

    live_count = sum(1 for h in hotspots if not h["is_demo"])
    demo_count = sum(1 for h in hotspots if h["is_demo"])
    last_sync_age, _ = (
        firms.compute_staleness(last_live["last_updated"]) if last_live else (None, False)
    )
    # Staleness MUST reflect actual satellite acquisition timestamp, never sync click time!
    latest_acq_age, latest_acq_stale = (
        firms.compute_staleness(last_live["acquisition_date"]) if last_live else (None, False)
    )

    return {
        "observations": observations,
        "hotspots": hotspots,
        "facilities": facilities,
        "bhuvan_wms": bhuvan.get_status(),
        "firms_health": {
            "configured": bool(settings.NASA_FIRMS_MAP_KEY),
            "source": settings.NASA_FIRMS_SOURCE,
            "default_bbox": settings.NASA_FIRMS_BBOX,
            "stale_threshold_hours": settings.SATELLITE_STALE_HOURS,
            "live_hotspot_count": live_count,
            "demo_hotspot_count": demo_count,
            "last_live_sync": last_live["last_updated"] if last_live else None,
            "last_live_acquisition": last_live["acquisition_date"] if last_live else None,
            "last_sync_age_hours": last_sync_age,
            "latest_acquisition_age_hours": latest_acq_age,
            "is_stale": latest_acq_stale if last_live else False,
        },
    }


@router.get("/live/firms")
async def probe_live_firms(
    bbox: Optional[str] = Query(default=None),
    day_range: Optional[int] = Query(default=None, ge=1, le=5),
    source: Optional[str] = Query(default=None),
    user: Dict[str, Any] = Depends(require_roles("admin")),
):
    return await firms.fetch_active_fires(bbox=bbox, day_range=day_range, source=source)


@router.post("/live/firms/sync")
async def sync_firms_hotspots(
    bbox: Optional[str] = Query(default=None),
    day_range: Optional[int] = Query(default=None, ge=1, le=5),
    source: Optional[str] = Query(default=None),
    user: Dict[str, Any] = Depends(require_roles("admin")),
):
    """Admin-only sync: fetches live NASA FIRMS active fire CSV, deduplicates & stores without touching demo rows."""
    return await firms_sync.sync_live_firms(bbox=bbox, day_range=day_range, source=source, actor=user)


@router.get("/correlations")
def list_incident_hotspot_correlations(
    radius_km: Optional[float] = Query(default=None, gt=0.1, le=100.0),
    max_hours: Optional[float] = Query(default=None, ge=1.0, le=720.0),
    include_demo: bool = Query(default=True),
    user: Dict[str, Any] = Depends(require_roles("admin", "rescue_member", "shelter_manager")),
):
    """Advisory spatial proximity check between active incidents and stored satellite hotspots."""
    with get_db() as conn:
        if user["role"] == "rescue_member":
            if not user.get("assigned_team_id"):
                if is_postgres_mode():
                    result = correlation.correlate_incidents_with_hotspots_postgis(
                        conn=conn,
                        incidents=[],
                        radius_km=radius_km,
                        max_hours=max_hours,
                        include_demo=include_demo,
                    )
                    return result
                hotspots = _load_hotspots(conn)
                result = correlation.correlate_incidents_with_hotspots([], hotspots, radius_km, max_hours, include_demo)
                result["spatial_engine"] = "haversine_sqlite"
                return result
            inc_rows = conn.execute(
                """
                SELECT * FROM incidents
                WHERE id IN (SELECT incident_id FROM team_assignments WHERE team_id = ?)
                """,
                (user["assigned_team_id"],),
            ).fetchall()
        else:
            inc_rows = conn.execute("SELECT * FROM incidents").fetchall()

        incidents = [dict(r) for r in inc_rows]
        if is_postgres_mode():
            return correlation.correlate_incidents_with_hotspots_postgis(
                conn=conn,
                incidents=incidents,
                radius_km=radius_km,
                max_hours=max_hours,
                include_demo=include_demo,
            )
        hotspots = _load_hotspots(conn)

    result = correlation.correlate_incidents_with_hotspots(
        incidents=incidents,
        hotspots=hotspots,
        radius_km=radius_km,
        max_hours=max_hours,
        include_demo=include_demo,
    )
    result["spatial_engine"] = "haversine_sqlite"
    return result


@router.get("/correlations/incident/{incident_id}")
def get_incident_hotspot_correlation(
    incident_id: str,
    radius_km: Optional[float] = Query(default=None, gt=0.1, le=100.0),
    max_hours: Optional[float] = Query(default=None, ge=1.0, le=720.0),
    include_demo: bool = Query(default=True),
    user: Dict[str, Any] = Depends(require_roles("admin", "rescue_member", "shelter_manager")),
):
    """Return nearby satellite hotspots for a single incident (proximity only — never confirms incident)."""
    with get_db() as conn:
        inc_row = conn.execute("SELECT * FROM incidents WHERE id = ?", (incident_id,)).fetchone()
        if not inc_row:
            raise HTTPException(status_code=404, detail="Incident not found.")
        if user["role"] == "rescue_member":
            assigned = conn.execute(
                "SELECT 1 FROM team_assignments WHERE incident_id = ? AND team_id = ?",
                (incident_id, user.get("assigned_team_id")),
            ).fetchone()
            if not assigned:
                raise HTTPException(status_code=403, detail="Access denied: incident is not assigned to your team.")
        if is_postgres_mode():
            return correlation.query_nearby_hotspots_postgis(
                conn=conn,
                incident=dict(inc_row),
                radius_km=radius_km,
                max_hours=max_hours,
                include_demo=include_demo,
            )
        hotspots = _load_hotspots(conn)

    result = correlation.find_nearby_hotspots_for_incident(
        incident=dict(inc_row),
        hotspots=hotspots,
        radius_km=radius_km,
        max_hours=max_hours,
        include_demo=include_demo,
    )
    result["spatial_engine"] = "haversine_sqlite"
    return result


@router.get("/live/copernicus")
async def probe_live_copernicus(
    collection: str = Query(default="SENTINEL-1"),
    top: int = Query(default=5, ge=1, le=15),
    user: Dict[str, Any] = Depends(require_roles("admin")),
):
    return await copernicus.search_sentinel_products(collection=collection, top=top)


@router.get("/live/bhuvan-check")
async def probe_live_bhuvan(user: Dict[str, Any] = Depends(require_roles("admin"))):
    return await bhuvan.check_capabilities()
