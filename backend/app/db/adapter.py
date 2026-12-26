"""Dual-engine database abstraction supporting SQLite (local dev) and PostgreSQL/Supabase.

Design goals:
  - SQLite (`DATABASE_MODE=local_sqlite`) remains the default for local development.
  - PostgreSQL (`DATABASE_MODE=postgres` or `supabase`) MUST fail clearly with
    `DatabaseConfigError` if `DATABASE_URL` or `psycopg` is missing. Never silently
    falls back to SQLite.
  - Uniform `execute(sql, params)` interface returning dict-like rows (`row["col"]`,
    `dict(row)`) and raising `UniqueConstraintError` on unique/integrity violations.
  - Preserves existing FastAPI JWT + bcrypt authentication, RBAC, and API contracts.
"""
from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import date, datetime
from typing import Any, Dict, Iterator, List, Optional, Sequence
from urllib.parse import parse_qsl, quote, urlencode, urlparse, urlunparse
from uuid import UUID

from app.core.config import settings

POSTGRES_MODES = {"postgres", "postgresql", "supabase"}
SQLITE_MODES = {"local_sqlite", "sqlite"}


class DatabaseConfigError(RuntimeError):
    """Raised when DATABASE_MODE is misconfigured or missing required credentials."""


class UniqueConstraintError(RuntimeError):
    """Database-agnostic unique/integrity constraint violation."""


def get_dialect(mode: Optional[str] = None) -> str:
    resolved = (mode if mode is not None else settings.DATABASE_MODE).strip().lower()
    if resolved in POSTGRES_MODES:
        return "postgres"
    if resolved in SQLITE_MODES:
        return "sqlite"
    raise DatabaseConfigError(
        f"Unsupported DATABASE_MODE='{resolved}'. Use 'local_sqlite', 'postgres', or 'supabase'."
    )


def is_postgres_mode(mode: Optional[str] = None) -> bool:
    return get_dialect(mode) == "postgres"


def validate_database_config(
    mode: Optional[str] = None,
    database_url: Optional[str] = None,
) -> Dict[str, Any]:
    """Validate database settings loudly — never silently fall back to SQLite."""
    dialect = get_dialect(mode)
    if dialect == "sqlite":
        return {"dialect": "sqlite", "db_path": str(settings.SQLITE_DB_PATH)}

    effective_mode = mode if mode is not None else settings.DATABASE_MODE
    url = (database_url if database_url is not None else settings.DATABASE_URL).strip()
    if not url:
        raise DatabaseConfigError(
            f"DATABASE_MODE='{effective_mode}' requires DATABASE_URL to be set in the "
            "backend environment. Refusing to fall back to SQLite."
        )
    parsed = urlparse(url)
    if parsed.scheme not in ("postgres", "postgresql"):
        raise DatabaseConfigError(
            f"DATABASE_URL must use 'postgres://' or 'postgresql://' scheme (got '{parsed.scheme or 'empty'}')."
        )
    try:
        import psycopg  # noqa: F401
    except ImportError as exc:
        raise DatabaseConfigError(
            "PostgreSQL mode requires 'psycopg' (v3). Install with `pip install \"psycopg[binary]>=3.2.0\"`."
        ) from exc

    return {"dialect": "postgres", "database_url": ensure_sslmode(url)}


def ensure_sslmode(database_url: str) -> str:
    """Enforce sslmode=require for hosted Supabase URLs when sslmode is not explicitly set."""
    parsed = urlparse(database_url)
    host = (parsed.hostname or "").lower()
    if "supabase.co" not in host and "supabase.com" not in host:
        return database_url
    query = dict(parse_qsl(parsed.query, keep_blank_values=True))
    if "sslmode" not in query:
        query["sslmode"] = "require"
        return urlunparse(parsed._replace(query=urlencode(query)))
    return database_url


def redact_database_url(database_url: str) -> str:
    """Redact credentials from a DATABASE_URL before logging or raising errors."""
    if not database_url:
        return ""
    try:
        parsed = urlparse(database_url)
        netloc = parsed.netloc
        if parsed.username is not None or parsed.password is not None:
            host = parsed.hostname or ""
            if ":" in host and not host.startswith("["):
                host = f"[{host}]"
            port = f":{parsed.port}" if parsed.port is not None else ""
            user = quote(parsed.username or "", safe="")
            netloc = f"{user}:[REDACTED]@{host}{port}"
        query_items = parse_qsl(parsed.query, keep_blank_values=True)
        redacted_query = urlencode(
            [(k, "[REDACTED]" if k.lower() in ("password", "pass", "pwd") else v) for k, v in query_items]
        )
        return urlunparse(parsed._replace(netloc=netloc, query=redacted_query))
    except Exception:
        return "[REDACTED_DATABASE_URL]"


