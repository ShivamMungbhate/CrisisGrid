# CrisisGrid — AI-Powered Disaster Response & Geospatial Intelligence Platform

An end-to-end disaster response, geospatial intelligence, and relief coordination platform built for emergency management authorities, rescue teams, shelter coordinators, and affected citizens.

> **Decision-Support Disclaimer:** CrisisGrid assists human emergency managers with structured triage, duplicate flagging, and satellite proximity awareness. It **never** autonomously dispatches rescue teams, confirms incidents from satellite detections, or deletes potential duplicate reports. All AI and satellite outputs require human verification.

---

## Live Deployment

| Service | Host | Live URL |
| :--- | :--- | :--- |
| **Web Application (Frontend)** | Vercel (Next.js 14 App Router) | https://crisis-grid-pink.vercel.app |
| **REST API (Backend)** | Render (FastAPI + Uvicorn) | https://crisisgrid-fuvc.onrender.com |
| **API Health Check** | Render → Supabase | https://crisis-grid-pink.vercel.app/api/v1/health |
| **API Docs (Swagger)** | Render | https://crisisgrid-fuvc.onrender.com/docs |
| **Database** | Supabase | PostgreSQL `17.12` + PostGIS `3.3.7` |
| **Source Code** | GitHub | https://github.com/ShivamMungbhate/CrisisGrid |

> *Note:* The Render backend runs on a free instance, so the first request after ~15 minutes of inactivity may take **30–60 seconds** to wake up.

---

## Key Features & Modules

### 1. Public Citizen Portal (`/report`, `/track`)
- No login required to submit an emergency report (`CG-2026-XXXX` tracking code).
- Mobile-first form with category, description, people affected, urgent flags (trapped / medical / food & water), optional photo upload (JPEG/PNG/WebP), browser GPS capture (never fabricated), and manual Leaflet map pin selection.
- Public status tracker (`/track`) shows lifecycle progress while strictly hiding `reporter_name`, `reporter_contact`, `internal_notes`, and private AI metadata.

### 2. AI Emergency Intelligence Engine
- **Classification:** Scikit-learn TF-IDF + Logistic Regression baseline classifier (`baseline_tfidf_logreg_v1`) with category confidence and top predictions.
- **Explainable Priority Scoring:** Transparent 0–100 score recommending `critical`, `high`, `medium`, or `low` with explicit factor breakdowns; administrators can override with a recorded reason.
- **Duplicate Detection:** Combines text similarity (TF-IDF cosine; optional `sentence-transformers` behind `ENABLE_TRANSFORMER_SIMILARITY=true`), Haversine distance, time proximity, and OpenCV perceptual image hashing (`dHash`). Flags matches for human review and **never auto-deletes**.
- **Structured Summary:** Database-backed concise summaries with zero hallucinated facts.

### 3. Live Satellite & Geospatial Intelligence (`/command/map`)
- **Interactive Leaflet Map:** Dark-ops, Street (OpenStreetMap), and Satellite basemaps with toggleable layers for citizen incidents, flood extent polygons, fire/thermal hotspots, rescue teams, shelters, and reference facilities.
- **NASA FIRMS Integration (Live):** Server-side ingestion from NASA FIRMS (`VIIRS_NOAA20_NRT`) using backend-only `NASA_FIRMS_MAP_KEY`, with UTC timestamp normalization, categorical/numeric confidence mapping, staleness detection computed from **actual acquisition time**, secret redaction, and atomic `ON CONFLICT (external_key) DO NOTHING` deduplication.
- **Strict Live vs. Demo Separation:** Live satellite observations (`is_demo=false`, e.g., **334** NOAA-20 thermal anomalies) are stored, counted, and visually separated from simulated demo overlays (`is_demo=true`, **6** demo hotspots) and labeled as *unverified satellite thermal anomalies*, never confirmed fires.
- **Advisory Spatial Correlation:** PostGIS `ST_DWithin` / `ST_Distance` on `geography(Point, 4326)` in PostgreSQL mode (with GIST index support) and Haversine fallback in SQLite mode — powers both `/api/v1/satellite/correlations` and `/api/v1/satellite/correlations/incident/{id}`. Strictly advisory; never modifies incident status, priority, or assignments.
- **Modular Provider Adapters:** Ready-to-configure adapters for Copernicus Sentinel-1 / Sentinel-2 (CDSE) and ISRO/NRSC Bhuvan OGC WMS.

