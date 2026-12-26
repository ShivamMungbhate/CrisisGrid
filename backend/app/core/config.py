"""Centralized environment configuration for CrisisGrid backend."""
from __future__ import annotations

import os
import secrets
from pathlib import Path
from typing import List

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parents[2]
load_dotenv(BASE_DIR / ".env")


class Settings:
    APP_NAME: str = "CrisisGrid API"
    APP_VERSION: str = "1.0.0-mvp"
    APP_ENV: str = os.getenv("APP_ENV", "development")
    DEMO_MODE: bool = os.getenv("DEMO_MODE", "true").lower() in ("1", "true", "yes")

    CORS_ORIGINS: List[str] = [
        o.strip()
        for o in os.getenv(
            "CORS_ORIGINS",
            "http://localhost:3000,http://127.0.0.1:3000,http://localhost:3001",
        ).split(",")
        if o.strip()
    ]

    # Security: in production JWT_SECRET_KEY must be explicitly provided via env.
    _env_jwt_secret: str = os.getenv("JWT_SECRET_KEY", "").strip()
    JWT_SECRET_KEY: str = (
        _env_jwt_secret
        if _env_jwt_secret and _env_jwt_secret != "replace-with-strong-random-secret"
        else secrets.token_urlsafe(48)
    )
    JWT_ALGORITHM: str = "HS256"
    JWT_ACCESS_TOKEN_MINUTES: int = int(os.getenv("JWT_ACCESS_TOKEN_MINUTES", "480"))

    # Database
    DATABASE_MODE: str = os.getenv("DATABASE_MODE", "local_sqlite").lower()
    SQLITE_DB_PATH: Path = (BASE_DIR / os.getenv("SQLITE_DB_PATH", "./data/crisisgrid.db")).resolve()
    SUPABASE_URL: str = os.getenv("SUPABASE_URL", "").strip()
    SUPABASE_ANON_KEY: str = os.getenv("SUPABASE_ANON_KEY", "").strip()
    SUPABASE_SERVICE_ROLE_KEY: str = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "").strip()
    DATABASE_URL: str = os.getenv("DATABASE_URL", "").strip()
    # PostgreSQL bounded connection pool settings (ignored in local_sqlite mode).
    # Raw values are preserved here (no silent clamping) and validated strictly in adapter.validate_pool_config().
    # DB_POOL_CHECK_ON_CHECKOUT=true runs ConnectionPool.check_connection on every checkout to evict
    # stale/NAT-dropped sockets safely (+1 WAN round-trip per checkout; set false only behind a reliable local pooler).
    DB_POOL_MIN_SIZE: int = int(os.getenv("DB_POOL_MIN_SIZE", "1"))
    DB_POOL_MAX_SIZE: int = int(os.getenv("DB_POOL_MAX_SIZE", "8"))
    DB_POOL_TIMEOUT_SECONDS: float = float(os.getenv("DB_POOL_TIMEOUT_SECONDS", "15.0"))
    DB_CONNECT_TIMEOUT_SECONDS: int = int(os.getenv("DB_CONNECT_TIMEOUT_SECONDS", "10"))
    DB_POOL_MAX_IDLE_SECONDS: float = float(os.getenv("DB_POOL_MAX_IDLE_SECONDS", "300.0"))
    DB_POOL_MAX_LIFETIME_SECONDS: float = float(os.getenv("DB_POOL_MAX_LIFETIME_SECONDS", "1800.0"))
    DB_POOL_CHECK_ON_CHECKOUT: bool = os.getenv("DB_POOL_CHECK_ON_CHECKOUT", "true").lower() in ("1", "true", "yes")

    # Optional safe first-admin bootstrap
    BOOTSTRAP_ADMIN_EMAIL: str = os.getenv("BOOTSTRAP_ADMIN_EMAIL", "").strip()
    BOOTSTRAP_ADMIN_PASSWORD: str = os.getenv("BOOTSTRAP_ADMIN_PASSWORD", "").strip()
    BOOTSTRAP_ADMIN_NAME: str = os.getenv("BOOTSTRAP_ADMIN_NAME", "Command Administrator").strip()

    # AI
    ENABLE_TRANSFORMER_SIMILARITY: bool = (
        os.getenv("ENABLE_TRANSFORMER_SIMILARITY", "false").lower() in ("1", "true", "yes")
    )

    # Satellite adapters (NASA FIRMS credentials MUST stay server-side only)
    NASA_FIRMS_MAP_KEY: str = os.getenv("NASA_FIRMS_MAP_KEY", "").strip()
    NASA_FIRMS_SOURCE: str = os.getenv("NASA_FIRMS_SOURCE", "VIIRS_SNPP_NRT").strip()
    NASA_FIRMS_BBOX: str = os.getenv("NASA_FIRMS_BBOX", "89.7,24.1,96.0,28.0").strip()
    NASA_FIRMS_DAY_RANGE: int = max(1, min(5, int(os.getenv("NASA_FIRMS_DAY_RANGE", "2"))))
    SATELLITE_STALE_HOURS: float = float(os.getenv("SATELLITE_STALE_HOURS", "24"))
    HOTSPOT_CORRELATION_RADIUS_KM: float = float(os.getenv("HOTSPOT_CORRELATION_RADIUS_KM", "5.0"))
    HOTSPOT_CORRELATION_MAX_HOURS: float = float(os.getenv("HOTSPOT_CORRELATION_MAX_HOURS", "72"))
    CDSE_USERNAME: str = os.getenv("CDSE_USERNAME", "").strip()
    CDSE_PASSWORD: str = os.getenv("CDSE_PASSWORD", "").strip()
    BHUVAN_WMS_URL: str = os.getenv(
        "BHUVAN_WMS_URL", "https://bhuvan-vec1.nrsc.gov.in/bhuvan/wms"
    ).strip()

    # Uploads
    UPLOAD_DIR: Path = (BASE_DIR / os.getenv("UPLOAD_DIR", "./uploads")).resolve()
    MAX_UPLOAD_MB: int = int(os.getenv("MAX_UPLOAD_MB", "8"))
    ALLOWED_IMAGE_TYPES = {"image/jpeg", "image/png", "image/webp"}
    ALLOWED_IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp"}


settings = Settings()
settings.UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
settings.SQLITE_DB_PATH.parent.mkdir(parents=True, exist_ok=True)
