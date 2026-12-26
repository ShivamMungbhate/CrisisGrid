"""Non-destructive, read-only SQLite -> PostgreSQL/Supabase migration tool.

Guarantees:
  - Opens the source SQLite database strictly in READ-ONLY URI mode (`?mode=ro`).
    Never modifies, truncates, or deletes the source SQLite file.
  - Migrates all 15 CrisisGrid tables in strict foreign-key dependency order.
  - Preserves exact UUIDs, `is_demo` flags, live FIRMS `external_key` rows,
    `incident_status_history`, and `audit_logs`.
  - Converts SQLite integer booleans -> Python bool, JSON text -> `text[]`/`jsonb`,
    and renames `capabilities_json` -> `capabilities`, `facilities_json` -> `facilities`,
    `geojson_json` -> `geojson`.
  - Idempotent (`ON CONFLICT (id) DO NOTHING`).
  - Supports `--dry-run` (reads & transforms every row without writing or needing PG).

Usage:
  python scripts/migrate_sqlite_to_postgres.py --dry-run
  python scripts/migrate_sqlite_to_postgres.py --database-url "$DATABASE_URL"
"""
from __future__ import annotations

import argparse
import json
import os
import sqlite3
import sys
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple
from urllib.parse import quote

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.config import settings
from app.db.adapter import ensure_sslmode, redact_database_url

# Strict FK dependency order for all 15 tables
# (rescue_teams & shelters precede profiles because Migration 003 adds
#  fk_profiles_assigned_team and fk_profiles_assigned_shelter.)
TABLE_ORDER: List[str] = [
    "rescue_teams",
    "shelters",
    "profiles",
    "team_members",
    "incidents",
    "incident_attachments",
    "incident_ai_analysis",
    "team_assignments",
    "shelter_resources",
    "resource_transactions",
    "incident_status_history",
    "notifications",
    "satellite_observations",
    "disaster_hotspots",
    "audit_logs",
]

BOOL_COLS = {
    "is_active",
    "is_demo",
    "is_leader",
    "anyone_trapped",
    "medical_required",
    "food_water_required",
    "priority_overridden",
    "is_low_stock",
    "is_public",
    "is_read",
}

JSONB_COLS = {
    "top_categories_json",
    "priority_factors_json",
    "potential_duplicates_json",
    "geojson_json",
    "metadata_json",
    "details_json",
}

ARRAY_RENAME_COLS = {
    "capabilities_json": "capabilities",
    "facilities_json": "facilities",
}

SIMPLE_RENAME_COLS = {
    "geojson_json": "geojson",
}


def open_sqlite_readonly(db_path: Path) -> sqlite3.Connection:
    resolved = db_path.resolve()
    if not resolved.exists():
        raise FileNotFoundError(f"Source SQLite database not found: {resolved}")
    # Cross-platform read-only SQLite URI
    uri = f"file:{quote(resolved.as_posix())}?mode=ro"
    conn = sqlite3.connect(uri, uri=True)
    conn.row_factory = sqlite3.Row
    return conn


def transform_row(table: str, row: sqlite3.Row) -> Tuple[List[str], List[Any]]:
    cols: List[str] = []
    vals: List[Any] = []
    for src_col in row.keys():
        val = row[src_col]
        if src_col in ARRAY_RENAME_COLS:
            dst_col = ARRAY_RENAME_COLS[src_col]
            if val is None:
                val = []
            elif isinstance(val, str):
                parsed = json.loads(val)
                if not isinstance(parsed, list):
                    raise ValueError(f"{table}.{src_col}: expected JSON array, got {type(parsed).__name__}")
                val = [str(x) for x in parsed]
            else:
                raise ValueError(f"{table}.{src_col}: expected JSON string or NULL, got {type(val).__name__}")
        elif src_col in SIMPLE_RENAME_COLS:
            dst_col = SIMPLE_RENAME_COLS[src_col]
            val = json.dumps(json.loads(val)) if isinstance(val, str) else json.dumps(val or {})
        elif src_col in JSONB_COLS:
            dst_col = src_col
            if val is None:
                val = json.dumps({})
            elif isinstance(val, str):
                # Validate JSON integrity before emitting
                val = json.dumps(json.loads(val))
            else:
                val = json.dumps(val)
        elif src_col in BOOL_COLS:
            dst_col = src_col
            val = bool(val) if val is not None else False
        else:
            dst_col = src_col
        cols.append(dst_col)
        vals.append(val)
    return cols, vals