### 4. Command Centre, Operations & Analytics
- **Command Overview (`/command`):** Compact KPIs, interactive map, live priority queue, team availability, shelter occupancy, and resource shortage alerts visible above the fold on desktop.
- **Incident Management (`/command/incidents`):** Priority-first queue with filters, search (`ILIKE` on Postgres), dossier panel, AI explanation, nearby hotspot proximity panel, human verification, priority override, internal notes, and human-approved dispatch.
- **Rescue Team Portal (`/command/teams`, `/rescue`):** Admin team management and field-team portal scoped to assigned incidents with progress updates, field notes, active browser GPS updates, and resolution workflow.
- **Shelters & Relief Inventory (`/command/shelters`):** Capacity/occupancy tracking, incoming/distributed/adjustment stock transactions, automated low-stock alerts, and clearly labeled consumption estimates.
- **Analytics & Audit Logs (`/command/analytics`, `/command/audit`):** Recharts dashboards with date/category/priority/status/district filters, CSV export, and append-only administrative audit logs.

---

## Tech Stack

- **Frontend:** Next.js 14 (App Router), React, TypeScript, Tailwind CSS, Lucide React, Framer Motion, Recharts, Leaflet / React Leaflet
- **Backend:** Python 3, FastAPI, Uvicorn, Pydantic, PyJWT, bcrypt, httpx, Scikit-learn, NumPy, OpenCV (headless), `psycopg` (v3), `psycopg_pool`
- **Database:**
  - **Production:** Supabase PostgreSQL `17.12` + PostGIS `3.3.7` (bounded `psycopg_pool.ConnectionPool`, `sslmode=require`, HTTP `503` on transient connectivity/pool failures)
  - **Local Dev Fallback:** SQLite (`DATABASE_MODE=local_sqlite`, WAL mode, foreign keys enabled)
- **Deployment:** Vercel (frontend proxy via `BACKEND_INTERNAL_URL`) + Render (FastAPI backend) + Supabase (managed PostgreSQL + PostGIS)

---

## Architecture & Project Structure

```text
CrisisGrid/
├── backend/
│   ├── app/
│   │   ├── api/routers/               # auth, incidents, teams, shelters, satellite, analytics, system
│   │   ├── core/                      # env config, bcrypt/JWT auth, RBAC, rate limit, audit helpers
│   │   ├── db/
│   │   │   ├── adapter.py             # Dual-engine SQLite/PostgreSQL adapter + psycopg_pool + 503 error mapping
│   │   │   ├── database.py            # SQLite schema mirror + Postgres migration verification
│   │   │   └── seed.py                # Idempotent Assam Flood 2026 demo scenario
│   │   ├── schemas/                   # Pydantic request/response models
│   │   └── services/
│   │       ├── ai/                    # TF-IDF+LogReg classifier, duplicate detector, priority scorer, summary
│   │       └── satellite/             # NASA FIRMS, FIRMS sync, PostGIS/Haversine correlation, CDSE, Bhuvan
│   ├── scripts/
│   │   ├── migrate_sqlite_to_postgres.py  # Read-only SQLite -> Postgres migrator w/ UUID & split parity checks
│   │   ├── test_db_adapter.py         # Dual-engine, SQLSTATE, pool exhaustion/race & optional live PG tests
│   │   ├── test_firms_correlation.py  # FIRMS parsing, redaction, dedup, staleness, correlation & RBAC tests
│   │   ├── e2e_test.py                # End-to-end citizen-report -> verify -> dispatch -> resolve -> RBAC suite
│   │   └── smoke_test.py              # Quick DB + AI triage smoke check
│   └── requirements.txt
├── frontend/
│   ├── next.config.mjs                # /api/v1/* rewrite proxy via BACKEND_INTERNAL_URL
│   └── src/
│       ├── app/
│       │   ├── page.tsx               # Landing hub
│       │   ├── report/                # Public citizen reporting portal
│       │   ├── track/                 # Public tracking portal
│       │   ├── login/                 # Role-based sign in
│       │   ├── rescue/                # Rescue team field operations portal
│       │   └── command/               # Overview, /incidents, /map, /teams, /shelters, /analytics, /audit
│       ├── components/                # CommandShell, CrisisMap, LocationPickerMap, AuthContext, Badges
│       └── lib/                       # API client, TypeScript types, helpers
├── supabase/
│   └── migrations/
│       ├── 001_initial_schema.sql     # 15 core tables, UUIDs, PostGIS geography(Point, 4326), GIST, initial RLS
│       ├── 002_firms_external_key.sql # Additive external_key & unique partial index for FIRMS dedup
│       └── 003_postgis_triggers_rls_fks.sql  # Sync triggers, backfill, FKs, search_path hardening, least-privilege RLS, append-only audit triggers
└── render.yaml                        # Render web service blueprint
```

