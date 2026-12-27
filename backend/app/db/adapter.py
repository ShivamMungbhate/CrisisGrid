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
import logging
import sqlite3
import threading
from contextlib import contextmanager
from datetime import date, datetime
from typing import Any, Dict, Iterator, List, Optional, Sequence
from urllib.parse import parse_qsl, quote, unquote, urlencode, urlparse, urlunparse
from uuid import UUID

from app.core.config import settings

logger = logging.getLogger("crisisgrid.db")

POSTGRES_MODES = {"postgres", "postgresql", "supabase"}
SQLITE_MODES = {"local_sqlite", "sqlite"}


class DatabaseConfigError(RuntimeError):
    """Raised when DATABASE_MODE is misconfigured or missing required credentials."""


class DatabaseUnavailableError(RuntimeError):
    """Raised on transient DB connectivity failures or pool acquisition timeouts (HTTP 503)."""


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

    def __init__(self, raw_conn: Any, dialect: str, pooled: bool = False) -> None:
        self._conn = raw_conn
        self.dialect = dialect
        self._pooled = pooled
        self._sp_counter = 0

    @property
    def is_postgres(self) -> bool:
        return self.dialect == "postgres"

    @property
    def is_pooled(self) -> bool:
        return self._pooled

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
        # Pooled connections are returned strictly by psycopg_pool's context manager.
        if self._pooled:
            return
        self._conn.close()


# ---------------------------------------------------------------------------
# Bounded PostgreSQL connection pool (psycopg_pool) — thread-safe singleton
# ---------------------------------------------------------------------------

_pg_pool: Any = None
_pg_pool_url: Optional[str] = None
_pg_pool_lock = threading.Lock()


_TRANSIENT_SQLSTATES = frozenset({"53300", "57P01", "57P02", "57P03"})
_TRANSIENT_CLASS_NAMES = frozenset(
    {"PoolTimeout", "PoolClosed", "ConnectionTimeout", "InterfaceError", "TooManyRequests"}
)


def _is_transient_pg_error(exc: Exception) -> bool:
    """Classify transient PostgreSQL connectivity / pool failures that should return HTTP 503.

    Checks SQLSTATE first (so e.g. 53300 too many clients is always transient and
    non-transient SQL errors like 23505/42P01 are never misclassified by message text).
    """
    sqlstate = getattr(exc, "sqlstate", None) or getattr(exc, "pgcode", None)
    if sqlstate:
        return sqlstate.startswith("08") or sqlstate in _TRANSIENT_SQLSTATES

    name = exc.__class__.__name__
    if name in _TRANSIENT_CLASS_NAMES:
        return True
    if name == "OperationalError":
        msg = str(exc).lower()
        return any(
            tok in msg
            for tok in (
                "timeout",
                "connection",
                "closed",
                "refused",
                "reset",
                "network",
                "ssl",
                "could not connect",
                "too many clients",
            )
        )
    return False


def validate_pool_config() -> Dict[str, Any]:
    """Validate PostgreSQL pool settings loudly without silent clamping."""
    min_size = settings.DB_POOL_MIN_SIZE
    max_size = settings.DB_POOL_MAX_SIZE
    pool_timeout = settings.DB_POOL_TIMEOUT_SECONDS
    connect_timeout = settings.DB_CONNECT_TIMEOUT_SECONDS
    max_idle = settings.DB_POOL_MAX_IDLE_SECONDS
    max_lifetime = settings.DB_POOL_MAX_LIFETIME_SECONDS
    check_on_checkout = bool(settings.DB_POOL_CHECK_ON_CHECKOUT)

    if isinstance(min_size, bool) or not isinstance(min_size, int) or min_size < 0:
        raise DatabaseConfigError(f"DB_POOL_MIN_SIZE must be an integer >= 0 (got {min_size!r}).")
    if isinstance(max_size, bool) or not isinstance(max_size, int) or max_size < 1:
        raise DatabaseConfigError(f"DB_POOL_MAX_SIZE must be an integer >= 1 (got {max_size!r}).")
    if min_size > max_size:
        raise DatabaseConfigError(
            f"DB_POOL_MIN_SIZE ({min_size}) cannot exceed DB_POOL_MAX_SIZE ({max_size})."
        )
    if pool_timeout <= 0:
        raise DatabaseConfigError(f"DB_POOL_TIMEOUT_SECONDS must be > 0 (got {pool_timeout!r}).")
    if connect_timeout <= 0:
        raise DatabaseConfigError(f"DB_CONNECT_TIMEOUT_SECONDS must be > 0 (got {connect_timeout!r}).")
    if max_idle <= 0:
        raise DatabaseConfigError(f"DB_POOL_MAX_IDLE_SECONDS must be > 0 (got {max_idle!r}).")
    if max_lifetime <= 0:
        raise DatabaseConfigError(f"DB_POOL_MAX_LIFETIME_SECONDS must be > 0 (got {max_lifetime!r}).")
    if max_idle > max_lifetime:
        raise DatabaseConfigError(
            f"DB_POOL_MAX_IDLE_SECONDS ({max_idle}) cannot exceed DB_POOL_MAX_LIFETIME_SECONDS ({max_lifetime})."
        )

    return {
        "min_size": min_size,
        "max_size": max_size,
        "pool_timeout": pool_timeout,
        "connect_timeout": connect_timeout,
        "max_idle": max_idle,
        "max_lifetime": max_lifetime,
        "check_on_checkout": check_on_checkout,
    }