def read_sqlite_snapshot(sqlite_path: Path, allow_missing_tables: bool = False) -> Dict[str, Any]:
    """Read & transform all 15 tables strictly read-only."""
    conn = open_sqlite_readonly(sqlite_path)
    try:
        tables: Dict[str, List[Tuple[List[str], List[Any]]]] = {}
        source_ids: Dict[str, List[str]] = {}
        counts: Dict[str, int] = {}
        existing_tables = {
            r["name"]
            for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
        }
        missing_tables = [tbl for tbl in TABLE_ORDER if tbl not in existing_tables]
        if missing_tables and not allow_missing_tables:
            raise RuntimeError(
                f"Source SQLite database is missing required table(s): {', '.join(missing_tables)}. "
                "Pass --allow-missing-tables to proceed explicitly."
            )
        for tbl in TABLE_ORDER:
            if tbl not in existing_tables:
                tables[tbl] = []
                source_ids[tbl] = []
                counts[tbl] = 0
                continue
            rows = conn.execute(f"SELECT * FROM {tbl}").fetchall()
            tables[tbl] = [transform_row(tbl, r) for r in rows]
            source_ids[tbl] = [str(r["id"]) for r in rows if "id" in r.keys() and r["id"] is not None]
            counts[tbl] = len(rows)

        hotspot_split = {"demo": 0, "live": 0}
        if "disaster_hotspots" in existing_tables:
            for r in conn.execute(
                "SELECT is_demo, COUNT(*) AS cnt FROM disaster_hotspots GROUP BY is_demo"
            ).fetchall():
                if r["is_demo"]:
                    hotspot_split["demo"] = r["cnt"]
                else:
                    hotspot_split["live"] = r["cnt"]

        return {
            "tables": tables,
            "source_ids": source_ids,
            "counts": counts,
            "hotspot_split": hotspot_split,
        }
    finally:
        conn.close()


