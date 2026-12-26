"""NASA FIRMS active fire data adapter (official Area CSV API).

Documented API endpoint:
  https://firms.modaps.eosdis.nasa.gov/api/area/csv/{MAP_KEY}/{SOURCE}/{west,south,east,north}/{DAY_RANGE}
Free registration for MAP_KEY:
  https://firms.modaps.eosdis.nasa.gov/api/map_key
Rate limit: ~5,000 transactions per 10-minute window.

Security:
  NASA_FIRMS_MAP_KEY is strictly server-side and redacted from every error message,
  log line, and API response.
"""
from __future__ import annotations

import csv
import hashlib
import io
import logging
import math
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

import httpx

from app.core.config import settings

logger = logging.getLogger("crisisgrid.firms")

SUPPORTED_SOURCES = {
    "VIIRS_SNPP_NRT",
    "VIIRS_NOAA20_NRT",
    "VIIRS_NOAA21_NRT",
    "MODIS_NRT",
}


def redact_secret(message: str, secret: str) -> str:
    if not secret:
        return message
    return message.replace(secret, "[REDACTED]")


def validate_bbox(bbox: str) -> Tuple[bool, str]:
    parts = [p.strip() for p in bbox.split(",")]
    if len(parts) != 4:
        return False, "bbox must be 'west,south,east,north' (4 comma-separated numbers)."
    try:
        west, south, east, north = (float(p) for p in parts)
    except ValueError:
        return False, "bbox coordinates must be valid numbers."
    if not all(math.isfinite(v) for v in (west, south, east, north)):
        return False, "bbox coordinates must be finite numbers."
    if not (-180.0 <= west < east <= 180.0):
        return False, "bbox longitude must satisfy -180 <= west < east <= 180."
    if not (-90.0 <= south < north <= 90.0):
        return False, "bbox latitude must satisfy -90 <= south < north <= 90."
    return True, f"{west},{south},{east},{north}"


def normalize_confidence(raw: Any) -> Tuple[float, str]:
    """Normalize VIIRS categorical ('l'/'n'/'h') or MODIS numeric (0-100) confidence."""
    s = str(raw if raw is not None else "").strip().lower()
    if s in ("h", "high"):
        return 0.90, "high"
    if s in ("n", "nominal"):
        return 0.65, "nominal"
    if s in ("l", "low"):
        return 0.35, "low"
    try:
        num = float(s)
        if num > 1.0:
            num = max(0.0, min(100.0, num)) / 100.0
        else:
            num = max(0.0, min(1.0, num))
        label = "high" if num >= 0.8 else ("nominal" if num >= 0.5 else "low")
        return round(num, 2), label
    except ValueError:
        return 0.65, "nominal"


def derive_severity(confidence: float, frp: float) -> str:
    """Transparent deterministic severity band from normalized confidence and FRP (MW)."""
    if confidence >= 0.85 and frp >= 40.0:
        return "critical"
    if confidence >= 0.75 or frp >= 20.0:
        return "high"
    if confidence >= 0.45 or frp >= 5.0:
        return "medium"
    return "low"


def parse_acq_timestamp(acq_date: Optional[str], acq_time: Optional[str]) -> Optional[str]:
    """Combine FIRMS acq_date (YYYY-MM-DD) + acq_time (HHMM UTC) into ISO-8601 UTC."""
    if not acq_date:
        return None
    date_str = str(acq_date).strip()
    time_raw = str(acq_time or "0000").strip().zfill(4)
    if len(time_raw) != 4 or not time_raw.isdigit():
        time_raw = "0000"
    try:
        dt = datetime.strptime(f"{date_str} {time_raw}", "%Y-%m-%d %H%M").replace(tzinfo=timezone.utc)
        return dt.isoformat()
    except ValueError:
        try:
            dt = datetime.strptime(date_str, "%Y-%m-%d").replace(tzinfo=timezone.utc)
            return dt.isoformat()
        except ValueError:
            return None


def compute_external_key(
    source: str,
    lat: float,
    lng: float,
    acq_date: str,
    acq_time: str,
    satellite: str,
) -> str:
    """Deterministic SHA-256 deduplication key for a FIRMS thermal detection."""
    canonical = f"firms|{source}|{round(lat, 4):.4f}|{round(lng, 4):.4f}|{acq_date}|{str(acq_time).zfill(4)}|{satellite}"
    return "firms:" + hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:24]