def _create_and_register_pg_pool(
    mode: Optional[str] = None,
    database_url: Optional[str] = None,
    wait: bool = True,
) -> Any:
    """Create or return the active PostgreSQL ConnectionPool safely.

    Always returns the exact local pool reference created/matched under `_pg_pool_lock`
    (never rereads global `_pg_pool` unlocked). Releases `_pg_pool_lock` before calling
    `pool.wait()` so concurrent shutdown/init calls are never stalled. If `wait=True`
    fails, closes and clears the pool (when still current) and raises `DatabaseUnavailableError`.
    """
    global _pg_pool, _pg_pool_url
    cfg = validate_database_config(mode=mode, database_url=database_url)
    if cfg["dialect"] != "postgres":
        return None

    pool_cfg = validate_pool_config()

    try:
        from psycopg.rows import dict_row
        from psycopg_pool import ConnectionPool
    except ImportError as exc:
        raise DatabaseConfigError(
            "PostgreSQL pooling requires 'psycopg-pool'. Install with `pip install \"psycopg-pool>=3.2.0\"`."
        ) from exc

    target_url = cfg["database_url"]
    safe_url = redact_database_url(target_url)
    old_pool: Any = None
    created = False

    with _pg_pool_lock:
        existing = _pg_pool
        if existing is not None and _pg_pool_url == target_url and not existing.closed:
            return existing
        if existing is not None:
            old_pool = existing
            _pg_pool = None
            _pg_pool_url = None

        pool = ConnectionPool(
            conninfo=target_url,
            min_size=pool_cfg["min_size"],
            max_size=pool_cfg["max_size"],
            timeout=pool_cfg["pool_timeout"],
            max_idle=pool_cfg["max_idle"],
            max_lifetime=pool_cfg["max_lifetime"],
            check=ConnectionPool.check_connection if pool_cfg["check_on_checkout"] else None,
            kwargs={
                "row_factory": dict_row,
                "connect_timeout": pool_cfg["connect_timeout"],
                "autocommit": False,
            },
            open=True,
            name="crisisgrid_pg_pool",
        )
        _pg_pool = pool
        _pg_pool_url = target_url
        created = True

    if old_pool is not None:
        try:
            old_pool.close(timeout=5.0)
        except Exception:
            pass

    if created and wait and pool_cfg["min_size"] > 0:
        wait_timeout = max(pool_cfg["pool_timeout"], float(pool_cfg["connect_timeout"]))
        try:
            pool.wait(timeout=wait_timeout)
        except Exception as exc:
            with _pg_pool_lock:
                if _pg_pool is pool:
                    _pg_pool = None
                    _pg_pool_url = None
            try:
                pool.close(timeout=2.0)
            except Exception:
                pass
            # Probe once to surface the real underlying error (e.g. bad password vs. timeout)
            # instead of psycopg_pool's opaque "pool initialization incomplete".
            root_cause = ""
            try:
                import psycopg

                with psycopg.connect(
                    target_url,
                    connect_timeout=min(5, int(pool_cfg["connect_timeout"])),
                    autocommit=True,
                ) as probe:
                    probe.execute("SELECT 1")
            except Exception as probe_exc:
                msg = str(probe_exc).splitlines()[0]
                parsed_pw = urlparse(target_url).password or ""
                for secret in (parsed_pw, unquote(parsed_pw)):
                    if secret:
                        msg = msg.replace(secret, "[REDACTED]")
                root_cause = f" | root_cause={probe_exc.__class__.__name__}: {msg}"
            raise DatabaseUnavailableError(
                f"PostgreSQL pool initial warm-up failed ({safe_url}): {exc}{root_cause}"
            ) from exc

    if created:
        logger.info(
            "PostgreSQL connection pool initialized "
            "(min_size=%d, max_size=%d, pool_timeout=%.1fs, connect_timeout=%ds, "
            "check_on_checkout=%s, target=%s)",
            pool_cfg["min_size"],
            pool_cfg["max_size"],
            pool_cfg["pool_timeout"],
            pool_cfg["connect_timeout"],
            pool_cfg["check_on_checkout"],
            safe_url,
        )
    return pool


