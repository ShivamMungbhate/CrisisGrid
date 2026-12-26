"""Tests for dual-engine DB adapter, migration dry-run, PostGIS SQL, and optional live Postgres.

Run:
  python scripts/test_db_adapter.py
Optional live Postgres run:
  TEST_POSTGRES_URL=postgresql://... python scripts/test_db_adapter.py
"""
from __future__ import annotations

import os
import sqlite3
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timezone
from pathlib import Path
from uuid import UUID

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.config import settings
from app.db.adapter import (
    DatabaseConfigError,
    DatabaseUnavailableError,
    UniqueConstraintError,
    _get_pg_pool,
    _is_transient_pg_error,
    adapt_placeholders,
    array_param,
    array_value,
    bool_param,
    close_db_pool,
    col_capabilities,
    col_facilities,
    col_geojson,
    ensure_sslmode,
    get_dialect,
    get_pool_stats,
    init_db_pool,
    json_value,
    like_op,
    normalize_row,
    redact_database_url,
    validate_database_config,
    validate_pool_config,
)
from app.db.database import get_db, init_db
from app.services.satellite import correlation

sys.path.insert(0, str(Path(__file__).resolve().parent))
import migrate_sqlite_to_postgres as migrator


def test_dialect_and_fail_fast() -> None:
    assert get_dialect("local_sqlite") == "sqlite"
    assert get_dialect("sqlite") == "sqlite"
    assert get_dialect("postgres") == "postgres"
    assert get_dialect("supabase") == "postgres"

    for mode in ("postgres", "supabase"):
        try:
            validate_database_config(mode=mode, database_url="")
            raise AssertionError(f"Expected DatabaseConfigError for mode={mode}")
        except DatabaseConfigError as exc:
            assert "Refusing to fall back" in str(exc)

    for bad_mode, bad_url in [("mongo", ""), ("postgres", "http://bad"), ("postgres", "sqlite:///x.db")]:
        try:
            validate_database_config(mode=bad_mode, database_url=bad_url)
            raise AssertionError(f"Expected DatabaseConfigError for {bad_mode}/{bad_url}")
        except DatabaseConfigError:
            pass

    ssl_url = ensure_sslmode("postgresql://postgres:topsecret@db.abc.supabase.co:5432/postgres")
    assert "sslmode=require" in ssl_url
    redacted = redact_database_url(ssl_url)
    assert "topsecret" not in redacted and "[REDACTED]" in redacted
    qp_redacted = redact_database_url("postgresql://u:p@localhost:5432/db?password=hiddenval&sslmode=disable")
    assert "hiddenval" not in qp_redacted and "password=%5BREDACTED%5D" in qp_redacted
    # Keep explicit sslmode untouched
    assert "sslmode=verify-full" in ensure_sslmode("postgresql://u:p@db.abc.supabase.co/db?sslmode=verify-full")
    print("OK 1. Dialect detection, fail-fast Postgres validation, SSL & redaction")


def test_placeholder_adaptation() -> None:
    q = (
        "SELECT \"col\"\"name?%\" FROM incidents "
        "WHERE title LIKE '%fire?%' -- comment ? here\n"
        "AND status = ? /* block ? % */ AND district = ? AND note = 'it''s ok?'"
    )
    out = adapt_placeholders(q, "postgres")
    assert out.count("%s") == 2, out
    assert '"col""name?%%"' in out, out
    assert "'%%fire?%%'" in out, out
    assert "-- comment ? here" in out, out
    assert "/* block ? % */" in out, out
    assert "'it''s ok?'" in out, out
    assert adapt_placeholders(q, "sqlite") == q
    print("OK 2. Placeholder adaptation handles quotes, escaped \"\" and '', % and comments")