def compute_staleness(iso_timestamp: Optional[str], stale_hours: Optional[float] = None) -> Tuple[Optional[float], bool]:
    """Return (age_hours, is_stale) for an ISO timestamp."""
    threshold = settings.SATELLITE_STALE_HOURS if stale_hours is None else stale_hours
    if not iso_timestamp:
        return None, True
    try:
        dt = datetime.fromisoformat(iso_timestamp.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        age = max(0.0, (datetime.now(timezone.utc) - dt).total_seconds() / 3600.0)
        return round(age, 1), age > threshold
    except ValueError:
        return None, True


def normalize_firms_csv(csv_text: str, source: str) -> Tuple[List[Dict[str, Any]], int]:
    """Parse & normalize NASA FIRMS CSV rows; returns (records, skipped_row_count)."""
    text = (csv_text or "").strip()
    if not text:
        return [], 0
    # FIRMS returns plain text error messages with HTTP 200 on some invalid key/param cases
    lower_head = text[:160].lower()
    if "latitude" not in lower_head or "longitude" not in lower_head:
        raise ValueError(f"Unexpected NASA FIRMS response format: {text[:120]}")

    reader = csv.DictReader(io.StringIO(text))
    records: List[Dict[str, Any]] = []
    skipped = 0
    for row in reader:
        try:
            lat = float(row["latitude"])
            lng = float(row["longitude"])
            if not (-90.0 <= lat <= 90.0 and -180.0 <= lng <= 180.0):
                skipped += 1
                continue
        except (KeyError, TypeError, ValueError):
            skipped += 1
            continue

        acq_date = (row.get("acq_date") or "").strip()
        acq_time = (row.get("acq_time") or "0000").strip().zfill(4)
        detected_at = parse_acq_timestamp(acq_date, acq_time)
        if not detected_at:
            skipped += 1
            continue

        try:
            frp = float(row.get("frp") or 0.0)
            if not math.isfinite(frp) or frp < 0.0:
                frp = 0.0
        except ValueError:
            frp = 0.0
        try:
            brightness = float(row.get("bright_ti4") or row.get("brightness") or 0.0)
            if not math.isfinite(brightness) or brightness < 0.0:
                brightness = 0.0
        except ValueError:
            brightness = 0.0

        satellite = (row.get("satellite") or "SNPP").strip()
        instrument = (row.get("instrument") or ("VIIRS" if "VIIRS" in source else "MODIS")).strip()
        conf_score, conf_label = normalize_confidence(row.get("confidence"))
        severity = derive_severity(conf_score, frp)
        ext_key = compute_external_key(source, lat, lng, acq_date, acq_time, satellite)
        age_hours, is_stale = compute_staleness(detected_at)

        records.append(
            {
                "external_key": ext_key,
                "hazard_type": "fire",
                "lat": round(lat, 5),
                "lng": round(lng, 5),
                "brightness": round(brightness, 2),
                "frp": round(frp, 2),
                "confidence": conf_score,
                "confidence_label": conf_label,
                "severity": severity,
                "satellite": satellite,
                "instrument": instrument,
                "daynight": (row.get("daynight") or "").strip() or None,
                "acq_date": acq_date,
                "acq_time": acq_time,
                "detected_at": detected_at,
                "age_hours": age_hours,
                "is_stale": is_stale,
                "source_provider": f"NASA FIRMS ({source})",
                "verification_status": "auto_detected",
                "is_demo": False,
                "label": f"Satellite Thermal Anomaly — Unverified ({satellite}/{instrument}, FRP {frp:.1f} MW)",
            }
        )
    return records, skipped


def get_status() -> Dict[str, Any]:
    configured = bool(settings.NASA_FIRMS_MAP_KEY)
    return {
        "id": "nasa_firms",
        "name": "NASA FIRMS Active Fire",
        "provider": "NASA EOSDIS / LANCE FIRMS",
        "product": settings.NASA_FIRMS_SOURCE,
        "endpoint": f"https://firms.modaps.eosdis.nasa.gov/api/area/csv/{{MAP_KEY}}/{settings.NASA_FIRMS_SOURCE}/{{bbox}}/{{days}}",
        "configured": configured,
        "status": "ready" if configured else "awaiting_api_key",
        "registration_url": "https://firms.modaps.eosdis.nasa.gov/api/map_key",
        "required_env": ["NASA_FIRMS_MAP_KEY"],
        "optional_env": [
            "NASA_FIRMS_SOURCE",
            "NASA_FIRMS_BBOX",
            "NASA_FIRMS_DAY_RANGE",
            "SATELLITE_STALE_HOURS",
            "HOTSPOT_CORRELATION_RADIUS_KM",
            "HOTSPOT_CORRELATION_MAX_HOURS",
        ],
        "default_bbox": settings.NASA_FIRMS_BBOX,
        "default_day_range": settings.NASA_FIRMS_DAY_RANGE,
        "stale_threshold_hours": settings.SATELLITE_STALE_HOURS,
        "notes": (
            "Live CSV sync enabled (credentials kept server-side only)."
            if configured
            else "Requires free NASA_FIRMS_MAP_KEY env var on backend. Demo dataset remains visible until configured."
        ),
    }


async def fetch_active_fires(
    bbox: Optional[str] = None,
    day_range: Optional[int] = None,
    source: Optional[str] = None,
) -> Dict[str, Any]:
    """Fetch and normalize active fire hotspots from NASA FIRMS without crashing on failure."""
    map_key = settings.NASA_FIRMS_MAP_KEY
    resolved_source = (source or settings.NASA_FIRMS_SOURCE or "VIIRS_SNPP_NRT").strip().upper()
    resolved_bbox = (bbox or settings.NASA_FIRMS_BBOX).strip()
    days = max(1, min(5, int(day_range if day_range is not None else settings.NASA_FIRMS_DAY_RANGE)))

    if not map_key:
        return {
            "provider": f"NASA FIRMS ({resolved_source})",
            "live": False,
            "status": "awaiting_api_key",
            "reason": "NASA_FIRMS_MAP_KEY is not configured in the backend environment.",
            "records": [],
            "skipped_rows": 0,
        }

    if resolved_source not in SUPPORTED_SOURCES:
        return {
            "provider": f"NASA FIRMS ({resolved_source})",
            "live": False,
            "status": "invalid_parameters",
            "reason": f"Unsupported FIRMS source '{resolved_source}'. Allowed: {', '.join(sorted(SUPPORTED_SOURCES))}.",
            "records": [],
            "skipped_rows": 0,
        }

    ok, bbox_or_err = validate_bbox(resolved_bbox)
    if not ok:
        return {
            "provider": f"NASA FIRMS ({resolved_source})",
            "live": False,
            "status": "invalid_parameters",
            "reason": bbox_or_err,
            "records": [],
            "skipped_rows": 0,
        }

    url = (
        f"https://firms.modaps.eosdis.nasa.gov/api/area/csv/"
        f"{map_key}/{resolved_source}/{bbox_or_err}/{days}"
    )

    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.get(url)
            if resp.status_code in (401, 403):
                return {
                    "provider": f"NASA FIRMS ({resolved_source})",
                    "live": False,
                    "status": "auth_error",
                    "reason": f"NASA FIRMS rejected credentials (HTTP {resp.status_code}). Check NASA_FIRMS_MAP_KEY.",
                    "records": [],
                    "skipped_rows": 0,
                }
            if resp.status_code == 429:
                return {
                    "provider": f"NASA FIRMS ({resolved_source})",
                    "live": False,
                    "status": "rate_limited",
                    "reason": "NASA FIRMS rate limit reached (HTTP 429). Retry shortly.",
                    "records": [],
                    "skipped_rows": 0,
                }
            if resp.status_code >= 400:
                return {
                    "provider": f"NASA FIRMS ({resolved_source})",
                    "live": False,
                    "status": "upstream_error",
                    "reason": f"NASA FIRMS returned HTTP {resp.status_code}.",
                    "records": [],
                    "skipped_rows": 0,
                }
            csv_text = resp.text
    except httpx.TimeoutException:
        return {
            "provider": f"NASA FIRMS ({resolved_source})",
            "live": False,
            "status": "timeout",
            "reason": "Request to NASA FIRMS timed out after 15 seconds.",
            "records": [],
            "skipped_rows": 0,
        }
    except Exception as exc:
        safe_err = redact_secret(str(exc), map_key)
        logger.warning("NASA FIRMS fetch failed: %s", safe_err)
        return {
            "provider": f"NASA FIRMS ({resolved_source})",
            "live": False,
            "status": "network_error",
            "reason": f"Could not reach NASA FIRMS API: {safe_err}",
            "records": [],
            "skipped_rows": 0,
        }

    try:
        records, skipped = normalize_firms_csv(csv_text, resolved_source)
    except ValueError as exc:
        safe_err = redact_secret(str(exc), map_key)
        return {
            "provider": f"NASA FIRMS ({resolved_source})",
            "live": False,
            "status": "invalid_response",
            "reason": safe_err,
            "records": [],
            "skipped_rows": 0,
        }

    newest_ts = max((r["detected_at"] for r in records), default=None)
    newest_age, is_stale = compute_staleness(newest_ts) if records else (None, False)

    return {
        "provider": f"NASA FIRMS ({resolved_source})",
        "source": resolved_source,
        "bbox": bbox_or_err,
        "day_range": days,
        "live": True,
        "status": "ok" if records else "ok_empty",
        "fetched_at": datetime.now(timezone.utc).isoformat(),
        "count": len(records),
        "skipped_rows": skipped,
        "latest_detected_at": newest_ts,
        "latest_age_hours": newest_age,
        "is_stale": is_stale,
        "records": records,
    }