def adapt_placeholders(sql: str, dialect: str) -> str:
    """Convert `?` parameter markers to `%s` for PostgreSQL safely.

    Ignores `?` inside single-quoted string literals, double-quoted identifiers,
    and `--` / `/* ... */` SQL comments. Escapes literal `%` to `%%` for psycopg.
    """
    if dialect != "postgres":
        return sql

    out: List[str] = []
    i = 0
    n = len(sql)
    in_single = False
    in_double = False
    in_line_comment = False
    in_block_comment = False

    while i < n:
        ch = sql[i]
        nxt = sql[i + 1] if i + 1 < n else ""

        if in_line_comment:
            out.append(ch)
            if ch == "\n":
                in_line_comment = False
            i += 1
            continue

        if in_block_comment:
            out.append(ch)
            if ch == "*" and nxt == "/":
                out.append("/")
                in_block_comment = False
                i += 2
                continue
            i += 1
            continue

        if in_single:
            out.append("%%" if ch == "%" else ch)
            if ch == "'":
                if nxt == "'":
                    out.append("'")
                    i += 2
                    continue
                in_single = False
            i += 1
            continue

        if in_double:
            out.append("%%" if ch == "%" else ch)
            if ch == '"':
                if nxt == '"':
                    out.append('"')
                    i += 2
                    continue
                in_double = False
            i += 1
            continue

        if ch == "-" and nxt == "-":
            out.append("--")
            in_line_comment = True
            i += 2
            continue
        if ch == "/" and nxt == "*":
            out.append("/*")
            in_block_comment = True
            i += 2
            continue
        if ch == "'":
            in_single = True
            out.append(ch)
            i += 1
            continue
        if ch == '"':
            in_double = True
            out.append(ch)
            i += 1
            continue
        if ch == "%":
            out.append("%%")
            i += 1
            continue
        if ch == "?":
            out.append("%s")
            i += 1
            continue

        out.append(ch)
        i += 1

    return "".join(out)


# ---------------------------------------------------------------------------
# Dialect conversion helpers (used cleanly by routers & services in Stage 2)
# ---------------------------------------------------------------------------

def bool_param(value: Any, dialect: Optional[str] = None) -> Any:
    d = dialect or get_dialect()
    return bool(value) if d == "postgres" else (1 if value else 0)


def json_param(value: Any) -> str:
    return json.dumps(value if value is not None else {})


def json_value(value: Any, default: Any = None) -> Any:
    if value is None:
        return {} if default is None else default
    if isinstance(value, (dict, list)):
        return value
    try:
        return json.loads(value)
    except (TypeError, ValueError):
        return {} if default is None else default


def array_param(value: Optional[Sequence[str]], dialect: Optional[str] = None) -> Any:
    items = list(value or [])
    d = dialect or get_dialect()
    return items if d == "postgres" else json.dumps(items)


def array_value(value: Any) -> List[str]:
    if value is None:
        return []
    if isinstance(value, list):
        return [str(v) for v in value]
    if isinstance(value, tuple):
        return [str(v) for v in value]
    try:
        parsed = json.loads(value)
        return [str(v) for v in parsed] if isinstance(parsed, list) else []
    except (TypeError, ValueError):
        return []


def iso_value(value: Any) -> Optional[str]:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.isoformat()
    return str(value)


def str_value(value: Any) -> Optional[str]:
    if value is None:
        return None
    if isinstance(value, UUID):
        return str(value)
    return str(value)


def like_op(dialect: Optional[str] = None) -> str:
    return "ILIKE" if (dialect or get_dialect()) == "postgres" else "LIKE"


def normalize_row(row: Any) -> Optional[Dict[str, Any]]:
    """Convert SQLite Row or Postgres dict_row into a JSON-safe Python dict."""
    if row is None:
        return None
    data = dict(row)
    for k, v in data.items():
        if isinstance(v, datetime):
            data[k] = v.isoformat()
        elif isinstance(v, date):
            data[k] = v.isoformat()
        elif isinstance(v, UUID):
            data[k] = str(v)
    return data


# Column name helpers where SQLite uses *_json and Postgres uses native text[] / jsonb
def col_capabilities(dialect: Optional[str] = None) -> str:
    return "capabilities" if (dialect or get_dialect()) == "postgres" else "capabilities_json"


def col_facilities(dialect: Optional[str] = None) -> str:
    return "facilities" if (dialect or get_dialect()) == "postgres" else "facilities_json"


def col_geojson(dialect: Optional[str] = None) -> str:
    return "geojson" if (dialect or get_dialect()) == "postgres" else "geojson_json"