def run_migration(
    sqlite_path: Path,
    database_url: Optional[str] = None,
    dry_run: bool = False,
    allow_missing_tables: bool = False,
) -> Dict[str, Any]:
    snapshot = read_sqlite_snapshot(sqlite_path, allow_missing_tables=allow_missing_tables)
    counts = snapshot["counts"]
    source_ids = snapshot["source_ids"]
    hotspot_split = snapshot["hotspot_split"]

    print(f"Source SQLite (read-only): {sqlite_path.resolve()}")
    print(f"Hotspot split: DEMO={hotspot_split['demo']}, LIVE={hotspot_split['live']}")
    if dry_run:
        print("DRY RUN — validating transforms for all 15 tables (no Postgres writes):")
        for tbl in TABLE_ORDER:
            print(f"  {tbl:28s}: {counts[tbl]:5d} rows ready")
        return {"dry_run": True, "source_counts": counts, "hotspot_split": hotspot_split, "migrated": False}

    url = (database_url or settings.DATABASE_URL or os.getenv("DATABASE_URL", "")).strip()
    if not url:
        raise RuntimeError("DATABASE_URL is required unless --dry-run is specified.")
    url = ensure_sslmode(url)

    import psycopg
    from psycopg.rows import dict_row

    print(f"Target PostgreSQL: {redact_database_url(url)}")
    inserted: Dict[str, int] = {}
    skipped: Dict[str, int] = {}
    pg_counts: Dict[str, int] = {}
    missing_id_counts: Dict[str, int] = {}
    pg_hotspot_split = {"demo": 0, "live": 0}
    mismatches: List[str] = []

    with psycopg.connect(url, row_factory=dict_row, connect_timeout=15) as pg_conn:
        with pg_conn.cursor() as cur:
            for tbl in TABLE_ORDER:
                rows = snapshot["tables"][tbl]
                tbl_inserted = 0
                for cols, vals in rows:
                    col_sql = ", ".join(cols)
                    placeholders = ", ".join(["%s"] * len(cols))
                    cur.execute(
                        f"INSERT INTO public.{tbl} ({col_sql}) VALUES ({placeholders}) ON CONFLICT DO NOTHING",
                        vals,
                    )
                    tbl_inserted += max(0, cur.rowcount)
                inserted[tbl] = tbl_inserted
                skipped[tbl] = counts[tbl] - tbl_inserted

                cur.execute(f"SELECT COUNT(*) AS cnt FROM public.{tbl}")
                pg_counts[tbl] = cur.fetchone()["cnt"]

                ids = source_ids[tbl]
                if ids:
                    cur.execute(
                        f"SELECT COUNT(*) AS cnt FROM public.{tbl} WHERE id = ANY(%s::uuid[])",
                        (ids,),
                    )
                    present = cur.fetchone()["cnt"]
                    missing_id_counts[tbl] = len(ids) - present
                else:
                    missing_id_counts[tbl] = 0

                if pg_counts[tbl] < counts[tbl] or missing_id_counts[tbl] > 0:
                    mismatches.append(tbl)

            cur.execute("SELECT is_demo, COUNT(*) AS cnt FROM public.disaster_hotspots GROUP BY is_demo")
            for r in cur.fetchall():
                if r["is_demo"]:
                    pg_hotspot_split["demo"] = r["cnt"]
                else:
                    pg_hotspot_split["live"] = r["cnt"]

        hotspot_split_ok = (
            pg_hotspot_split["demo"] >= hotspot_split["demo"]
            and pg_hotspot_split["live"] >= hotspot_split["live"]
        )
        if not hotspot_split_ok and "disaster_hotspots" not in mismatches:
            mismatches.append("disaster_hotspots")

        if mismatches:
            pg_conn.rollback()
            print("\nABORTED & ROLLED BACK — parity check failed (no partial data committed).")
        else:
            pg_conn.commit()

    print("\nRow-count & UUID parity check (source SQLite vs. destination PostgreSQL):")
    for tbl in TABLE_ORDER:
        ok = tbl not in mismatches
        flag = "OK" if ok else "MISMATCH"
        print(
            f"  [{flag:8s}] {tbl:26s} sqlite={counts[tbl]:5d} | inserted={inserted[tbl]:5d} "
            f"| skipped={skipped[tbl]:5d} | missing_ids={missing_id_counts[tbl]:5d} | postgres={pg_counts[tbl]:5d}"
        )
    print(
        f"Hotspot split parity: sqlite DEMO={hotspot_split['demo']} LIVE={hotspot_split['live']} "
        f"| postgres DEMO={pg_hotspot_split['demo']} LIVE={pg_hotspot_split['live']}"
    )

    return {
        "dry_run": False,
        "migrated": len(mismatches) == 0,
        "source_counts": counts,
        "inserted_counts": inserted,
        "skipped_counts": skipped,
        "missing_id_counts": missing_id_counts,
        "postgres_counts": pg_counts,
        "hotspot_split": hotspot_split,
        "postgres_hotspot_split": pg_hotspot_split,
        "mismatches": mismatches,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Migrate CrisisGrid SQLite database to Supabase PostgreSQL (read-only source).")
    parser.add_argument("--sqlite-path", type=Path, default=settings.SQLITE_DB_PATH, help="Path to source SQLite DB")
    parser.add_argument("--database-url", type=str, default=None, help="Target PostgreSQL DATABASE_URL")
    parser.add_argument("--dry-run", action="store_true", help="Validate transforms without writing to PostgreSQL")
    parser.add_argument("--allow-missing-tables", action="store_true", help="Allow source SQLite DB missing any of the 15 tables")
    args = parser.parse_args()
    result = run_migration(
        sqlite_path=args.sqlite_path,
        database_url=args.database_url,
        dry_run=args.dry_run,
        allow_missing_tables=args.allow_missing_tables,
    )
    if not args.dry_run and not result.get("migrated"):
        sys.exit(1)


if __name__ == "__main__":
    main()