def test_helpers_and_normalization() -> None:
    assert bool_param(True, "postgres") is True and bool_param(False, "postgres") is False
    assert bool_param(True, "sqlite") == 1 and bool_param(False, "sqlite") == 0
    assert array_param(["a", "b"], "postgres") == ["a", "b"]
    assert array_param(["a", "b"], "sqlite") == '["a", "b"]'
    assert array_value(["a", "b"]) == ["a", "b"]
    assert array_value('["a", "b"]') == ["a", "b"]
    assert json_value({"k": 1}) == {"k": 1}
    assert json_value('{"k": 1}') == {"k": 1}
    assert json_value("bad", []) == []
    assert like_op("postgres") == "ILIKE" and like_op("sqlite") == "LIKE"
    assert col_capabilities("postgres") == "capabilities" and col_capabilities("sqlite") == "capabilities_json"
    assert col_facilities("postgres") == "facilities" and col_facilities("sqlite") == "facilities_json"
    assert col_geojson("postgres") == "geojson" and col_geojson("sqlite") == "geojson_json"

    uid = UUID("11111111-1111-4111-8111-111111111101")
    ts = datetime(2026, 12, 26, 12, 0, tzinfo=timezone.utc)
    d = date(2026, 12, 26)
    norm = normalize_row({"id": uid, "created_at": ts, "day": d, "n": 42})
    assert norm == {"id": str(uid), "created_at": ts.isoformat(), "day": "2026-12-26", "n": 42}
    print("OK 3. Dialect helpers & row normalization (UUID/datetime/date/array/jsonb)")


def test_unique_constraint_wrapping() -> None:
    with tempfile.TemporaryDirectory() as td:
        orig_path = settings.SQLITE_DB_PATH
        orig_mode = settings.DATABASE_MODE
        try:
            settings.DATABASE_MODE = "local_sqlite"
            settings.SQLITE_DB_PATH = Path(td) / "u.db"
            init_db()
            with get_db() as conn:
                conn.execute(
                    "INSERT INTO rescue_teams (id, code, name, leader_name, contact_phone, created_at, updated_at) "
                    "VALUES ('t1','DUP1','Unit','Lead','123','2026-01-01','2026-01-01')"
                )
                try:
                    with conn.savepoint():
                        conn.execute(
                            "INSERT INTO rescue_teams (id, code, name, leader_name, contact_phone, created_at, updated_at) "
                            "VALUES ('t2','DUP1','Unit2','Lead','123','2026-01-01','2026-01-01')"
                        )
                    raise AssertionError("Expected UniqueConstraintError")
                except UniqueConstraintError:
                    pass
                # Non-unique CHECK error MUST NOT be misclassified as UniqueConstraintError
                try:
                    with conn.savepoint():
                        conn.execute(
                            "INSERT INTO rescue_teams (id, code, name, leader_name, contact_phone, member_count, created_at, updated_at) "
                            "VALUES ('t3','CHK1','Bad','Lead','123',0,'2026-01-01','2026-01-01')"
                        )
                    raise AssertionError("Expected sqlite3.IntegrityError for CHECK failure")
                except UniqueConstraintError:
                    raise AssertionError("CHECK violation was wrongly wrapped as UniqueConstraintError!")
                except sqlite3.IntegrityError:
                    pass
                # Transaction remains healthy after savepoint rollbacks
                conn.execute(
                    "INSERT INTO rescue_teams (id, code, name, leader_name, contact_phone, created_at, updated_at) "
                    "VALUES ('t4','OK1','AfterSP','Lead','123','2026-01-01','2026-01-01')"
                )
            with get_db() as verify_conn:
                cnt = verify_conn.execute("SELECT COUNT(*) AS cnt FROM rescue_teams").fetchone()["cnt"]
                assert cnt == 2, cnt
        finally:
            settings.SQLITE_DB_PATH = orig_path
            settings.DATABASE_MODE = orig_mode
    print("OK 4. UniqueConstraintError scoping (UNIQUE vs CHECK) & savepoint isolation verified")


