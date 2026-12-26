"""Persistent ingestion & deduplication for live NASA FIRMS active fire hotspots.

Strictly additive:
  - Inserts live records with is_demo = 0 and verification_status = 'auto_detected'.
  - Deduplicates via deterministic external_key (never duplicates identical detections).
  - Never deletes, overwrites, or mixes into existing demo rows (is_demo = 1).
"""
from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from app.core.audit import log_audit, utc_now_iso
from app.db.adapter import UniqueConstraintError, bool_param, col_geojson
from app.db.database import get_db
from app.services.satellite import firms


def persist_firms_records(
    fetch_result: Dict[str, Any],
    actor: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Store normalized FIRMS records into satellite_observations + disaster_hotspots."""
    if not fetch_result.get("live"):
        return {
            "synced": False,
            "status": fetch_result.get("status", "failed"),
            "reason": fetch_result.get("reason", "NASA FIRMS fetch did not return live data."),
            "fetched_count": 0,
            "inserted_count": 0,
            "duplicate_skipped_count": 0,
            "observation_id": None,
        }

    records: List[Dict[str, Any]] = fetch_result.get("records") or []
    now = utc_now_iso()
    source = fetch_result.get("source", "VIIRS_SNPP_NRT")
    provider_label = fetch_result.get("provider", f"NASA FIRMS ({source})")
    bbox = fetch_result.get("bbox", "")
    day_range = fetch_result.get("day_range", 2)

    inserted = 0
    duplicates_skipped = 0
    observation_id: Optional[str] = None

    with get_db() as conn:
        if records:
            features = [
                {
                    "type": "Feature",
                    "properties": {
                        "label": r["label"],
                        "confidence": r["confidence"],
                        "confidence_label": r["confidence_label"],
                        "frp": r["frp"],
                        "satellite": r["satellite"],
                        "detected_at": r["detected_at"],
                    },
                    "geometry": {"type": "Point", "coordinates": [r["lng"], r["lat"]]},
                }
                for r in records
            ]
            latest_acq = fetch_result.get("latest_detected_at") or now
            observation_id = str(uuid.uuid4())
            geo_col = col_geojson()
            conn.execute(
                f"""
                INSERT INTO satellite_observations (
                  id, provider, mission_or_product, hazard_type, region_name,
                  acquisition_date, last_updated, verification_status,
                  confidence_label, {geo_col}, metadata_json, is_demo
                ) VALUES (?, ?, ?, 'active_fire', ?, ?, ?, 'auto_detected', ?, ?, ?, ?)
                """,
                (
                    observation_id,
                    provider_label,
                    f"{source} Area CSV Sync",
                    f"FIRMS bbox {bbox}",
                    latest_acq,
                    now,
                    f"Auto-detected thermal anomalies (last {day_range}d) — human verification required",
                    json.dumps({"type": "FeatureCollection", "features": features}),
                    json.dumps({
                        "source": source,
                        "bbox": bbox,
                        "day_range": day_range,
                        "fetched_count": len(records),
                        "skipped_rows": fetch_result.get("skipped_rows", 0),
                    }),
                    bool_param(False),
                ),
            )

        for r in records:
            exists = conn.execute(
                "SELECT 1 FROM disaster_hotspots WHERE external_key = ?",
                (r["external_key"],),
            ).fetchone()
            if exists:
                duplicates_skipped += 1
                continue

            meta = {
                "brightness": r["brightness"],
                "frp": r["frp"],
                "satellite": r["satellite"],
                "instrument": r["instrument"],
                "daynight": r["daynight"],
                "confidence_label": r["confidence_label"],
                "acq_date": r["acq_date"],
                "acq_time": r["acq_time"],
                "bbox": bbox,
            }
            try:
                if conn.is_postgres:
                    # Atomic upsert avoids raising inside an open Postgres transaction
                    cur = conn.execute(
                        """
                        INSERT INTO disaster_hotspots (
                          id, observation_id, hazard_type, lat, lng, severity, confidence,
                          detected_at, source_provider, verification_status, label,
                          metadata_json, is_demo, external_key
                        ) VALUES (?, ?, 'fire', ?, ?, ?, ?, ?, ?, 'auto_detected', ?, ?, ?, ?)
                        ON CONFLICT (external_key) WHERE external_key IS NOT NULL DO NOTHING
                        """,
                        (
                            str(uuid.uuid4()),
                            observation_id,
                            r["lat"],
                            r["lng"],
                            r["severity"],
                            r["confidence"],
                            r["detected_at"],
                            provider_label,
                            r["label"],
                            json.dumps(meta),
                            bool_param(False),
                            r["external_key"],
                        ),
                    )
                    if cur.rowcount == 1:
                        inserted += 1
                    else:
                        duplicates_skipped += 1
                else:
                    with conn.savepoint():
                        conn.execute(
                            """
                            INSERT INTO disaster_hotspots (
                              id, observation_id, hazard_type, lat, lng, severity, confidence,
                              detected_at, source_provider, verification_status, label,
                              metadata_json, is_demo, external_key
                            ) VALUES (?, ?, 'fire', ?, ?, ?, ?, ?, ?, 'auto_detected', ?, ?, ?, ?)
                            """,
                            (
                                str(uuid.uuid4()),
                                observation_id,
                                r["lat"],
                                r["lng"],
                                r["severity"],
                                r["confidence"],
                                r["detected_at"],
                                provider_label,
                                r["label"],
                                json.dumps(meta),
                                bool_param(False),
                                r["external_key"],
                            ),
                        )
                    inserted += 1
            except UniqueConstraintError:
                duplicates_skipped += 1

    # Remove empty observation wrapper if every record in this batch was already stored
    if observation_id and inserted == 0:
        with get_db() as conn:
            conn.execute("DELETE FROM satellite_observations WHERE id = ?", (observation_id,))
        observation_id = None

    log_audit(
        "FIRMS_LIVE_SYNC",
        "satellite_observation",
        observation_id or "no_new_records",
        actor=actor,
        details={
            "source": source,
            "bbox": bbox,
            "fetched": len(records),
            "inserted": inserted,
            "duplicates_skipped": duplicates_skipped,
            "skipped_invalid_rows": fetch_result.get("skipped_rows", 0),
        },
    )

    return {
        "synced": True,
        "status": fetch_result.get("status", "ok"),
        "provider": provider_label,
        "fetched_at": fetch_result.get("fetched_at", datetime.now(timezone.utc).isoformat()),
        "fetched_count": len(records),
        "inserted_count": inserted,
        "duplicate_skipped_count": duplicates_skipped,
        "skipped_invalid_rows": fetch_result.get("skipped_rows", 0),
        "observation_id": observation_id,
        "latest_detected_at": fetch_result.get("latest_detected_at"),
        "latest_age_hours": fetch_result.get("latest_age_hours"),
        "is_stale": fetch_result.get("is_stale", False),
    }


async def sync_live_firms(
    bbox: Optional[str] = None,
    day_range: Optional[int] = None,
    source: Optional[str] = None,
    actor: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    fetch_result = await firms.fetch_active_fires(bbox=bbox, day_range=day_range, source=source)
    return persist_firms_records(fetch_result, actor=actor)
