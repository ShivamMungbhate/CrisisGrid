"""Satellite & geospatial intelligence API endpoints."""
from __future__ import annotations

import json
from typing import Any, Dict

from fastapi import APIRouter, Depends, Query

from app.core.security import require_roles
from app.db.database import get_db
from app.services.satellite import bhuvan, copernicus, firms
from app.services.satellite.registry import list_provider_statuses

router = APIRouter(prefix="/satellite", tags=["Satellite & Geospatial Intelligence"])


@router.get("/providers")
def get_providers(user: Dict[str, Any] = Depends(require_roles("admin", "rescue_member", "shelter_manager"))):
    return {"providers": list_provider_statuses()}


@router.get("/layers")
def get_satellite_layers(user: Dict[str, Any] = Depends(require_roles("admin", "rescue_member", "shelter_manager"))):
    """Return stored satellite observations (GeoJSON overlays) and disaster hotspots with provenance."""
    with get_db() as conn:
        obs_rows = conn.execute(
            "SELECT * FROM satellite_observations ORDER BY acquisition_date DESC"
        ).fetchall()
        hs_rows = conn.execute(
            "SELECT * FROM disaster_hotspots ORDER BY detected_at DESC"
        ).fetchall()

    observations = []
    for o in obs_rows:
        observations.append({
            "id": o["id"],
            "provider": o["provider"],
            "mission_or_product": o["mission_or_product"],
            "hazard_type": o["hazard_type"],
            "region_name": o["region_name"],
            "acquisition_date": o["acquisition_date"],
            "last_updated": o["last_updated"],
            "verification_status": o["verification_status"],
            "confidence_label": o["confidence_label"],
            "geojson": json.loads(o["geojson_json"] or "{}"),
            "metadata": json.loads(o["metadata_json"] or "{}"),
            "is_demo": bool(o["is_demo"]),
        })

    hotspots = []
    for h in hs_rows:
        hotspots.append({
            "id": h["id"],
            "observation_id": h["observation_id"],
            "hazard_type": h["hazard_type"],
            "lat": h["lat"],
            "lng": h["lng"],
            "severity": h["severity"],
            "confidence": h["confidence"],
            "detected_at": h["detected_at"],
            "source_provider": h["source_provider"],
            "verification_status": h["verification_status"],
            "label": h["label"],
            "is_demo": bool(h["is_demo"]),
        })

    # Reference emergency facilities (demonstration context)
    facilities = [
        {"id": "fac-gmch", "name": "Gauhati Medical College & Hospital (GMCH)", "type": "hospital", "lat": 26.1542, "lng": 91.7705, "status": "operational"},
        {"id": "fac-mmch", "name": "Mahendra Mohan Choudhury Hospital", "type": "hospital", "lat": 26.1835, "lng": 91.7378, "status": "operational"},
        {"id": "fac-heli", "name": "Amingaon Emergency Helipad [DEMO]", "type": "helipad", "lat": 26.1886, "lng": 91.6682, "status": "standby"},
    ]

    return {
        "observations": observations,
        "hotspots": hotspots,
        "facilities": facilities,
        "bhuvan_wms": bhuvan.get_status(),
    }


@router.get("/live/firms")
async def probe_live_firms(
    bbox: str = Query(default="89.7,24.1,96.0,28.0"),
    day_range: int = Query(default=2, ge=1, le=5),
    user: Dict[str, Any] = Depends(require_roles("admin")),
):
    return await firms.fetch_active_fires(bbox=bbox, day_range=day_range)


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
