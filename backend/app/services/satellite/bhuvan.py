"""ISRO / NRSC Bhuvan OGC WMS integration adapter.

Documented gateway:
  https://bhuvan-vec1.nrsc.gov.in/bhuvan/wms (OGC WMS 1.1.1 / 1.3.0)
License & Attribution:
  Government Open Data License - India (GODL); credit ISRO/NRSC/Bhuvan.
Event-driven flood inundation layers are operational/experimental and depend on
satellite pass schedules and atmospheric conditions.
"""
from __future__ import annotations

from typing import Any, Dict

import httpx

from app.core.config import settings


def get_status() -> Dict[str, Any]:
    return {
        "id": "isro_bhuvan",
        "name": "ISRO / NRSC Bhuvan Thematic WMS",
        "provider": "ISRO / National Remote Sensing Centre (NRSC)",
        "product": "OGC WMS 1.1.1 — Flood Hazard Zonation & Thematic Layers",
        "endpoint": settings.BHUVAN_WMS_URL,
        "configured": True,
        "status": "wms_descriptor_ready",
        "registration_url": "https://bhuvan.nrsc.gov.in/",
        "required_env": ["BHUVAN_WMS_URL (optional override)"],
        "attribution": "ISRO / NRSC / Bhuvan (Government Open Data License - India)",
        "notes": (
            "Exposed as optional OGC WMS overlay descriptor. Event-specific flood inundation layers vary by "
            "monsoon/cyclone activation and may experience intermittent gateway timeouts."
        ),
    }


async def check_capabilities() -> Dict[str, Any]:
    params = {"SERVICE": "WMS", "VERSION": "1.1.1", "REQUEST": "GetCapabilities"}
    try:
        async with httpx.AsyncClient(timeout=8.0) as client:
            resp = await client.get(settings.BHUVAN_WMS_URL, params=params)
            return {
                "reachable": resp.status_code == 200,
                "status_code": resp.status_code,
                "endpoint": settings.BHUVAN_WMS_URL,
            }
    except Exception as exc:
        return {
            "reachable": False,
            "error": str(exc),
            "endpoint": settings.BHUVAN_WMS_URL,
        }
