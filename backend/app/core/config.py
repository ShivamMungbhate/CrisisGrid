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

    # Optional safe first-admin bootstrap
    BOOTSTRAP_ADMIN_EMAIL: str = os.getenv("BOOTSTRAP_ADMIN_EMAIL", "").strip()
    BOOTSTRAP_ADMIN_PASSWORD: str = os.getenv("BOOTSTRAP_ADMIN_PASSWORD", "").strip()
    BOOTSTRAP_ADMIN_NAME: str = os.getenv("BOOTSTRAP_ADMIN_NAME", "Command Administrator").strip()

    # AI
    ENABLE_TRANSFORMER_SIMILARITY: bool = (
        os.getenv("ENABLE_TRANSFORMER_SIMILARITY", "false").lower() in ("1", "true", "yes")
    )

    # Satellite adapters
    NASA_FIRMS_MAP_KEY: str = os.getenv("NASA_FIRMS_MAP_KEY", "").strip()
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