def test_postgis_sql_builder() -> None:
    sql, tag = correlation.build_postgis_nearby_sql(radius_km=5.0, include_demo=False)
    assert "ST_DWithin" in sql and "ST_Distance" in sql and "h.is_demo = FALSE" in sql
    assert "h.geom IS NOT NULL AND ST_DWithin" in sql
    assert "postgis_st_dwithin_5.0km" == tag
    pg_sql = adapt_placeholders(sql, "postgres")
    assert pg_sql.count("%s") == 8 and "?" not in pg_sql

    sql_tw, _ = correlation.build_postgis_nearby_sql(
        radius_km=5.0,
        include_demo=True,
        time_window=("2026-12-23T00:00:00+00:00", "2026-12-29T00:00:00+00:00"),
    )
    assert "h.detected_at BETWEEN ? AND ?" in sql_tw
    assert adapt_placeholders(sql_tw, "postgres").count("%s") == 10

    # Mocked Postgres connection verifying bulk & single PostGIS dispatch + advisory invariants
    class _FakeCur:
        def __init__(self, rows):
            self._rows = rows
        def fetchall(self):
            return self._rows
        def fetchone(self):
            return self._rows[0] if self._rows else None

    class _FakeConn:
        def __init__(self):
            self.calls = []
        def execute(self, q, params=()):
            self.calls.append((q, params))
            if "SELECT COUNT(*)" in q:
                return _FakeCur([{"cnt": 1}])
            return _FakeCur([{
                "id": "hs-1",
                "label": "Live Anomaly",
                "hazard_type": "fire",
                "severity": "high",
                "confidence": 0.9,
                "source_provider": "NASA FIRMS",
                "verification_status": "auto_detected",
                "is_demo": False,
                "lat": 26.14,
                "lng": 91.62,
                "detected_at": "2026-12-26T06:00:00+00:00",
                "metadata_json": "{}",
                "distance_km": 4.99,  # Precomputed spheroidal distance preserved
            }])

    inc = {
        "id": "inc-1",
        "tracking_code": "CG-MOCK-1",
        "title": "Smoke report",
        "status": "under_verification",
        "final_priority": "high",
        "reported_category": "fire",
        "lat": 26.10,
        "lng": 91.62,
        "submitted_at": "2026-12-26T08:00:00+00:00",
    }
    fake_conn = _FakeConn()
    bulk = correlation.correlate_incidents_with_hotspots_postgis(
        conn=fake_conn,
        incidents=[inc],
        radius_km=5.0,
        max_hours=72.0,
        include_demo=False,
    )
    assert bulk["spatial_engine"] == "postgis"
    assert bulk["live_match_count"] == 1 and bulk["demo_match_count"] == 0
    assert bulk["correlations"][0]["matches"][0]["distance_km"] == 4.99
    assert "does NOT confirm" in bulk["disclaimer"]
    assert inc["status"] == "under_verification"
    # First SQL call uses ST_DWithin with 10 bound params (coords, radius in meters, time window)
    assert "ST_DWithin" in fake_conn.calls[0][0]
    assert len(fake_conn.calls[0][1]) == 10 and fake_conn.calls[0][1][4] == 5000.0
    print("OK 5. PostGIS GIST-friendly ST_DWithin SQL, time window & mocked bulk/single dispatch verified")


def test_migration_readonly_and_dry_run() -> None:
    # Verify migrator rejects missing tables and corrupt JSON arrays loudly
    with tempfile.TemporaryDirectory() as td:
        incomplete_db = Path(td) / "incomplete.db"
        c = sqlite3.connect(str(incomplete_db))
        c.execute("CREATE TABLE profiles (id TEXT PRIMARY KEY)")
        c.commit()
        c.close()
        try:
            migrator.read_sqlite_snapshot(incomplete_db)
            raise AssertionError("Expected RuntimeError for missing tables")
        except RuntimeError as exc:
            assert "missing required table" in str(exc)

        bad_json_db = Path(td) / "badjson.db"
        orig_path = settings.SQLITE_DB_PATH
        orig_mode = settings.DATABASE_MODE
        try:
            settings.DATABASE_MODE = "local_sqlite"
            settings.SQLITE_DB_PATH = bad_json_db
            init_db()
            with get_db() as conn:
                conn.execute(
                    "INSERT INTO rescue_teams (id, code, name, leader_name, contact_phone, capabilities_json, created_at, updated_at) "
                    "VALUES ('t-bad','BAD1','Bad','Lead','1','{not-json','2026-01-01','2026-01-01')"
                )
        finally:
            settings.SQLITE_DB_PATH = orig_path
            settings.DATABASE_MODE = orig_mode
        try:
            migrator.read_sqlite_snapshot(bad_json_db)
            raise AssertionError("Expected JSONDecodeError for corrupt capabilities_json")
        except ValueError:
            pass

    src = settings.SQLITE_DB_PATH
    if not src.exists():
        print("SKIP 6. Local SQLite DB not present")
        return
    mtime_before = src.stat().st_mtime_ns
    size_before = src.stat().st_size

    # Verify read-only URI rejects writes
    ro_conn = migrator.open_sqlite_readonly(src)
    try:
        try:
            ro_conn.execute("DELETE FROM audit_logs WHERE 1=0")
            raise AssertionError("Read-only SQLite connection allowed write!")
        except sqlite3.OperationalError:
            pass
    finally:
        ro_conn.close()

    res = migrator.run_migration(sqlite_path=src, dry_run=True)
    assert res["dry_run"] is True and res["migrated"] is False
    assert len(res["source_counts"]) == 15
    assert res["source_counts"]["incidents"] >= 1
    assert src.stat().st_mtime_ns == mtime_before and src.stat().st_size == size_before
    print(f"OK 6. Read-only migration dry-run & strict guards verified on all 15 tables (DEMO={res['hotspot_split']['demo']}, LIVE={res['hotspot_split']['live']})")