def init_db_pool(
    mode: Optional[str] = None,
    database_url: Optional[str] = None,
    wait: bool = True,
) -> bool:
    """Initialize the bounded PostgreSQL connection pool if running in Postgres mode.

    No-op in `local_sqlite` mode (returns False). Raises `DatabaseConfigError` for
    invalid configuration or `DatabaseUnavailableError` if initial warm-up fails
    (closing and clearing the failed pool so no unusable global pool remains).
    """
    return _create_and_register_pg_pool(mode=mode, database_url=database_url, wait=wait) is not None


def _get_pg_pool(mode: Optional[str] = None, database_url: Optional[str] = None) -> Any:
    """Return an active PostgreSQL ConnectionPool reference without TOCTOU races."""
    cfg = validate_database_config(mode=mode, database_url=database_url)
    target_url = cfg["database_url"]
    with _pg_pool_lock:
        pool = _pg_pool
        if pool is not None and _pg_pool_url == target_url and not pool.closed:
            return pool
    return _create_and_register_pg_pool(mode=mode, database_url=database_url, wait=False)


def close_db_pool(timeout: float = 5.0) -> None:
    """Cleanly close the PostgreSQL connection pool (idempotent; no-op in SQLite mode)."""
    global _pg_pool, _pg_pool_url
    with _pg_pool_lock:
        pool = _pg_pool
        _pg_pool = None
        _pg_pool_url = None
    if pool is not None:
        try:
            pool.close(timeout=timeout)
            logger.info("PostgreSQL connection pool closed cleanly.")
        except Exception as exc:
            logger.warning("Error closing PostgreSQL connection pool: %s", exc)


def get_pool_stats() -> Dict[str, Any]:
    """Return non-sensitive pool statistics for diagnostics and tests."""
    pool = _pg_pool
    if pool is None or pool.closed:
        return {"enabled": False, "dialect": get_dialect(), "stats": {}}
    return {"enabled": True, "dialect": "postgres", "stats": dict(pool.get_stats())}


def open_connection(mode: Optional[str] = None, database_url: Optional[str] = None) -> DbConnection:
    """Open a new standalone DB connection (outside the pool; fail-fast for PostgreSQL)."""
    cfg = validate_database_config(mode=mode, database_url=database_url)
    if cfg["dialect"] == "sqlite":
        conn = sqlite3.connect(str(settings.SQLITE_DB_PATH), timeout=15.0, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        conn.execute("PRAGMA journal_mode = WAL;")
        return DbConnection(conn, "sqlite", pooled=False)

    import psycopg
    from psycopg.rows import dict_row

    try:
        conn = psycopg.connect(
            cfg["database_url"],
            row_factory=dict_row,
            connect_timeout=settings.DB_CONNECT_TIMEOUT_SECONDS,
            autocommit=False,
        )
        return DbConnection(conn, "postgres", pooled=False)
    except Exception as exc:
        safe_url = redact_database_url(cfg["database_url"])
        if _is_transient_pg_error(exc):
            raise DatabaseUnavailableError(
                f"PostgreSQL database temporarily unavailable ({safe_url}): {exc}"
            ) from exc
        raise DatabaseConfigError(
            f"Failed to connect to PostgreSQL database ({safe_url}): {exc}"
        ) from exc


@contextmanager
def get_db() -> Iterator[DbConnection]:
    """Yield a transactional DB connection (pooled on PostgreSQL, standalone on SQLite)."""
    cfg = validate_database_config()
    if cfg["dialect"] == "sqlite":
        conn = sqlite3.connect(str(settings.SQLITE_DB_PATH), timeout=15.0, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        conn.execute("PRAGMA journal_mode = WAL;")
        wrapped = DbConnection(conn, "sqlite", pooled=False)
        try:
            yield wrapped
            wrapped.commit()
        except Exception:
            try:
                wrapped.rollback()
            except Exception:
                pass
            raise
        finally:
            wrapped.close()
        return

    safe_url = redact_database_url(cfg["database_url"])
    pool = _get_pg_pool()
    try:
        cm = pool.connection(timeout=settings.DB_POOL_TIMEOUT_SECONDS)
        raw_conn = cm.__enter__()
    except Exception as exc:
        if _is_transient_pg_error(exc):
            raise DatabaseUnavailableError(
                f"PostgreSQL pool acquisition failed ({safe_url}): {exc}"
            ) from exc
        raise DatabaseConfigError(
            f"Failed to acquire PostgreSQL connection ({safe_url}): {exc}"
        ) from exc

    wrapped = DbConnection(raw_conn, "postgres", pooled=True)
    exc_info = (None, None, None)
    try:
        yield wrapped
        wrapped.commit()
    except BaseException as exc:
        exc_info = (type(exc), exc, exc.__traceback__)
        try:
            wrapped.rollback()
        except Exception:
            pass
        if isinstance(exc, Exception) and _is_transient_pg_error(exc):
            raise DatabaseUnavailableError(
                f"PostgreSQL connection interrupted ({safe_url}): {exc}"
            ) from exc
        raise
    finally:
        cm.__exit__(*exc_info)
