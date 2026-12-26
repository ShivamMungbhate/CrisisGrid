"""CrisisGrid FastAPI Application Entrypoint."""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.routers import analytics, auth, incidents, satellite, shelters, system, teams
from app.core.config import settings
from app.db.adapter import DatabaseUnavailableError
from app.db.database import close_db_pool, init_db, init_db_pool
from app.db.seed import bootstrap_admin_from_env, seed_demo_data

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
logger = logging.getLogger("crisisgrid")


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Initializing CrisisGrid database (mode=%s, demo_mode=%s)...", settings.DATABASE_MODE, settings.DEMO_MODE)
    try:
        init_db_pool()
        init_db()
        bootstrap_admin_from_env()
        if settings.DEMO_MODE:
            res = seed_demo_data(force_reset=False)
            logger.info("Demo seed check: %s", res)
        yield
    finally:
        close_db_pool()
        logger.info("CrisisGrid API shutting down.")


app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description=(
        "AI-powered disaster response, geospatial intelligence and relief coordination "
        "decision-support platform. All AI outputs require human verification."
    ),
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(DatabaseUnavailableError)
async def database_unavailable_handler(request: Request, exc: DatabaseUnavailableError):
    # Backend log keeps redacted diagnostic details; client receives generic 503 only.
    logger.warning("Database temporarily unavailable on %s %s: %s", request.method, request.url.path, exc)
    return JSONResponse(
        status_code=503,
        headers={"Retry-After": "2"},
        content={"detail": "Database is temporarily unavailable. Please retry in a moment."},
    )


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    logger.exception("Unhandled error on %s %s", request.method, request.url.path)
    return JSONResponse(
        status_code=500,
        content={"detail": "An internal server error occurred. Please check server logs."},
    )


API_PREFIX = "/api/v1"
app.include_router(auth.router, prefix=API_PREFIX)
app.include_router(incidents.router, prefix=API_PREFIX)
app.include_router(teams.router, prefix=API_PREFIX)
app.include_router(shelters.router, prefix=API_PREFIX)
app.include_router(satellite.router, prefix=API_PREFIX)
app.include_router(analytics.router, prefix=API_PREFIX)
app.include_router(system.router, prefix=API_PREFIX)


@app.get("/")
def root():
    return {
        "name": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "docs": "/docs",
        "health": f"{API_PREFIX}/health",
        "notice": "Decision-support system only. Human verification required for critical actions.",
    }