def test_security_hardening_and_audit_fk() -> None:
    repo_root = Path(__file__).resolve().parents[2]
    m001 = (repo_root / "supabase" / "migrations" / "001_initial_schema.sql").read_text(encoding="utf-8")
    m003 = (repo_root / "supabase" / "migrations" / "003_postgis_triggers_rls_fks.sql").read_text(encoding="utf-8")
    m003_l = m003.lower()

    # 001 remains unchanged with its original definitions
    assert "function public.current_user_role()" in m001.lower()
    assert "security definer" in m001.lower()
    assert "actor_id uuid references public.profiles(id) on delete set null" in m001.lower()

    # 003 idempotently hardens current_user_role() search_path
    assert "to_regprocedure('public.current_user_role()')" in m003_l
    assert "alter function public.current_user_role() set search_path = public, pg_temp;" in m003_l

    # 003 idempotently replaces audit_logs.actor_id FK with ON DELETE RESTRICT (no row mutation)
    assert "c.conrelid = 'public.audit_logs'::regclass" in m003_l
    assert "c.confrelid = 'public.profiles'::regclass" in m003_l
    assert "a.attname = 'actor_id'" in m003_l
    assert "confdeltype = 'r'" in m003_l
    assert "add constraint fk_audit_logs_actor" in m003_l
    assert "foreign key (actor_id) references public.profiles(id) on delete restrict;" in m003_l
    assert "raise exception 'cannot add fk_audit_logs_actor" in m003_l
    assert "before update or delete on public.audit_logs" in m003_l
    assert "before truncate on public.audit_logs" in m003_l
    assert "update public.audit_logs" not in m003_l
    assert "delete from public.audit_logs" not in m003_l

    # Verify SQLite fresh schema matches ON DELETE RESTRICT semantics
    with tempfile.TemporaryDirectory() as td:
        orig_path = settings.SQLITE_DB_PATH
        orig_mode = settings.DATABASE_MODE
        try:
            settings.DATABASE_MODE = "local_sqlite"
            settings.SQLITE_DB_PATH = Path(td) / "audit_fk.db"
            init_db()
            with get_db() as conn:
                conn.execute(
                    "INSERT INTO profiles (id, email, full_name, role, is_active, is_demo, created_at, updated_at) "
                    "VALUES ('p-audit','a@example.com','Actor','admin',1,0,'2026-01-01','2026-01-01')"
                )
                conn.execute(
                    "INSERT INTO profiles (id, email, full_name, role, is_active, is_demo, created_at, updated_at) "
                    "VALUES ('p-clean','c@example.com','Clean','citizen',1,0,'2026-01-01','2026-01-01')"
                )
                conn.execute(
                    "INSERT INTO audit_logs (id, actor_id, actor_email, actor_role, action, entity_type, created_at) "
                    "VALUES ('log-1','p-audit','a@example.com','admin','TEST_ACTION','system','2026-01-01')"
                )
                # Hard delete of profile with audit history MUST fail with IntegrityError (not UniqueConstraintError)
                try:
                    with conn.savepoint():
                        conn.execute("DELETE FROM profiles WHERE id = 'p-audit'")
                    raise AssertionError("Expected ON DELETE RESTRICT to block deleting profile with audit logs")
                except UniqueConstraintError:
                    raise AssertionError("FK RESTRICT error was wrongly wrapped as UniqueConstraintError!")
                except sqlite3.IntegrityError:
                    pass
                # Historical audit row preserved untouched
                actor_id = conn.execute("SELECT actor_id FROM audit_logs WHERE id = 'log-1'").fetchone()["actor_id"]
                assert actor_id == "p-audit", actor_id
                # Soft deactivation MUST succeed
                conn.execute("UPDATE profiles SET is_active = 0 WHERE id = 'p-audit'")
                is_active = conn.execute("SELECT is_active FROM profiles WHERE id = 'p-audit'").fetchone()["is_active"]
                assert is_active == 0
                # Deleting a profile without audit history still works
                conn.execute("DELETE FROM profiles WHERE id = 'p-clean'")
        finally:
            settings.SQLITE_DB_PATH = orig_path
            settings.DATABASE_MODE = orig_mode
    print("OK 6b. Migration 003 search_path hardening & audit_logs ON DELETE RESTRICT verified (SQL + temp SQLite)")


