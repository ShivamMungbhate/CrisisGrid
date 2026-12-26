"""Tests for NASA FIRMS integration, deduplication, failure handling, and spatial correlation.

Covers:
  - Missing credentials (awaiting_api_key, no crash)
  - Invalid bbox & unsupported source validation
  - HTTP 401/429/500, timeout, and secret redaction (MAP_KEY never leaked)
  - Empty CSV & malformed row skipping
  - Timestamp, confidence, severity, and staleness normalization
  - Duplicate observation ingestion & preserving existing demo rows
  - Haversine spatial matching (radius, time window, live vs demo separation, no mutation)
  - API & RBAC checks via FastAPI TestClient
"""
from __future__ import annotations

import asyncio
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.config import settings
from app.db.database import get_db, init_db
from app.db.seed import seed_demo_data
from app.main import app
from app.services.satellite import correlation, firms, firms_sync


def _make_csv(rows: list[str]) -> str:
    header = "latitude,longitude,bright_ti4,scan,track,acq_date,acq_time,satellite,instrument,confidence,version,bright_ti5,frp,daynight"
    return "\n".join([header] + rows)


def _mock_async_client(get_side_effect=None, status_code=200, text=""):
    resp = MagicMock()
    resp.status_code = status_code
    resp.text = text
    client = AsyncMock()
    if get_side_effect is not None:
        client.get.side_effect = get_side_effect
    else:
        client.get.return_value = resp
    cm = MagicMock()
    cm.__aenter__ = AsyncMock(return_value=client)
    cm.__aexit__ = AsyncMock(return_value=False)
    return cm


