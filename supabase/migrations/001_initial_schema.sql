-- ============================================================================
-- CrisisGrid — Production PostgreSQL / Supabase + PostGIS Initial Schema
-- ============================================================================
-- Covers all 15 required core relational tables with UUID primary keys,
-- PostGIS spatial columns (SRID 4326), strict check constraints, indexes,
-- separation of citizen-submitted vs AI-generated vs satellite-derived vs
-- human-verified data, and Supabase Row Level Security (RLS) policies.
-- ============================================================================

create extension if not exists "pgcrypto";
create extension if not exists "postgis";

-- ============================================================================
-- 1. PROFILES (extends auth.users in Supabase)
-- ============================================================================
create table if not exists public.profiles (
  id uuid primary key default gen_random_uuid(),
  email text unique not null,
  full_name text not null,
  role text not null check (role in ('admin', 'rescue_member', 'shelter_manager', 'citizen')) default 'citizen',
  phone text,
  organization text,
  password_hash text, -- used only in standalone/non-Supabase auth mode
  assigned_team_id uuid,
  assigned_shelter_id uuid,
  is_active boolean not null default true,
  is_demo boolean not null default false,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

-- Custom helper to read current user role from profiles table
-- (Defined after public.profiles so LANGUAGE sql validates cleanly on fresh DBs.)
create or replace function public.current_user_role()
returns text
language sql
stable
security definer
as $$
  select role from public.profiles where id = auth.uid();
$$;

-- ============================================================================
-- 2. RESCUE TEAMS
-- ============================================================================
create table if not exists public.rescue_teams (
  id uuid primary key default gen_random_uuid(),
  code text unique not null,
  name text not null,
  leader_name text not null,
  contact_phone text not null,
  contact_email text,
  capabilities text[] not null default '{}',
  member_count integer not null default 1 check (member_count > 0),
  availability text not null check (availability in ('available', 'deployed', 'standby', 'offline')) default 'available',
  status text not null check (status in ('active', 'en_route', 'on_site', 'returning', 'inactive')) default 'active',
  current_lat double precision,
  current_lng double precision,
  current_location geography(Point, 4326),
  location_label text,
  location_source text check (location_source in ('manual', 'browser_gps', 'base_station', 'demo_simulated')) default 'manual',
  location_updated_at timestamptz,
  is_demo boolean not null default false,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create index if not exists idx_rescue_teams_location on public.rescue_teams using gist(current_location);

-- ============================================================================
-- 3. SHELTERS
-- ============================================================================
create table if not exists public.shelters (
  id uuid primary key default gen_random_uuid(),
  code text unique not null,
  name text not null,
  address text not null,
  district text not null,
  lat double precision not null,
  lng double precision not null,
  location geography(Point, 4326),
  total_capacity integer not null check (total_capacity > 0),
  current_occupancy integer not null default 0 check (current_occupancy >= 0),
  contact_person text not null,
  contact_phone text not null,
  operational_status text not null check (operational_status in ('operational', 'near_capacity', 'full', 'temporarily_closed')) default 'operational',
  facilities text[] not null default '{}',
  is_demo boolean not null default false,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  constraint chk_shelter_occupancy check (current_occupancy <= total_capacity * 1.25)
);

create index if not exists idx_shelters_location on public.shelters using gist(location);

-- ============================================================================
-- 4. TEAM MEMBERS
-- ============================================================================
create table if not exists public.team_members (
  id uuid primary key default gen_random_uuid(),
  team_id uuid not null references public.rescue_teams(id) on delete cascade,
  profile_id uuid references public.profiles(id) on delete set null,
  full_name text not null,
  specialty text not null,
  phone text,
  is_leader boolean not null default false,
  is_active boolean not null default true,
  is_demo boolean not null default false,
  created_at timestamptz not null default now()
);

-- ============================================================================
-- 5. INCIDENTS (Citizen-submitted + Human-verified separation)
-- ============================================================================
create table if not exists public.incidents (
  id uuid primary key default gen_random_uuid(),
  tracking_code text unique not null,
  -- User-submitted fields
  reported_category text not null check (reported_category in (
    'flood', 'cyclone', 'landslide', 'fire', 'earthquake',
    'medical_emergency', 'trapped_person', 'infrastructure_damage',
    'food_water_shortage', 'other'
  )),
  title text not null,
  description text not null,
  location_address text not null,
  district text,
  lat double precision,
  lng double precision,
  geom geography(Point, 4326),
  location_source text not null check (location_source in ('browser_gps', 'manual_map', 'manual_text', 'demo_simulated')) default 'manual_text',
  people_affected integer not null default 1 check (people_affected >= 0),
  anyone_trapped boolean not null default false,
  medical_required boolean not null default false,
  food_water_required boolean not null default false,
  reporter_name text,
  reporter_contact text,
  reported_by_profile_id uuid references public.profiles(id) on delete set null,
  submitted_at timestamptz not null default now(),
  -- Lifecycle / Human-verified fields
  status text not null check (status in (
    'reported', 'ai_analysed', 'under_verification', 'verified',
    'team_assigned', 'in_progress', 'resolved', 'rejected', 'duplicate'
  )) default 'reported',
  verified_category text,
  final_priority text check (final_priority in ('critical', 'high', 'medium', 'low')),
  priority_overridden boolean not null default false,
  priority_override_reason text,
  verified_by uuid references public.profiles(id) on delete set null,
  verified_at timestamptz,
  duplicate_of_incident_id uuid references public.incidents(id) on delete set null,
  internal_notes text,
  resolution_notes text,
  resolved_at timestamptz,
  is_demo boolean not null default false,
  data_source text not null default 'citizen_portal',
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create index if not exists idx_incidents_status on public.incidents(status);
create index if not exists idx_incidents_priority on public.incidents(final_priority);
create index if not exists idx_incidents_submitted_at on public.incidents(submitted_at desc);
create index if not exists idx_incidents_geom on public.incidents using gist(geom);

-- ============================================================================
-- 6. INCIDENT ATTACHMENTS
-- ============================================================================
create table if not exists public.incident_attachments (
  id uuid primary key default gen_random_uuid(),
  incident_id uuid not null references public.incidents(id) on delete cascade,
  storage_path text not null,
  original_filename text not null,
  mime_type text not null,
  size_bytes integer not null check (size_bytes > 0),
  attachment_kind text not null check (attachment_kind in ('citizen_report', 'field_update', 'resolution_evidence')) default 'citizen_report',
  uploaded_by uuid references public.profiles(id) on delete set null,
  image_dhash text,
  created_at timestamptz not null default now()
);

-- ============================================================================
-- 7. INCIDENT AI ANALYSIS (Strictly separated from human-verified data)
-- ============================================================================
create table if not exists public.incident_ai_analysis (
  id uuid primary key default gen_random_uuid(),
  incident_id uuid unique not null references public.incidents(id) on delete cascade,
  predicted_category text not null,
  category_confidence double precision not null check (category_confidence >= 0 and category_confidence <= 1),
  top_categories_json jsonb not null default '[]',
  recommended_priority text not null check (recommended_priority in ('critical', 'high', 'medium', 'low')),
  priority_score double precision not null check (priority_score >= 0 and priority_score <= 100),
  priority_factors_json jsonb not null default '[]',
  ai_summary text not null,
  potential_duplicates_json jsonb not null default '[]',
  model_name text not null,
  similarity_engine text not null,
  disclaimer text not null default 'AI recommendation only. Human administrator verification required.',
  analysed_at timestamptz not null default now()
);

-- ============================================================================
-- 8. TEAM ASSIGNMENTS (Requires administrator approval)
-- ============================================================================
create table if not exists public.team_assignments (
  id uuid primary key default gen_random_uuid(),
  incident_id uuid not null references public.incidents(id) on delete cascade,
  team_id uuid not null references public.rescue_teams(id) on delete cascade,
  assigned_by uuid references public.profiles(id) on delete set null,
  assignment_status text not null check (assignment_status in ('assigned', 'acknowledged', 'en_route', 'on_site', 'completed', 'cancelled')) default 'assigned',
  dispatch_notes text,
  field_notes text,
  assigned_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  completed_at timestamptz
);

create index if not exists idx_assignments_incident on public.team_assignments(incident_id);
create index if not exists idx_assignments_team on public.team_assignments(team_id);

-- ============================================================================
-- 9. SHELTER RESOURCES
-- ============================================================================
create table if not exists public.shelter_resources (
  id uuid primary key default gen_random_uuid(),
  shelter_id uuid not null references public.shelters(id) on delete cascade,
  resource_type text not null check (resource_type in ('food', 'water', 'medicines', 'first_aid', 'blankets', 'clothing', 'other')),
  item_name text not null,
  unit text not null,
  quantity double precision not null default 0 check (quantity >= 0),
  min_threshold double precision not null default 0 check (min_threshold >= 0),
  daily_consumption_estimate double precision, -- clearly labeled as estimate
  is_low_stock boolean not null default false,
  updated_at timestamptz not null default now(),
  unique (shelter_id, resource_type, item_name)
);

-- ============================================================================
-- 10. RESOURCE TRANSACTIONS
-- ============================================================================
create table if not exists public.resource_transactions (
  id uuid primary key default gen_random_uuid(),
  shelter_id uuid not null references public.shelters(id) on delete cascade,
  resource_id uuid not null references public.shelter_resources(id) on delete cascade,
  transaction_type text not null check (transaction_type in ('incoming', 'distributed', 'adjustment')),
  quantity_delta double precision not null,
  previous_quantity double precision not null,
  new_quantity double precision not null,
  notes text,
  recorded_by uuid references public.profiles(id) on delete set null,
  created_at timestamptz not null default now()
);

-- ============================================================================
-- 11. INCIDENT STATUS HISTORY
-- ============================================================================
create table if not exists public.incident_status_history (
  id uuid primary key default gen_random_uuid(),
  incident_id uuid not null references public.incidents(id) on delete cascade,
  from_status text,
  to_status text not null,
  changed_by uuid references public.profiles(id) on delete set null,
  changed_by_role text,
  reason text,
  is_public boolean not null default true,
  created_at timestamptz not null default now()
);

-- ============================================================================
-- 12. NOTIFICATIONS
-- ============================================================================
create table if not exists public.notifications (
  id uuid primary key default gen_random_uuid(),
  recipient_role text check (recipient_role in ('admin', 'rescue_member', 'shelter_manager', 'all')),
  recipient_profile_id uuid references public.profiles(id) on delete cascade,
  severity text not null check (severity in ('critical', 'warning', 'info', 'success')) default 'info',
  title text not null,
  message text not null,
  link_path text,
  is_read boolean not null default false,
  created_at timestamptz not null default now()
);

-- ============================================================================
-- 13. SATELLITE OBSERVATIONS
-- ============================================================================
create table if not exists public.satellite_observations (
  id uuid primary key default gen_random_uuid(),
  provider text not null, -- e.g. 'Copernicus Sentinel-1', 'NASA FIRMS', 'ISRO/NRSC Bhuvan'
  mission_or_product text not null,
  hazard_type text not null check (hazard_type in ('flood_extent', 'active_fire', 'landslide', 'cyclone', 'infrastructure')),
  region_name text not null,
  acquisition_date timestamptz not null,
  last_updated timestamptz not null default now(),
  verification_status text not null check (verification_status in ('auto_detected', 'human_verified', 'demo_simulated')) default 'auto_detected',
  confidence_label text,
  geojson jsonb not null,
  metadata_json jsonb not null default '{}',
  is_demo boolean not null default false
);

-- ============================================================================
-- 14. DISASTER HOTSPOTS
-- ============================================================================
create table if not exists public.disaster_hotspots (
  id uuid primary key default gen_random_uuid(),
  observation_id uuid references public.satellite_observations(id) on delete set null,
  hazard_type text not null check (hazard_type in ('flood', 'fire', 'landslide', 'storm', 'infrastructure')),
  lat double precision not null,
  lng double precision not null,
  geom geography(Point, 4326),
  severity text not null check (severity in ('critical', 'high', 'medium', 'low')) default 'medium',
  confidence double precision,
  detected_at timestamptz not null,
  source_provider text not null,
  verification_status text not null check (verification_status in ('auto_detected', 'human_verified', 'demo_simulated')) default 'auto_detected',
  label text not null,
  metadata_json jsonb not null default '{}',
  is_demo boolean not null default false
);

create index if not exists idx_hotspots_geom on public.disaster_hotspots using gist(geom);

-- ============================================================================
-- 15. AUDIT LOGS
-- ============================================================================
create table if not exists public.audit_logs (
  id uuid primary key default gen_random_uuid(),
  actor_id uuid references public.profiles(id) on delete set null,
  actor_email text,
  actor_role text,
  action text not null,
  entity_type text not null,
  entity_id text,
  details_json jsonb not null default '{}',
  created_at timestamptz not null default now()
);

create index if not exists idx_audit_created_at on public.audit_logs(created_at desc);

-- ============================================================================
-- ROW LEVEL SECURITY (RLS) POLICIES FOR SUPABASE
-- ============================================================================
alter table public.profiles enable row level security;
alter table public.incidents enable row level security;
alter table public.incident_attachments enable row level security;
alter table public.incident_ai_analysis enable row level security;
alter table public.rescue_teams enable row level security;
alter table public.team_members enable row level security;
alter table public.team_assignments enable row level security;
alter table public.shelters enable row level security;
alter table public.shelter_resources enable row level security;
alter table public.resource_transactions enable row level security;
alter table public.incident_status_history enable row level security;
alter table public.notifications enable row level security;
alter table public.satellite_observations enable row level security;
alter table public.disaster_hotspots enable row level security;
alter table public.audit_logs enable row level security;

-- Public citizens can insert new incident reports (never read others' private data)
create policy "citizens_submit_incidents" on public.incidents
  for insert with check (true);

create policy "admins_full_incidents" on public.incidents
  for all using (public.current_user_role() = 'admin');

create policy "rescue_view_assigned_incidents" on public.incidents
  for select using (
    public.current_user_role() = 'rescue_member'
    and exists (
      select 1 from public.team_assignments ta
      join public.profiles p on p.assigned_team_id = ta.team_id
      where ta.incident_id = incidents.id and p.id = auth.uid()
    )
  );

-- Satellite overlays are readable by authenticated command/ops roles
create policy "ops_read_satellite" on public.satellite_observations
  for select using (public.current_user_role() in ('admin', 'rescue_member', 'shelter_manager'));

create policy "ops_read_hotspots" on public.disaster_hotspots
  for select using (public.current_user_role() in ('admin', 'rescue_member', 'shelter_manager'));

-- Admins only on audit logs
create policy "admins_read_audit_logs" on public.audit_logs
  for select using (public.current_user_role() = 'admin');
create policy "admins_insert_audit_logs" on public.audit_logs
  for insert with check (public.current_user_role() in ('admin', 'rescue_member', 'shelter_manager'));

-- Shelters: admin full access; shelter_manager only their assigned shelter
create policy "admins_full_shelters" on public.shelters
  for all using (public.current_user_role() = 'admin');
create policy "manager_assigned_shelter" on public.shelters
  for select using (
    public.current_user_role() = 'shelter_manager'
    and id = (select assigned_shelter_id from public.profiles where id = auth.uid())
  );

-- Resources & transactions
create policy "admins_full_resources" on public.shelter_resources
  for all using (public.current_user_role() = 'admin');
create policy "manager_assigned_resources" on public.shelter_resources
  for all using (
    public.current_user_role() = 'shelter_manager'
    and shelter_id = (select assigned_shelter_id from public.profiles where id = auth.uid())
  );
