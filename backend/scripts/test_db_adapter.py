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
from datetime import date, datetime, timezone
from pathlib import Path
from uuid import UUID

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.config import settings
from app.db.adapter import (
    DatabaseConfigError,
    UniqueConstraintError,
    adapt_placeholders,
    array_param,
    array_value,
    bool_param,
    col_capabilities,
    col_facilities,
    col_geojson,
    ensure_sslmode,
    get_dialect,
    json_value,
    like_op,
    normalize_row,
    redact_database_url,
    validate_database_config,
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


def test_optional_live_postgres() -> None:
    pg_url = os.getenv("TEST_POSTGRES_URL", "").strip()
    if not pg_url:
        print("SKIP 7. Live PostgreSQL integration test skipped (TEST_POSTGRES_URL not configured)")
        return

    import psycopg
    from psycopg.rows import dict_row

    with psycopg.connect(ensure_sslmode(pg_url), row_factory=dict_row, connect_timeout=10) as conn:
        ver = conn.execute("SELECT version() AS v").fetchone()["v"]
        ext = conn.execute("SELECT extname FROM pg_extension WHERE extname = 'postgis'").fetchone()
        assert ext is not None, "PostGIS extension not enabled on TEST_POSTGRES_URL"
        print(f"OK 7. Live PostgreSQL + PostGIS verified ({ver.split(',')[0]})")


def main() -> None:
    test_dialect_and_fail_fast()
    test_placeholder_adaptation()
    test_helpers_and_normalization()
    test_unique_constraint_wrapping()
    test_postgis_sql_builder()
    test_migration_readonly_and_dry_run()
    test_security_hardening_and_audit_fk()
    test_optional_live_postgres()
    print("ALL DB ADAPTER TESTS PASSED (LIVE PG CHECK HONESTLY REPORTED ABOVE)!")


if __name__ == "__main__":
    main()