def main() -> None:
    init_db()
    seed_demo_data(force_reset=True)
    orig_key = settings.NASA_FIRMS_MAP_KEY

    try:
        # 1. Missing credentials
        settings.NASA_FIRMS_MAP_KEY = ""
        res = asyncio.run(firms.fetch_active_fires())
        assert res["live"] is False and res["status"] == "awaiting_api_key", res
        print("OK 1. Missing credentials handled gracefully -> awaiting_api_key")

        # 2. Invalid parameters
        settings.NASA_FIRMS_MAP_KEY = "SUPER_SECRET_TEST_KEY_999"
        res_bad_bbox = asyncio.run(firms.fetch_active_fires(bbox="96,26,89,24"))
        assert res_bad_bbox["live"] is False and res_bad_bbox["status"] == "invalid_parameters", res_bad_bbox
        res_bad_src = asyncio.run(firms.fetch_active_fires(source="FAKE_SAT_99"))
        assert res_bad_src["live"] is False and res_bad_src["status"] == "invalid_parameters", res_bad_src
        res_nan_bbox = asyncio.run(firms.fetch_active_fires(bbox="nan,24,96,28"))
        assert res_nan_bbox["live"] is False and res_nan_bbox["status"] == "invalid_parameters", res_nan_bbox
        print("OK 2. Invalid/NaN bbox and unsupported source rejected cleanly")

        # 3. API failure modes + secret redaction
        with patch("httpx.AsyncClient", return_value=_mock_async_client(status_code=401, text="Unauthorized")):
            r401 = asyncio.run(firms.fetch_active_fires())
            assert r401["status"] == "auth_error" and "SUPER_SECRET_TEST_KEY_999" not in str(r401)
        with patch("httpx.AsyncClient", return_value=_mock_async_client(status_code=429, text="Too many")):
            r429 = asyncio.run(firms.fetch_active_fires())
            assert r429["status"] == "rate_limited"
        with patch("httpx.AsyncClient", return_value=_mock_async_client(status_code=503, text="Down")):
            r503 = asyncio.run(firms.fetch_active_fires())
            assert r503["status"] == "upstream_error"
        with patch("httpx.AsyncClient", return_value=_mock_async_client(get_side_effect=httpx.TimeoutException("timeout"))):
            rtout = asyncio.run(firms.fetch_active_fires())
            assert rtout["status"] == "timeout"
        with patch(
            "httpx.AsyncClient",
            return_value=_mock_async_client(
                get_side_effect=RuntimeError("failed GET https://example/SUPER_SECRET_TEST_KEY_999/csv")
            ),
        ):
            rnet = asyncio.run(firms.fetch_active_fires())
            assert rnet["status"] == "network_error"
            assert "SUPER_SECRET_TEST_KEY_999" not in rnet["reason"], f"KEY LEAKED: {rnet['reason']}"
        with patch("httpx.AsyncClient", return_value=_mock_async_client(status_code=200, text="Invalid MAP_KEY SUPER_SECRET_TEST_KEY_999")):
            rplain = asyncio.run(firms.fetch_active_fires())
            assert rplain["status"] == "invalid_response"
            assert "SUPER_SECRET_TEST_KEY_999" not in rplain["reason"]
        print("OK 3. HTTP 401/429/503, timeout, network error & secret redaction verified")

        # 4. Normalization, empty CSV & malformed row skipping
        empty_recs, empty_skip = firms.normalize_firms_csv("", "VIIRS_SNPP_NRT")
        assert empty_recs == [] and empty_skip == 0
        now_dt = datetime.now(timezone.utc)
        fresh_date = now_dt.strftime("%Y-%m-%d")
        fresh_time = now_dt.strftime("%H%M")
        stale_dt = now_dt - timedelta(hours=40)
        stale_date = stale_dt.strftime("%Y-%m-%d")
        stale_time = stale_dt.strftime("%H%M")

        csv_payload = _make_csv([
            # Valid fresh high-confidence detection right near Guwahati demo incident CG-2026-1007 (26.1355, 91.6225)
            f"26.1360,91.6230,342.1,0.4,0.4,{fresh_date},{fresh_time},N,VIIRS,h,2.0NRT,295.0,45.2,D",
            # Valid stale nominal detection far away (with NaN frp to test finite guard)
            f"26.9000,94.2000,318.0,0.4,0.4,{stale_date},{stale_time},N,VIIRS,n,2.0NRT,289.0,nan,N",
            # Duplicate of row 1 inside the SAME CSV batch
            f"26.1360,91.6230,342.1,0.4,0.4,{fresh_date},{fresh_time},N,VIIRS,h,2.0NRT,295.0,45.2,D",
            # Invalid latitude row (should be skipped safely)
            f"199.0,91.6,320.0,0.4,0.4,{fresh_date},{fresh_time},N,VIIRS,l,2.0NRT,288.0,4.0,D",
            # Malformed numeric row (should be skipped safely)
            f"bad,91.6,320.0,0.4,0.4,{fresh_date},{fresh_time},N,VIIRS,l,2.0NRT,288.0,4.0,D",
        ])
        with patch("httpx.AsyncClient", return_value=_mock_async_client(status_code=200, text=csv_payload)):
            fetched = asyncio.run(firms.fetch_active_fires())
        assert fetched["live"] is True and fetched["count"] == 3 and fetched["skipped_rows"] == 2, fetched
        assert fetched["records"][0]["severity"] == "critical" and fetched["records"][0]["confidence"] == 0.9
        assert "Satellite Thermal Anomaly" in fetched["records"][0]["label"]
        assert "Unverified" in fetched["records"][0]["label"]
        assert fetched["records"][0]["is_stale"] is False
        assert fetched["records"][1]["frp"] == 0.0 and fetched["records"][1]["is_stale"] is True
        print("OK 4. CSV normalization, unverified thermal label, NaN guard, staleness & malformed rows verified")

        # 5. Deduplication (including same-batch duplicate!) & demo preservation
        with get_db() as conn:
            demo_before = conn.execute("SELECT COUNT(*) FROM disaster_hotspots WHERE is_demo = 1").fetchone()[0]
        sync1 = firms_sync.persist_firms_records(fetched, actor={"id": None, "email": "test", "role": "admin"})
        assert sync1["synced"] is True and sync1["inserted_count"] == 2 and sync1["duplicate_skipped_count"] == 1, sync1
        # Re-sync exact same batch -> 0 new inserts, 3 skipped!
        sync2 = firms_sync.persist_firms_records(fetched, actor={"id": None, "email": "test", "role": "admin"})
        assert sync2["synced"] is True and sync2["inserted_count"] == 0 and sync2["duplicate_skipped_count"] == 3, sync2
        with get_db() as conn:
            demo_after = conn.execute("SELECT COUNT(*) FROM disaster_hotspots WHERE is_demo = 1").fetchone()[0]
            live_after = conn.execute("SELECT COUNT(*) FROM disaster_hotspots WHERE is_demo = 0").fetchone()[0]
        assert demo_before == demo_after and live_after == 2
        print(f"OK 5. Same-batch + cross-sync dedup verified (insert=2/skip=1, resync skip=3); demo rows preserved ({demo_after})")

        # 5b. Legacy SQLite DB migration test (DB created without external_key column)
        import sqlite3, tempfile
        with tempfile.TemporaryDirectory() as td:
            legacy_path = Path(td) / "legacy.db"
            lconn = sqlite3.connect(str(legacy_path))
            lconn.execute(
                """
                CREATE TABLE disaster_hotspots (
                  id TEXT PRIMARY KEY, observation_id TEXT, hazard_type TEXT NOT NULL,
                  lat REAL NOT NULL, lng REAL NOT NULL, severity TEXT NOT NULL DEFAULT 'medium',
                  confidence REAL, detected_at TEXT NOT NULL, source_provider TEXT NOT NULL,
                  verification_status TEXT NOT NULL DEFAULT 'demo_simulated',
                  label TEXT NOT NULL, metadata_json TEXT NOT NULL DEFAULT '{}', is_demo INTEGER NOT NULL DEFAULT 1
                )
                """
            )
            lconn.execute(
                "INSERT INTO disaster_hotspots (id, hazard_type, lat, lng, detected_at, source_provider, label, is_demo) "
                "VALUES ('legacy-demo-1', 'fire', 26.1, 91.6, '2026-12-20T00:00:00+00:00', 'DEMO', 'Legacy Demo Row', 1)"
            )
            lconn.commit()
            lconn.close()
            orig_db_path = settings.SQLITE_DB_PATH
            try:
                settings.SQLITE_DB_PATH = legacy_path
                init_db()
                with get_db() as check_conn:
                    cols = {r[1] for r in check_conn.execute("PRAGMA table_info(disaster_hotspots)").fetchall()}
                    surviving = check_conn.execute("SELECT label FROM disaster_hotspots WHERE id = 'legacy-demo-1'").fetchone()
                    assert "external_key" in cols and surviving is not None and surviving[0] == "Legacy Demo Row"
            finally:
                settings.SQLITE_DB_PATH = orig_db_path
        print("OK 5b. Legacy SQLite migration adds external_key without losing demo rows")

        # 6. Spatial correlation unit checks (radius, time window, live vs demo, no mutation)
        sample_inc = {
            "id": "inc-test",
            "tracking_code": "CG-TEST-1",
            "title": "Smoke near Azara",
            "status": "under_verification",
            "final_priority": "high",
            "reported_category": "fire",
            "lat": 26.1355,
            "lng": 91.6225,
            "submitted_at": now_dt.isoformat(),
        }
        hs_pool = [
            {"id": "h-live-near", "label": "Live Near", "hazard_type": "fire", "lat": 26.1360, "lng": 91.6230, "severity": "critical", "confidence": 0.9, "detected_at": now_dt.isoformat(), "source_provider": "NASA FIRMS", "verification_status": "auto_detected", "is_demo": False},
            {"id": "h-demo-near", "label": "Demo Near", "hazard_type": "fire", "lat": 26.1400, "lng": 91.6250, "severity": "high", "confidence": 0.7, "detected_at": now_dt.isoformat(), "source_provider": "DEMO", "verification_status": "demo_simulated", "is_demo": True},
            {"id": "h-live-far", "label": "Live Far", "hazard_type": "fire", "lat": 26.9000, "lng": 94.2000, "severity": "high", "confidence": 0.8, "detected_at": now_dt.isoformat(), "source_provider": "NASA FIRMS", "verification_status": "auto_detected", "is_demo": False},
            {"id": "h-live-old", "label": "Live Old", "hazard_type": "fire", "lat": 26.1361, "lng": 91.6231, "severity": "high", "confidence": 0.8, "detected_at": (now_dt - timedelta(hours=120)).isoformat(), "source_provider": "NASA FIRMS", "verification_status": "auto_detected", "is_demo": False},
        ]
        corr_all = correlation.find_nearby_hotspots_for_incident(sample_inc, hs_pool, radius_km=5.0, max_hours=72.0, include_demo=True)
        assert corr_all["live_match_count"] == 1 and corr_all["demo_match_count"] == 1, corr_all
        assert "does NOT confirm" in corr_all["disclaimer"]
        corr_live_only = correlation.find_nearby_hotspots_for_incident(sample_inc, hs_pool, radius_km=5.0, max_hours=72.0, include_demo=False)
        assert corr_live_only["live_match_count"] == 1 and corr_live_only["demo_match_count"] == 0
        assert sample_inc["status"] == "under_verification"
        print("OK 6. Spatial matching (radius, time window, live/demo separation, no mutation) verified")

        # 7. API & RBAC checks via TestClient
        settings.NASA_FIRMS_MAP_KEY = ""
        with TestClient(app) as client:
            assert client.get("/api/v1/satellite/correlations").status_code == 401
            adm_token = client.post("/api/v1/auth/login", json={"email": "admin@crisisgrid.demo", "password": "DemoAdmin#2026"}).json()["access_token"]
            res_token = client.post("/api/v1/auth/login", json={"email": "rescue@crisisgrid.demo", "password": "DemoRescue#2026"}).json()["access_token"]
            adm_h = {"Authorization": f"Bearer {adm_token}"}
            res_h = {"Authorization": f"Bearer {res_token}"}

            assert client.post("/api/v1/satellite/live/firms/sync", headers=res_h).status_code == 403
            sync_unconf = client.post("/api/v1/satellite/live/firms/sync", headers=adm_h)
            assert sync_unconf.status_code == 200 and sync_unconf.json()["synced"] is False and sync_unconf.json()["status"] == "awaiting_api_key"

            layers = client.get("/api/v1/satellite/layers", headers=adm_h).json()
            assert "firms_health" in layers
            assert layers["firms_health"]["live_hotspot_count"] == 2
            assert layers["firms_health"]["demo_hotspot_count"] == demo_after

            corrs = client.get("/api/v1/satellite/correlations?radius_km=5", headers=adm_h).json()
            assert corrs["live_match_count"] >= 1, corrs
            assert "does NOT confirm" in corrs["disclaimer"]

            # Confirm Azara incident CG-2026-1007 was NOT auto-dispatched or mutated
            inc_1007 = client.get("/api/v1/incidents/55555555-5555-4555-8555-555555555507", headers=adm_h).json()["incident"]
            assert inc_1007["status"] == "under_verification" and len(inc_1007["assignments"]) == 0
            single_corr = client.get("/api/v1/satellite/correlations/incident/55555555-5555-4555-8555-555555555507", headers=adm_h).json()
            assert single_corr["live_match_count"] == 1

            # Verify firms_health marks stale strictly from acquisition_date (even if synced moments ago!)
            with get_db() as conn:
                conn.execute(
                    "UPDATE satellite_observations SET acquisition_date = ?, last_updated = ? WHERE is_demo = 0",
                    (stale_dt.isoformat(), now_dt.isoformat()),
                )
            layers_stale = client.get("/api/v1/satellite/layers", headers=adm_h).json()
            assert layers_stale["firms_health"]["is_stale"] is True, layers_stale["firms_health"]
            assert layers_stale["firms_health"]["latest_acquisition_age_hours"] > 24

            # Restore clean baseline demo DB
            assert client.post("/api/v1/demo/reset", headers=adm_h).status_code == 200
        print("OK 7. API & RBAC endpoints verified and demo DB restored cleanly!")
        print("ALL FIRMS & CORRELATION TESTS PASSED!")
    finally:
        settings.NASA_FIRMS_MAP_KEY = orig_key


if __name__ == "__main__":
    main()
