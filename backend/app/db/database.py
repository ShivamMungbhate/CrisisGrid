"""Local SQLite relational database mirroring the 15-table Supabase PostgreSQL schema.

When DATABASE_MODE=supabase is configured with valid SUPABASE_URL / DATABASE_URL,
the production PostgreSQL migration in supabase/migrations/001_initial_schema.sql
is used as the authoritative schema.
"""
from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from typing import Iterator

from app.core.config import settings

SCHEMA_SQL = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS profiles (
  id TEXT PRIMARY KEY,
  email TEXT UNIQUE NOT NULL,
  full_name TEXT NOT NULL,
  role TEXT NOT NULL CHECK (role IN ('admin', 'rescue_member', 'shelter_manager', 'citizen')) DEFAULT 'citizen',
  phone TEXT,
  organization TEXT,
  password_hash TEXT,
  assigned_team_id TEXT,
  assigned_shelter_id TEXT,
  is_active INTEGER NOT NULL DEFAULT 1,
  is_demo INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS rescue_teams (
  id TEXT PRIMARY KEY,
  code TEXT UNIQUE NOT NULL,
  name TEXT NOT NULL,
  leader_name TEXT NOT NULL,
  contact_phone TEXT NOT NULL,
  contact_email TEXT,
  capabilities_json TEXT NOT NULL DEFAULT '[]',
  member_count INTEGER NOT NULL DEFAULT 1 CHECK (member_count > 0),
  availability TEXT NOT NULL CHECK (availability IN ('available', 'deployed', 'standby', 'offline')) DEFAULT 'available',
  status TEXT NOT NULL CHECK (status IN ('active', 'en_route', 'on_site', 'returning', 'inactive')) DEFAULT 'active',
  current_lat REAL,
  current_lng REAL,
  location_label TEXT,
  location_source TEXT CHECK (location_source IN ('manual', 'browser_gps', 'base_station', 'demo_simulated')) DEFAULT 'manual',
  location_updated_at TEXT,
  is_demo INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS shelters (
  id TEXT PRIMARY KEY,
  code TEXT UNIQUE NOT NULL,
  name TEXT NOT NULL,
  address TEXT NOT NULL,
  district TEXT NOT NULL,
  lat REAL NOT NULL,
  lng REAL NOT NULL,
  total_capacity INTEGER NOT NULL CHECK (total_capacity > 0),
  current_occupancy INTEGER NOT NULL DEFAULT 0 CHECK (current_occupancy >= 0),
  contact_person TEXT NOT NULL,
  contact_phone TEXT NOT NULL,
  operational_status TEXT NOT NULL CHECK (operational_status IN ('operational', 'near_capacity', 'full', 'temporarily_closed')) DEFAULT 'operational',
  facilities_json TEXT NOT NULL DEFAULT '[]',
  is_demo INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS team_members (
  id TEXT PRIMARY KEY,
  team_id TEXT NOT NULL REFERENCES rescue_teams(id) ON DELETE CASCADE,
  profile_id TEXT REFERENCES profiles(id) ON DELETE SET NULL,
  full_name TEXT NOT NULL,
  specialty TEXT NOT NULL,
  phone TEXT,
  is_leader INTEGER NOT NULL DEFAULT 0,
  is_active INTEGER NOT NULL DEFAULT 1,
  is_demo INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS incidents (
  id TEXT PRIMARY KEY,
  tracking_code TEXT UNIQUE NOT NULL,
  reported_category TEXT NOT NULL CHECK (reported_category IN (
    'flood', 'cyclone', 'landslide', 'fire', 'earthquake',
    'medical_emergency', 'trapped_person', 'infrastructure_damage',
    'food_water_shortage', 'other'
  )),
  title TEXT NOT NULL,
  description TEXT NOT NULL,
  location_address TEXT NOT NULL,
  district TEXT,
  lat REAL,
  lng REAL,
  location_source TEXT NOT NULL CHECK (location_source IN ('browser_gps', 'manual_map', 'manual_text', 'demo_simulated')) DEFAULT 'manual_text',
  people_affected INTEGER NOT NULL DEFAULT 1 CHECK (people_affected >= 0),
  anyone_trapped INTEGER NOT NULL DEFAULT 0,
  medical_required INTEGER NOT NULL DEFAULT 0,
  food_water_required INTEGER NOT NULL DEFAULT 0,
  reporter_name TEXT,
  reporter_contact TEXT,
  reported_by_profile_id TEXT REFERENCES profiles(id) ON DELETE SET NULL,
  submitted_at TEXT NOT NULL,
  status TEXT NOT NULL CHECK (status IN (
    'reported', 'ai_analysed', 'under_verification', 'verified',
    'team_assigned', 'in_progress', 'resolved', 'rejected', 'duplicate'
  )) DEFAULT 'reported',
  verified_category TEXT,
  final_priority TEXT CHECK (final_priority IN ('critical', 'high', 'medium', 'low')),
  priority_overridden INTEGER NOT NULL DEFAULT 0,
  priority_override_reason TEXT,
  verified_by TEXT REFERENCES profiles(id) ON DELETE SET NULL,
  verified_at TEXT,
  duplicate_of_incident_id TEXT REFERENCES incidents(id) ON DELETE SET NULL,
  internal_notes TEXT,
  resolution_notes TEXT,
  resolved_at TEXT,
  is_demo INTEGER NOT NULL DEFAULT 0,
  data_source TEXT NOT NULL DEFAULT 'citizen_portal',
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_incidents_status ON incidents(status);
CREATE INDEX IF NOT EXISTS idx_incidents_priority ON incidents(final_priority);
CREATE INDEX IF NOT EXISTS idx_incidents_submitted_at ON incidents(submitted_at);

CREATE TABLE IF NOT EXISTS incident_attachments (
  id TEXT PRIMARY KEY,
  incident_id TEXT NOT NULL REFERENCES incidents(id) ON DELETE CASCADE,
  storage_path TEXT NOT NULL,
  original_filename TEXT NOT NULL,
  mime_type TEXT NOT NULL,
  size_bytes INTEGER NOT NULL CHECK (size_bytes > 0),
  attachment_kind TEXT NOT NULL CHECK (attachment_kind IN ('citizen_report', 'field_update', 'resolution_evidence')) DEFAULT 'citizen_report',
  uploaded_by TEXT REFERENCES profiles(id) ON DELETE SET NULL,
  image_dhash TEXT,
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS incident_ai_analysis (
  id TEXT PRIMARY KEY,
  incident_id TEXT UNIQUE NOT NULL REFERENCES incidents(id) ON DELETE CASCADE,
  predicted_category TEXT NOT NULL,
  category_confidence REAL NOT NULL CHECK (category_confidence >= 0 AND category_confidence <= 1),
  top_categories_json TEXT NOT NULL DEFAULT '[]',
  recommended_priority TEXT NOT NULL CHECK (recommended_priority IN ('critical', 'high', 'medium', 'low')),
  priority_score REAL NOT NULL CHECK (priority_score >= 0 AND priority_score <= 100),
  priority_factors_json TEXT NOT NULL DEFAULT '[]',
  ai_summary TEXT NOT NULL,
  potential_duplicates_json TEXT NOT NULL DEFAULT '[]',
  model_name TEXT NOT NULL,
  similarity_engine TEXT NOT NULL,
  disclaimer TEXT NOT NULL DEFAULT 'AI recommendation only. Human administrator verification required.',
  analysed_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS team_assignments (
  id TEXT PRIMARY KEY,
  incident_id TEXT NOT NULL REFERENCES incidents(id) ON DELETE CASCADE,
  team_id TEXT NOT NULL REFERENCES rescue_teams(id) ON DELETE CASCADE,
  assigned_by TEXT REFERENCES profiles(id) ON DELETE SET NULL,
  assignment_status TEXT NOT NULL CHECK (assignment_status IN ('assigned', 'acknowledged', 'en_route', 'on_site', 'completed', 'cancelled')) DEFAULT 'assigned',
  dispatch_notes TEXT,
  field_notes TEXT,
  assigned_at TEXT NOT NULL,
  updated_at TEXT NOT NULL,
  completed_at TEXT
);

CREATE TABLE IF NOT EXISTS shelter_resources (
  id TEXT PRIMARY KEY,
  shelter_id TEXT NOT NULL REFERENCES shelters(id) ON DELETE CASCADE,
  resource_type TEXT NOT NULL CHECK (resource_type IN ('food', 'water', 'medicines', 'first_aid', 'blankets', 'clothing', 'other')),
  item_name TEXT NOT NULL,
  unit TEXT NOT NULL,
  quantity REAL NOT NULL DEFAULT 0 CHECK (quantity >= 0),
  min_threshold REAL NOT NULL DEFAULT 0 CHECK (min_threshold >= 0),
  daily_consumption_estimate REAL,
  is_low_stock INTEGER NOT NULL DEFAULT 0,
  updated_at TEXT NOT NULL,
  UNIQUE (shelter_id, resource_type, item_name)
);

CREATE TABLE IF NOT EXISTS resource_transactions (
  id TEXT PRIMARY KEY,
  shelter_id TEXT NOT NULL REFERENCES shelters(id) ON DELETE CASCADE,
  resource_id TEXT NOT NULL REFERENCES shelter_resources(id) ON DELETE CASCADE,
  transaction_type TEXT NOT NULL CHECK (transaction_type IN ('incoming', 'distributed', 'adjustment')),
  quantity_delta REAL NOT NULL,
  previous_quantity REAL NOT NULL,
  new_quantity REAL NOT NULL,
  notes TEXT,
  recorded_by TEXT REFERENCES profiles(id) ON DELETE SET NULL,
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS incident_status_history (
  id TEXT PRIMARY KEY,
  incident_id TEXT NOT NULL REFERENCES incidents(id) ON DELETE CASCADE,
  from_status TEXT,
  to_status TEXT NOT NULL,
  changed_by TEXT REFERENCES profiles(id) ON DELETE SET NULL,
  changed_by_role TEXT,
  reason TEXT,
  is_public INTEGER NOT NULL DEFAULT 1,
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS notifications (
  id TEXT PRIMARY KEY,
  recipient_role TEXT CHECK (recipient_role IN ('admin', 'rescue_member', 'shelter_manager', 'all')),
  recipient_profile_id TEXT REFERENCES profiles(id) ON DELETE CASCADE,
  severity TEXT NOT NULL CHECK (severity IN ('critical', 'warning', 'info', 'success')) DEFAULT 'info',
  title TEXT NOT NULL,
  message TEXT NOT NULL,
  link_path TEXT,
  is_read INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS satellite_observations (
  id TEXT PRIMARY KEY,
  provider TEXT NOT NULL,
  mission_or_product TEXT NOT NULL,
  hazard_type TEXT NOT NULL CHECK (hazard_type IN ('flood_extent', 'active_fire', 'landslide', 'cyclone', 'infrastructure')),
  region_name TEXT NOT NULL,
  acquisition_date TEXT NOT NULL,
  last_updated TEXT NOT NULL,
  verification_status TEXT NOT NULL CHECK (verification_status IN ('auto_detected', 'human_verified', 'demo_simulated')) DEFAULT 'auto_detected',
  confidence_label TEXT,
  geojson_json TEXT NOT NULL,
  metadata_json TEXT NOT NULL DEFAULT '{}',
  is_demo INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS disaster_hotspots (
  id TEXT PRIMARY KEY,
  observation_id TEXT REFERENCES satellite_observations(id) ON DELETE SET NULL,
  hazard_type TEXT NOT NULL CHECK (hazard_type IN ('flood', 'fire', 'landslide', 'storm', 'infrastructure')),
  lat REAL NOT NULL,
  lng REAL NOT NULL,
  severity TEXT NOT NULL CHECK (severity IN ('critical', 'high', 'medium', 'low')) DEFAULT 'medium',
  confidence REAL,
  detected_at TEXT NOT NULL,
  source_provider TEXT NOT NULL,
  verification_status TEXT NOT NULL CHECK (verification_status IN ('auto_detected', 'human_verified', 'demo_simulated')) DEFAULT 'auto_detected',
  label TEXT NOT NULL,
  metadata_json TEXT NOT NULL DEFAULT '{}',
  is_demo INTEGER NOT NULL DEFAULT 0,
  external_key TEXT
);

CREATE TABLE IF NOT EXISTS audit_logs (
  id TEXT PRIMARY KEY,
  actor_id TEXT REFERENCES profiles(id) ON DELETE SET NULL,
  actor_email TEXT,
  actor_role TEXT,
  action TEXT NOT NULL,
  entity_type TEXT NOT NULL,
  entity_id TEXT,
  details_json TEXT NOT NULL DEFAULT '{}',
  created_at TEXT NOT NULL
);
"""


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(str(settings.SQLITE_DB_PATH), timeout=15.0, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA journal_mode = WAL;")
    return conn


@contextmanager
def get_db() -> Iterator[sqlite3.Connection]:
    conn = _connect()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    with get_db() as conn:
        conn.executescript(SCHEMA_SQL)
        # Safe additive migration for existing SQLite databases (preserves all demo/live rows)
        cols = {row[1] for row in conn.execute("PRAGMA table_info(disaster_hotspots)").fetchall()}
        if "external_key" not in cols:
            conn.execute("ALTER TABLE disaster_hotspots ADD COLUMN external_key TEXT")
        conn.execute(
            """
            CREATE UNIQUE INDEX IF NOT EXISTS idx_hotspots_external_key
            ON disaster_hotspots(external_key)
            WHERE external_key IS NOT NULL
            """
        )
        conn.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_hotspots_is_demo_detected
            ON disaster_hotspots(is_demo, detected_at DESC)
            """
        )