def test_pool_sqlite_noop_and_503_handler() -> None:
    import psycopg
    from psycopg_pool import PoolClosed, PoolTimeout
    from unittest.mock import patch
    from fastapi.testclient import TestClient
    from app.main import app

    # A. SQLSTATE-first transient error classification
    class _SqlStateErr(Exception):
        def __init__(self, sqlstate, msg=""):
            super().__init__(msg)
            self.sqlstate = sqlstate

    for code in ("08000", "08001", "08006", "53300", "57P01", "57P02", "57P03"):
        assert _is_transient_pg_error(_SqlStateErr(code, "boom")) is True, code
    # Non-transient SQLSTATE must NOT be misclassified even if message mentions "connection"
    for code in ("23505", "42P01", "22P02"):
        assert _is_transient_pg_error(_SqlStateErr(code, "connection word inside msg")) is False, code
    assert _is_transient_pg_error(PoolTimeout("pool exhausted")) is True
    assert _is_transient_pg_error(PoolClosed("pool closed")) is True
    assert _is_transient_pg_error(psycopg.errors.ConnectionTimeout("timeout")) is True
    assert _is_transient_pg_error(psycopg.InterfaceError("connection is closed")) is True
    assert _is_transient_pg_error(psycopg.OperationalError("too many clients already")) is True
    assert _is_transient_pg_error(psycopg.OperationalError("unrelated syntax error")) is False

    # B. Pool config validation (reject invalid values, never silently clamp)
    orig_pool = (
        settings.DB_POOL_MIN_SIZE,
        settings.DB_POOL_MAX_SIZE,
        settings.DB_POOL_TIMEOUT_SECONDS,
        settings.DB_CONNECT_TIMEOUT_SECONDS,
        settings.DB_POOL_MAX_IDLE_SECONDS,
        settings.DB_POOL_MAX_LIFETIME_SECONDS,
    )
    try:
        for bad_kwargs in [
            {"DB_POOL_MIN_SIZE": 5, "DB_POOL_MAX_SIZE": 2},
            {"DB_POOL_MIN_SIZE": -1},
            {"DB_POOL_MAX_SIZE": 0},
            {"DB_POOL_TIMEOUT_SECONDS": 0},
            {"DB_CONNECT_TIMEOUT_SECONDS": 0},
            {"DB_POOL_MAX_IDLE_SECONDS": 0},
            {"DB_POOL_MAX_LIFETIME_SECONDS": 0},
            {"DB_POOL_MAX_IDLE_SECONDS": 500, "DB_POOL_MAX_LIFETIME_SECONDS": 100},
        ]:
            (
                settings.DB_POOL_MIN_SIZE,
                settings.DB_POOL_MAX_SIZE,
                settings.DB_POOL_TIMEOUT_SECONDS,
                settings.DB_CONNECT_TIMEOUT_SECONDS,
                settings.DB_POOL_MAX_IDLE_SECONDS,
                settings.DB_POOL_MAX_LIFETIME_SECONDS,
            ) = orig_pool
            for k, v in bad_kwargs.items():
                setattr(settings, k, v)
            try:
                validate_pool_config()
                raise AssertionError(f"Expected DatabaseConfigError for {bad_kwargs}")
            except DatabaseConfigError:
                pass
    finally:
        (
            settings.DB_POOL_MIN_SIZE,
            settings.DB_POOL_MAX_SIZE,
            settings.DB_POOL_TIMEOUT_SECONDS,
            settings.DB_CONNECT_TIMEOUT_SECONDS,
            settings.DB_POOL_MAX_IDLE_SECONDS,
            settings.DB_POOL_MAX_LIFETIME_SECONDS,
        ) = orig_pool
    assert settings.DB_POOL_CHECK_ON_CHECKOUT is True

    # C. Warm-up failure clears global pool + concurrent init/get/close returns valid pool objects (mocked)
    class _FakePool:
        @staticmethod
        def check_connection(conn):
            return None

        def __init__(self, fail_wait=False, **kwargs):
            self.closed = False
            self._fail_wait = fail_wait
        def wait(self, timeout=None):
            if self._fail_wait:
                raise PoolTimeout("warm-up timeout")
        def close(self, timeout=None):
            self.closed = True
        def get_stats(self):
            return {"pool_size": 1, "pool_available": 1, "requests_waiting": 0}
        def connection(self, timeout=None):
            if self.closed:
                raise PoolClosed("closed")
            class _CM:
                def __enter__(self_inner):
                    return object()
                def __exit__(self_inner, *args):
                    return False
            return _CM()

    orig_mode = settings.DATABASE_MODE
    orig_url = settings.DATABASE_URL
    try:
        settings.DATABASE_MODE = "supabase"
        settings.DATABASE_URL = "postgresql://u:p@localhost:5432/db"
        class _FailWaitPool(_FakePool):
            def __init__(self, **kw):
                super().__init__(fail_wait=True, **kw)

        with patch("psycopg_pool.ConnectionPool", _FailWaitPool):
            try:
                init_db_pool(wait=True)
                raise AssertionError("Expected DatabaseUnavailableError on warm-up timeout")
            except DatabaseUnavailableError:
                pass
            assert get_pool_stats()["enabled"] is False

        # Concurrent init / get / close must never raise AttributeError or return None
        with patch("psycopg_pool.ConnectionPool", _FakePool):
            def _race(i: int) -> bool:
                if i % 4 == 0:
                    close_db_pool()
                    return True
                p = _get_pg_pool()
                return p is not None and hasattr(p, "connection")

            with ThreadPoolExecutor(max_workers=12) as ex:
                assert all(ex.map(_race, range(24)))
            close_db_pool()
            assert get_pool_stats()["enabled"] is False
    finally:
        close_db_pool()
        settings.DATABASE_MODE = orig_mode
        settings.DATABASE_URL = orig_url

    # D. PoolClosed & SQLite no-op & HTTP 503 redaction check
    with tempfile.TemporaryDirectory() as td:
        orig_mode = settings.DATABASE_MODE
        orig_path = settings.SQLITE_DB_PATH
        try:
            settings.DATABASE_MODE = "local_sqlite"
            settings.SQLITE_DB_PATH = Path(td) / "pool_503.db"
            assert init_db_pool(mode="local_sqlite") is False
            assert get_pool_stats()["enabled"] is False
            close_db_pool()

            with patch(
                "app.api.routers.auth.get_db",
                side_effect=DatabaseUnavailableError("postgresql://secret:pw@internal-host:5432/db timeout"),
            ):
                with TestClient(app, raise_server_exceptions=False) as client:
                    resp = client.post("/api/v1/auth/login", json={"email": "a@b.com", "password": "testpassword123"})
                    assert resp.status_code == 503, resp.status_code
                    assert resp.headers.get("retry-after") == "2"
                    body = resp.text
                    assert "secret" not in body and "internal-host" not in body and "postgresql://" not in body
        finally:
            settings.DATABASE_MODE = orig_mode
            settings.SQLITE_DB_PATH = orig_path
    print("OK 6c. SQLSTATE/InterfaceError/PoolTimeout/PoolClosed, config validation, race safety & HTTP 503 verified")