# ---------------------------------------------------------------------------
# Unified connection wrapper
# ---------------------------------------------------------------------------

class DbCursor:
    """Thin cursor wrapper normalizing row dictionaries across SQLite and psycopg v3."""

    def __init__(self, raw_cursor: Any, dialect: str) -> None:
        self._cur = raw_cursor
        self.dialect = dialect

    def fetchone(self) -> Optional[Dict[str, Any]]:
        row = self._cur.fetchone()
        return normalize_row(row) if self.dialect == "postgres" else row

    def fetchall(self) -> List[Any]:
        rows = self._cur.fetchall()
        if self.dialect == "postgres":
            return [normalize_row(r) for r in rows]
        return rows

    @property
    def rowcount(self) -> int:
        return self._cur.rowcount

    def close(self) -> None:
        try:
            self._cur.close()
        except Exception:
            pass

    def __enter__(self) -> "DbCursor":
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        self.close()


class DbConnection:
    """Unified synchronous DB connection used by FastAPI endpoints and services."""

    def __init__(self, raw_conn: Any, dialect: str) -> None:
        self._conn = raw_conn
        self.dialect = dialect
        self._sp_counter = 0

    @property
    def is_postgres(self) -> bool:
        return self.dialect == "postgres"

    @contextmanager
    def savepoint(self, name: Optional[str] = None) -> Iterator[None]:
        """Run a nested unit of work inside a SQL SAVEPOINT.

        Critical on PostgreSQL: catching a UniqueViolation inside an open transaction
        without a SAVEPOINT leaves the connection in InFailedSqlTransaction (25P02).
        """
        self._sp_counter += 1
        sp_name = name or f"cg_sp_{self._sp_counter}"
        self._conn.execute(f"SAVEPOINT {sp_name}")
        try:
            yield
            self._conn.execute(f"RELEASE SAVEPOINT {sp_name}")
        except Exception:
            self._conn.execute(f"ROLLBACK TO SAVEPOINT {sp_name}")
            self._conn.execute(f"RELEASE SAVEPOINT {sp_name}")
            raise

    def execute(self, sql: str, params: Optional[Sequence[Any]] = None) -> DbCursor:
        adapted_sql = adapt_placeholders(sql, self.dialect)
        bound = tuple(params) if params is not None else ()
        try:
            cur = self._conn.execute(adapted_sql, bound)
            return DbCursor(cur, self.dialect)
        except sqlite3.IntegrityError as exc:
            msg = str(exc).upper()
            if "UNIQUE CONSTRAINT FAILED" in msg or "PRIMARY KEY CONSTRAINT FAILED" in msg:
                raise UniqueConstraintError(str(exc)) from exc
            raise
        except Exception as exc:
            # Map psycopg UniqueViolation (SQLSTATE 23505) without requiring psycopg import on SQLite.
            # Do NOT mask NOT NULL / CHECK / FOREIGN KEY violations as duplicate-key errors.
            if self.dialect == "postgres" and (
                exc.__class__.__name__ == "UniqueViolation"
                or getattr(exc, "sqlstate", None) == "23505"
                or getattr(exc, "pgcode", None) == "23505"
            ):
                raise UniqueConstraintError(str(exc)) from exc
            raise

    def executescript(self, sql: str) -> None:
        if self.dialect == "sqlite":
            self._conn.executescript(sql)
        else:
            cur = self._conn.execute(sql)
            try:
                cur.close()
            except Exception:
                pass

    def commit(self) -> None:
        self._conn.commit()

    def rollback(self) -> None:
        self._conn.rollback()

    def close(self) -> None:
        self._conn.close()


def open_connection(mode: Optional[str] = None, database_url: Optional[str] = None) -> DbConnection:
    """Open a new DB connection for the configured mode (fail-fast for PostgreSQL)."""
    cfg = validate_database_config(mode=mode, database_url=database_url)
    if cfg["dialect"] == "sqlite":
        conn = sqlite3.connect(str(settings.SQLITE_DB_PATH), timeout=15.0, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        conn.execute("PRAGMA journal_mode = WAL;")
        return DbConnection(conn, "sqlite")

    import psycopg
    from psycopg.rows import dict_row

    try:
        conn = psycopg.connect(
            cfg["database_url"],
            row_factory=dict_row,
            connect_timeout=10,
            autocommit=False,
        )
        return DbConnection(conn, "postgres")
    except Exception as exc:
        safe_url = redact_database_url(cfg["database_url"])
        raise DatabaseConfigError(
            f"Failed to connect to PostgreSQL database ({safe_url}): {exc}"
        ) from exc


@contextmanager
def get_db() -> Iterator[DbConnection]:
    conn = open_connection()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
