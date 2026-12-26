"""Copernicus Data Space Ecosystem (CDSE) adapter for Sentinel-1 SAR & Sentinel-2 Optical.

Documented APIs:
  OData: https://catalogue.dataspace.copernicus.eu/odata/v1/Products
  STAC:  https://catalogue.dataspace.copernicus.eu/stac/v1/
Note: Raster downloads require an OAuth2 Bearer token obtained with CDSE credentials.
Flood extent extraction uses Sentinel-1 GRD SAR backscatter thresholding (all-weather,
cloud-penetrating). Never claims real-time live imagery; always reports sensing timestamp.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List

import httpx

from app.core.config import settings

ODATA_BASE = "https://catalogue.dataspace.copernicus.eu/odata/v1/Products"
STAC_BASE = "https://catalogue.dataspace.copernicus.eu/stac/v1"


def get_status() -> Dict[str, Any]:
    has_creds = bool(settings.CDSE_USERNAME and settings.CDSE_PASSWORD)
    return {
        "id": "copernicus_cdse",
        "name": "Copernicus Sentinel-1 / Sentinel-2 (CDSE)",
        "provider": "ESA / Copernicus Data Space Ecosystem",
        "product": "SENTINEL-1 GRD (SAR flood) & SENTINEL-2 L2A (Optical)",
        "endpoint": ODATA_BASE,
        "stac_endpoint": STAC_BASE,
        "configured": has_creds,
        "status": "ready" if has_creds else "metadata_only_or_demo",
        "registration_url": "https://dataspace.copernicus.eu/",
        "required_env": ["CDSE_USERNAME", "CDSE_PASSWORD"],
        "notes": (
            "OAuth2 raster downloads configured."
            if has_creds
            else "Public catalog search available without credentials; product downloads require CDSE_USERNAME and CDSE_PASSWORD."
        ),
    }


async def search_sentinel_products(
    collection: str = "SENTINEL-1",
    top: int = 5,
) -> Dict[str, Any]:
    """Query CDSE OData metadata catalog for recent products."""
    params = {
        "$filter": f"Collection/Name eq '{collection}'",
        "$orderby": "ContentDate/Start desc",
        "$top": str(max(1, min(20, top))),
    }
    try:
        async with httpx.AsyncClient(timeout=12.0) as client:
            resp = await client.get(ODATA_BASE, params=params)
            resp.raise_for_status()
            payload = resp.json()
        items: List[Dict[str, Any]] = []
        for p in payload.get("value", []):
            cd = p.get("ContentDate", {})
            items.append(
                {
                    "id": p.get("Id"),
                    "name": p.get("Name"),
                    "collection": collection,
                    "acquisition_start": cd.get("Start"),
                    "acquisition_end": cd.get("End"),
                    "online": p.get("Online"),
                    "provider": "Copernicus CDSE",
                }
            )
        return {
            "provider": f"Copernicus CDSE ({collection})",
            "live": True,
            "fetched_at": datetime.now(timezone.utc).isoformat(),
            "products": items,
        }
    except Exception as exc:
        return {
            "provider": f"Copernicus CDSE ({collection})",
            "live": False,
            "reason": str(exc),
            "products": [],
        }