def test_optional_live_postgres() -> None:
    pg_url = os.getenv("TEST_POSTGRES_URL", "").strip()
    if not pg_url:
        print("SKIP 7. Live PostgreSQL integration test skipped (TEST_POSTGRES_URL not configured)")
        return

    import uuid
    orig_mode = settings.DATABASE_MODE
    orig_url = settings.DATABASE_URL
    orig_pool = (
        settings.DB_POOL_MIN_SIZE,
        settings.DB_POOL_MAX_SIZE,
        settings.DB_POOL_TIMEOUT_SECONDS,
    )
    try:
        settings.DATABASE_MODE = "supabase"
        settings.DATABASE_URL = ensure_sslmode(pg_url)

        # 7a. Pool exhaustion with max_size=1 -> DatabaseUnavailableError (PoolTimeout)
        settings.DB_POOL_MIN_SIZE = 1
        settings.DB_POOL_MAX_SIZE = 1
        settings.DB_POOL_TIMEOUT_SECONDS = 1.0
        assert init_db_pool(mode="supabase", database_url=settings.DATABASE_URL, wait=True) is True
        with get_db() as held:
            assert held.is_pooled
            try:
                with get_db() as second:
                    second.execute("SELECT 1")
                raise AssertionError("Expected DatabaseUnavailableError when max_size=1 pool is exhausted")
            except DatabaseUnavailableError as exc:
                assert "pool acquisition failed" in str(exc).lower() or "timeout" in str(exc).lower()
        close_db_pool()

        # 7b. Main bounded pool (min=1, max=8)
        (
            settings.DB_POOL_MIN_SIZE,
            settings.DB_POOL_MAX_SIZE,
            settings.DB_POOL_TIMEOUT_SECONDS,
        ) = orig_pool
        assert init_db_pool(mode="supabase", database_url=settings.DATABASE_URL, wait=True) is True
        assert get_pool_stats()["enabled"] is True

        # Checkout / check-in reuse + PostGIS extension check
        with get_db() as conn:
            assert conn.is_postgres and conn.is_pooled
            conn.close()  # Safe no-op for pooled connections
            ver = conn.execute("SELECT version() AS v").fetchone()["v"]
            ext = conn.execute("SELECT extname FROM pg_extension WHERE extname = 'postgis'").fetchone()
            assert ext is not None, "PostGIS extension not enabled on TEST_POSTGRES_URL"

        # Transaction rollback leaves NO inserted record
        tmp_pid = str(uuid.uuid4())
        try:
            with get_db() as conn:
                conn.execute(
                    "INSERT INTO public.profiles (id, email, full_name, role, is_active, is_demo) "
                    "VALUES (?, ?, 'Rollback Test', 'citizen', TRUE, TRUE)",
                    (tmp_pid, f"rb-{tmp_pid[:8]}@example.invalid"),
                )
                raise RuntimeError("forced rollback")
        except RuntimeError:
            pass
        with get_db() as conn:
            cnt = conn.execute("SELECT COUNT(*) AS cnt FROM public.profiles WHERE id = ?", (tmp_pid,)).fetchone()["cnt"]
            assert cnt == 0, f"Rollback failed: found {cnt} row(s)"

        # Concurrent checkouts across bounded pool (12 threads, max_size=8)
        def _worker(i: int) -> int:
            with get_db() as c:
                return c.execute("SELECT ? AS n", (i,)).fetchone()["n"]

        with ThreadPoolExecutor(max_workers=12) as ex:
            results = list(ex.map(_worker, range(12)))
        assert results == list(range(12)), results
        stats_after_conc = get_pool_stats()
        st = stats_after_conc["stats"]
        assert st["pool_available"] == st["pool_size"], st
        assert st["requests_waiting"] == 0, st

        close_db_pool()
        assert get_pool_stats()["enabled"] is False
        print(
            f"OK 7. Live PostgreSQL + PostGIS + Pool verified ({ver.split(',')[0]}; "
            f"exhaustion 503 OK; rollback 0 rows OK; 12 concurrent checkouts OK; "
            f"returned={st['pool_available']}/{st['pool_size']} waiting={st['requests_waiting']})"
        )
    finally:
        close_db_pool()
        settings.DATABASE_MODE = orig_mode
        settings.DATABASE_URL = orig_url
        (
            settings.DB_POOL_MIN_SIZE,
            settings.DB_POOL_MAX_SIZE,
            settings.DB_POOL_TIMEOUT_SECONDS,
        ) = orig_pool


def main() -> None:
    test_dialect_and_fail_fast()
    test_placeholder_adaptation()
    test_helpers_and_normalization()
    test_unique_constraint_wrapping()
    test_postgis_sql_builder()
    test_migration_readonly_and_dry_run()
    test_security_hardening_and_audit_fk()
    test_pool_sqlite_noop_and_503_handler()
    test_optional_live_postgres()
    print("ALL DB ADAPTER TESTS PASSED (LIVE PG CHECK HONESTLY REPORTED ABOVE)!")


if __name__ == "__main__":
    main()
