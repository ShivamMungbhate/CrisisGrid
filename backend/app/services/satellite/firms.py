"""NASA FIRMS active fire data adapter.

Documented API endpoint:
  https://firms.modaps.eosdis.nasa.gov/api/area/csv/{MAP_KEY}/{SOURCE}/{west,south,east,north}/{DAY_RANGE}
Free registration for MAP_KEY:
  https://firms.modaps.eosdis.nasa.gov/api/map_key
Rate limit: ~5,000 transactions per 10-minute window.
"""
from __future__ import annotations

import csv
import io
from datetime import datetime, timezone
from typing import Any, Dict, List

import httpx

from app.core.config import settings


def get_status() -> Dict[str, Any]:
    configured = bool(settings.NASA_FIRMS_MAP_KEY)
    return {
        "id": "nasa_firms",
        "name": "NASA FIRMS Active Fire",
        "provider": "NASA EOSDIS / LANCE FIRMS",
        "product": "VIIRS_SNPP_NRT",
        "endpoint": "https://firms.modaps.eosdis.nasa.gov/api/area/csv/{MAP_KEY}/VIIRS_SNPP_NRT/{bbox}/{days}",
        "configured": configured,
        "status": "ready" if configured else "awaiting_api_key",
        "registration_url": "https://firms.modaps.eosdis.nasa.gov/api/map_key",
        "required_env": ["NASA_FIRMS_MAP_KEY"],
        "notes": (
            "Live CSV querying enabled."
            if configured
            else "Requires free NASA_FIRMS_MAP_KEY env var. Showing clearly labeled demo dataset until configured."
        ),
    }


async def fetch_active_fires(bbox: str = "89.7,24.1,96.0,28.0", day_range: int = 2) -> Dict[str, Any]:
    """Fetch active fires over bbox (west,south,east,north). Default covers Assam/NE India."""
    if not settings.NASA_FIRMS_MAP_KEY:
        return {
            "provider": "NASA FIRMS",
            "live": False,
            "reason": "NASA_FIRMS_MAP_KEY not configured in environment.",
            "records": [],
        }

    days = max(1, min(5, int(day_range)))
    url = (
        f"https://firms.modaps.eosdis.nasa.gov/api/area/csv/"
        f"{settings.NASA_FIRMS_MAP_KEY}/VIIRS_SNPP_NRT/{bbox}/{days}"
    )
    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.get(url)
        resp.raise_for_status()
        text = resp.text

    reader = csv.DictReader(io.StringIO(text))
    records: List[Dict[str, Any]] = []
    for row in reader:
        try:
            lat = float(row["latitude"])
            lng = float(row["longitude"])
        except (KeyError, ValueError):
            continue
        records.append(
            {
                "lat": lat,
                "lng": lng,
                "brightness": float(row.get("bright_ti4", 0) or 0),
                "confidence": row.get("confidence", "nominal"),
                "satellite": row.get("satellite", "SNPP"),
                "acq_date": row.get("acq_date"),
                "acq_time": row.get("acq_time"),
                "frp": float(row.get("frp", 0) or 0),
                "verification_status": "auto_detected",
                "is_demo": False,
            }
        )

    return {
        "provider": "NASA FIRMS (VIIRS_SNPP_NRT)",
        "live": True,
        "fetched_at": datetime.now(timezone.utc).isoformat(),
        "count": len(records),
        "records": records,
    }