---

## Database Schema & Security Design

15 relational tables with UUID primary keys, strict constraints, PostGIS `geography(Point, 4326)` columns, and GIST spatial indexes:

`profiles`, `rescue_teams`, `shelters`, `team_members`, `incidents`, `incident_attachments`, `incident_ai_analysis`, `team_assignments`, `shelter_resources`, `resource_transactions`, `incident_status_history`, `notifications`, `satellite_observations`, `disaster_hotspots`, `audit_logs`.

Key database & API safeguards:
- **Strict Separation:** Citizen-submitted fields, AI analysis (`incident_ai_analysis`), satellite observations/hotspots, and human-verified fields remain separated.
- **Role-Based Access Control (RBAC):** FastAPI JWT + bcrypt authentication (`admin`, `rescue_member`, `shelter_manager`, `citizen`) enforced on backend endpoints and mirrored in Supabase RLS policies.
- **Hardened PostgreSQL Functions & FKs (`003`):**
  - `public.current_user_role()` (`SECURITY DEFINER`) pinned to `SET search_path = public, pg_temp`.
  - `audit_logs` protected by append-only triggers blocking `UPDATE`, `DELETE`, and `TRUNCATE`.
  - `fk_audit_logs_actor` uses `ON DELETE RESTRICT` (profiles with audit history cannot be hard-deleted; use soft deactivation `is_active = false`).
  - Orphan pre-checks before adding `fk_profiles_assigned_team` and `fk_profiles_assigned_shelter`.
- **Connection Reliability:** Bounded `psycopg_pool.ConnectionPool` with lock-safe initialization/shutdown, SQLSTATE-aware transient error classification (`08*`, `53300`, `57P01`–`57P03`, `InterfaceError`, `PoolTimeout`, `PoolClosed`), redacted logs, and **HTTP `503 Service Unavailable`** responses (`Retry-After: 2`) without leaking credentials or internal stack traces.
- **Migration Safety:** `migrate_sqlite_to_postgres.py` opens SQLite strictly read-only (`?mode=ro`), loads tables in FK dependency order (`rescue_teams` & `shelters` before `profiles`), verifies row counts + exact UUID presence + `demo`/`live` hotspot split inside the transaction, and rolls back automatically on any mismatch.

---

## Local Development

### 1. Backend (FastAPI — defaults to `local_sqlite`)
```bash
cd backend
python -m pip install -r requirements.txt
cp .env.example .env
python -m uvicorn app.main:app --reload --port 8000
```
API docs: `http://localhost:8000/docs`

### 2. Frontend (Next.js)
```bash
cd frontend
npm install
npm run dev
```
Open: `http://localhost:3000`

### Local Demonstration Accounts (`DEMO_MODE=true` only — never use in production)
| Role | Email | Password |
| :--- | :--- | :--- |
| Administrator | `admin@crisisgrid.demo` | `DemoAdmin#2026` |
| Rescue Team Member (`NDRF-A1`) | `rescue@crisisgrid.demo` | `DemoRescue#2026` |
| Shelter Manager (`SHL-01`) | `shelter@crisisgrid.demo` | `DemoShelter#2026` |

> Seeded records represent the **Simulated 2026 Brahmaputra Valley Flood Exercise (Kamrup & Assam corridor, India)** and carry explicit `DEMO DATA` labels.

---

## Testing & Verification

Run backend tests against an isolated temporary SQLite DB (leaving any local DB untouched):

```bash
cd backend
DATABASE_MODE=local_sqlite python scripts/test_db_adapter.py
DATABASE_MODE=local_sqlite SQLITE_DB_PATH=/tmp/cg_firms.db python scripts/test_firms_correlation.py
DATABASE_MODE=local_sqlite SQLITE_DB_PATH=/tmp/cg_e2e.db python scripts/e2e_test.py
```

Optional live PostgreSQL / PostGIS pool test:
```bash
cd backend
DATABASE_MODE=local_sqlite TEST_POSTGRES_URL="postgresql://..." python scripts/test_db_adapter.py
```

