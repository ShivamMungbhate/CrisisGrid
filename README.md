# CrisisGrid — AI-Powered Disaster Response & Geospatial Intelligence Platform

> **Decision-Support Disclaimer:** CrisisGrid assists emergency managers with structured triage, duplicate flagging, and situational awareness. It **never** autonomously dispatches rescue teams or deletes reports. All AI outputs are recommendations requiring human verification.

## Architecture Overview

```text
crisisgrid/
├── backend/                     # FastAPI REST API + AI engine + Satellite adapters
│   ├── app/
│   │   ├── api/routers/         # auth, incidents, teams, shelters, satellite, analytics, system
│   │   ├── core/                # env config, bcrypt/JWT security, RBAC, rate limit, audit log
│   │   ├── db/                  # 15-table relational schema + idempotent Assam flood demo seed
│   │   ├── schemas/             # Pydantic validation schemas
│   │   └── services/
│   │       ├── ai/              # TF-IDF+LogReg classifier, dup detector, priority scorer, summary
│   │       └── satellite/       # NASA FIRMS, Copernicus CDSE, ISRO/NRSC Bhuvan adapters
│   └── scripts/smoke_test.py    # DB + AI triage smoke check
├── frontend/                    # Next.js 14 App Router + TypeScript + Tailwind + Leaflet + Recharts
│   └── src/
│       ├── app/
│       │   ├── page.tsx         # Dual-entry landing hub
│       │   ├── report/          # Public citizen reporting portal (no login required)
│       │   ├── track/           # Public report status tracker by CG-2026-XXXX ID
│       │   ├── login/           # Role-based sign in
│       │   ├── command/         # Admin command centre, incidents, map, teams, shelters, analytics, audit
│       │   └── rescue/          # Rescue team field operations portal
│       └── components/          # CommandShell, CrisisMap, LocationPickerMap, AuthContext, Badges
└── supabase/
    └── migrations/
        └── 001_initial_schema.sql  # Full PostgreSQL + PostGIS + RLS migration
```

## Quick Start (Local Demo Mode)

### 1. Start the Backend (FastAPI)
```bash
cd backend
python -m uvicorn app.main:app --reload --port 8000
```
API docs: `http://localhost:8000/docs`

### 2. Start the Frontend (Next.js)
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

> All seeded records belong to the **Simulated 2026 Brahmaputra Valley Flood Exercise (Kamrup & Assam corridor, India)** and carry explicit `DEMO DATA` badges.

## End-to-End Demo Walkthrough
1. Visit `/report`, submit a flood/trapped emergency report (with GPS or map pin + optional photo).
2. Copy the generated `CG-2026-XXXX` tracking ID and inspect `/track`.
3. Sign in at `/login` as **Administrator** (`admin@crisisgrid.demo`).
4. View the new report on `/command` map & live feed — or click **+ Duplicate Report** in the simulator bar to watch live AI duplicate detection flag a match without deleting either report.
5. Open `/command/incidents`, inspect the **Explainable Priority Breakdown**, verify the report, and click **Approve & Dispatch Team**.
6. Sign in as **Rescue Team Member** (`rescue@crisisgrid.demo`), open `/rescue`, mark **On Site**, post a field note, and **Mark Resolved**.
7. Open `/command/shelters` to inspect `SHL-03` shortages, record incoming water/rations, and watch low-stock alerts update dynamically.
8. Open `/command/analytics` to filter live metrics and export CSV.

## External Integrations & Production Configuration
Copy `backend/.env.example` → `backend/.env` and `frontend/.env.example` → `frontend/.env.local`.

- **Supabase PostgreSQL + PostGIS**: Apply `supabase/migrations/001_initial_schema.sql` in your Supabase SQL Editor and set `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `SUPABASE_SERVICE_ROLE_KEY`, and `DATABASE_URL`.
- **NASA FIRMS Active Fire**: Free `MAP_KEY` at `https://firms.modaps.eosdis.nasa.gov/api/map_key` → set `NASA_FIRMS_MAP_KEY`.
- **Copernicus Sentinel-1 / Sentinel-2 (CDSE)**: Register at `https://dataspace.copernicus.eu/` → set `CDSE_USERNAME` and `CDSE_PASSWORD`.
- **ISRO / NRSC Bhuvan WMS**: Uses public gateway `https://bhuvan-vec1.nrsc.gov.in/bhuvan/wms` (GODL-India attribution required).

## Deployment Targets
- **Frontend**: Deploy `frontend/` to Vercel; set `BACKEND_INTERNAL_URL` (or `NEXT_PUBLIC_API_URL`).
- **Backend**: Deploy `backend/` to Render (`uvicorn app.main:app --host 0.0.0.0 --port $PORT`); set `APP_ENV=production`, `DEMO_MODE=false`, strong `JWT_SECRET_KEY`, and Supabase env vars.