Frontend production build:
```bash
cd frontend
npm run build
```

SQLite → PostgreSQL migration (read-only source, idempotent):
```bash
cd backend
python scripts/migrate_sqlite_to_postgres.py --dry-run
python scripts/migrate_sqlite_to_postgres.py --database-url "$DATABASE_URL"
```

---

## Environment Variables

### Backend (Render / `backend/.env` — never commit real secrets)
| Variable | Purpose |
| :--- | :--- |
| `APP_ENV` | `development` or `production` |
| `DEMO_MODE` | `true` for demo accounts & Assam exercise seed; `false` for production |
| `JWT_SECRET_KEY` | Strong 32+ char secret (required in production so sessions persist) |
| `CORS_ORIGINS` | Allowed frontend origins (e.g. `https://crisis-grid-pink.vercel.app`) |
| `DATABASE_MODE` | `local_sqlite` (default) or `supabase` / `postgres` |
| `DATABASE_URL` | Backend-only Supabase Session Pooler URI with `?sslmode=require` (URL-encode special chars such as `%` → `%25`) |
| `DB_POOL_MIN_SIZE` / `DB_POOL_MAX_SIZE` | Bounded pool sizes (default `1` / `8`) |
| `DB_POOL_TIMEOUT_SECONDS` / `DB_CONNECT_TIMEOUT_SECONDS` | Pool checkout / connect timeouts (Render default `30` / `20`) |
| `DB_POOL_CHECK_ON_CHECKOUT` | `true` (default) runs `check_connection` before checkout (+1 WAN round-trip; safe eviction of dropped sockets) |
| `NASA_FIRMS_MAP_KEY` | Backend-only NASA FIRMS API key ([register free](https://firms.modaps.eosdis.nasa.gov/api/map_key)) |
| `NASA_FIRMS_SOURCE` / `NASA_FIRMS_DAY_RANGE` | e.g. `VIIRS_NOAA20_NRT` / `5` |
| `CDSE_USERNAME` / `CDSE_PASSWORD` | Optional Copernicus Data Space credentials |
| `BHUVAN_WMS_URL` | Public ISRO/NRSC Bhuvan WMS gateway (GODL-India attribution) |

### Frontend (Vercel / `frontend/.env.local`)
| Variable | Purpose |
| :--- | :--- |
| `BACKEND_INTERNAL_URL` | Backend origin used by Next.js `/api/v1/:path*` rewrite proxy (no trailing slash or `/api/v1`, e.g. `https://crisisgrid-fuvc.onrender.com`) |
| `NEXT_PUBLIC_API_URL` | Optional SSR API base (e.g. `https://crisisgrid-fuvc.onrender.com/api/v1`) |

---

## Deployment Summary (Supabase + Render + Vercel)

1. **Supabase:** Run `supabase/migrations/001_initial_schema.sql`, `002_firms_external_key.sql`, and `003_postgis_triggers_rls_fks.sql` in order. Copy the **IPv4 Session Pooler** URI from **Connect → Session Pooler**.
2. **Render:** Web Service with **Root Directory** = `backend`, **Build** = `pip install -r requirements.txt`, **Start** = `uvicorn app.main:app --host 0.0.0.0 --port $PORT`, **Health Check** = `/api/v1/health`. Blueprint is defined in `render.yaml`.
3. **Vercel:** Project with **Root Directory** = `frontend` (`Next.js`). Set `BACKEND_INTERNAL_URL` and `NEXT_PUBLIC_API_URL` before building so rewrites bake correctly, then set `CORS_ORIGINS` on Render to the Vercel domain.

---

## Current Limitations & Roadmap
- **Image Uploads:** Citizen-uploaded photos are currently written to local backend disk (`backend/uploads/`), which is ephemeral on Render free-tier redeploys. Planned upgrade: Supabase Storage.
- **Incident Queue Latency:** `/api/v1/incidents` serializes AI analysis, attachments, assignments, and status history per incident (N+1 queries over WAN). Batching these lookups is planned to speed up remote list loads.
- **Render Cold Starts:** Free-tier instances sleep after inactivity (~30–60s first wake-up).
- **Satellite Adapters:** NASA FIRMS live ingestion and PostGIS correlation are operational; Copernicus CDSE and ISRO/NRSC Bhuvan adapters are modular and ready for authenticated/live layer expansion.
- **Offline / Mesh Channels:** Out of scope for MVP (future phase).
