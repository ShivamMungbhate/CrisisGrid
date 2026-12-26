-- ============================================================================
-- CrisisGrid Migration 003: PostGIS sync triggers, backfill, FKs, RLS & audit lock
-- ============================================================================
-- Safe and idempotent. Run after 001_initial_schema.sql and 002_firms_external_key.sql.
-- Backend FastAPI connects using a backend-only DATABASE_URL / service-role credential;
-- these RLS policies lock down direct Supabase PostgREST (anon / authenticated) access.
-- ============================================================================

create extension if not exists "postgis";

-- ----------------------------------------------------------------------------
-- 1. PostGIS geography(Point, 4326) auto-sync triggers
-- ----------------------------------------------------------------------------
create or replace function public.sync_geom_from_lat_lng()
returns trigger
language plpgsql
as $$
begin
  if new.lat is not null and new.lng is not null then
    new.geom := ST_SetSRID(ST_MakePoint(new.lng, new.lat), 4326)::geography;
  else
    new.geom := null;
  end if;
  return new;
end;
$$;

create or replace function public.sync_location_from_lat_lng()
returns trigger
language plpgsql
as $$
begin
  if new.lat is not null and new.lng is not null then
    new.location := ST_SetSRID(ST_MakePoint(new.lng, new.lat), 4326)::geography;
  else
    new.location := null;
  end if;
  return new;
end;
$$;

create or replace function public.sync_team_location_from_lat_lng()
returns trigger
language plpgsql
as $$
begin
  if new.current_lat is not null and new.current_lng is not null then
    new.current_location := ST_SetSRID(ST_MakePoint(new.current_lng, new.current_lat), 4326)::geography;
  else
    new.current_location := null;
  end if;
  return new;
end;
$$;

drop trigger if exists trg_incidents_sync_geom on public.incidents;
create trigger trg_incidents_sync_geom
  before insert or update of lat, lng on public.incidents
  for each row execute function public.sync_geom_from_lat_lng();

drop trigger if exists trg_hotspots_sync_geom on public.disaster_hotspots;
create trigger trg_hotspots_sync_geom
  before insert or update of lat, lng on public.disaster_hotspots
  for each row execute function public.sync_geom_from_lat_lng();

drop trigger if exists trg_shelters_sync_location on public.shelters;
create trigger trg_shelters_sync_location
  before insert or update of lat, lng on public.shelters
  for each row execute function public.sync_location_from_lat_lng();

drop trigger if exists trg_rescue_teams_sync_location on public.rescue_teams;
create trigger trg_rescue_teams_sync_location
  before insert or update of current_lat, current_lng on public.rescue_teams
  for each row execute function public.sync_team_location_from_lat_lng();

-- ----------------------------------------------------------------------------
-- 2. Backfill existing rows with NULL geography columns
-- ----------------------------------------------------------------------------
update public.incidents
  set geom = ST_SetSRID(ST_MakePoint(lng, lat), 4326)::geography
  where lat is not null and lng is not null and geom is null;

update public.disaster_hotspots
  set geom = ST_SetSRID(ST_MakePoint(lng, lat), 4326)::geography
  where lat is not null and lng is not null and geom is null;

update public.shelters
  set location = ST_SetSRID(ST_MakePoint(lng, lat), 4326)::geography
  where lat is not null and lng is not null and location is null;

update public.rescue_teams
  set current_location = ST_SetSRID(ST_MakePoint(current_lng, current_lat), 4326)::geography
  where current_lat is not null and current_lng is not null and current_location is null;

-- ----------------------------------------------------------------------------
-- 3. Missing foreign keys on profiles (ON DELETE SET NULL preserves profiles)
--    Pre-checks loudly for orphan IDs rather than silently nulling data.
-- ----------------------------------------------------------------------------
do $$
declare
  orphan_teams integer;
  orphan_shelters integer;
begin
  if not exists (
    select 1 from pg_constraint where conname = 'fk_profiles_assigned_team'
  ) then
    select count(*) into orphan_teams
      from public.profiles p
      where p.assigned_team_id is not null
        and not exists (select 1 from public.rescue_teams rt where rt.id = p.assigned_team_id);
    if orphan_teams > 0 then
      raise exception 'Cannot add fk_profiles_assigned_team: % profile row(s) reference missing rescue_teams.id values.', orphan_teams;
    end if;
    alter table public.profiles
      add constraint fk_profiles_assigned_team
      foreign key (assigned_team_id) references public.rescue_teams(id) on delete set null;
  end if;

  if not exists (
    select 1 from pg_constraint where conname = 'fk_profiles_assigned_shelter'
  ) then
    select count(*) into orphan_shelters
      from public.profiles p
      where p.assigned_shelter_id is not null
        and not exists (select 1 from public.shelters s where s.id = p.assigned_shelter_id);
    if orphan_shelters > 0 then
      raise exception 'Cannot add fk_profiles_assigned_shelter: % profile row(s) reference missing shelters.id values.', orphan_shelters;
    end if;
    alter table public.profiles
      add constraint fk_profiles_assigned_shelter
      foreign key (assigned_shelter_id) references public.shelters(id) on delete set null;
  end if;
end $$;

-- ----------------------------------------------------------------------------
-- 3b. Harden SECURITY DEFINER helper public.current_user_role()
--     (Defined in 001_initial_schema.sql without a fixed search_path.)
--     Both referenced objects (public.profiles, auth.uid()) are schema-qualified;
--     function behavior and return values remain completely unchanged.
-- ----------------------------------------------------------------------------
do $$
begin
  if to_regprocedure('public.current_user_role()') is not null then
    alter function public.current_user_role() set search_path = public, pg_temp;
  end if;
end $$;

-- ----------------------------------------------------------------------------
-- 4. Least-privilege RLS policies for tables not covered in 001_initial_schema
--    (Zero anonymous reads of PII, internal notes, teams, or audit logs.)
-- ----------------------------------------------------------------------------
-- Profiles
drop policy if exists "admins_full_profiles" on public.profiles;
create policy "admins_full_profiles" on public.profiles
  for all using (public.current_user_role() = 'admin');
drop policy if exists "users_read_own_profile" on public.profiles;
create policy "users_read_own_profile" on public.profiles
  for select using (id = auth.uid());

-- Incident attachments
drop policy if exists "admins_full_attachments" on public.incident_attachments;
create policy "admins_full_attachments" on public.incident_attachments
  for all using (public.current_user_role() = 'admin');
drop policy if exists "rescue_read_assigned_attachments" on public.incident_attachments;
create policy "rescue_read_assigned_attachments" on public.incident_attachments
  for select using (
    public.current_user_role() = 'rescue_member'
    and exists (
      select 1 from public.team_assignments ta
      join public.profiles p on p.assigned_team_id = ta.team_id
      where ta.incident_id = incident_attachments.incident_id and p.id = auth.uid()
    )
  );

-- Incident AI analysis
drop policy if exists "admins_full_ai_analysis" on public.incident_ai_analysis;
create policy "admins_full_ai_analysis" on public.incident_ai_analysis
  for all using (public.current_user_role() = 'admin');
drop policy if exists "ops_read_ai_analysis" on public.incident_ai_analysis;
create policy "ops_read_ai_analysis" on public.incident_ai_analysis
  for select using (
    public.current_user_role() = 'shelter_manager'
    or (
      public.current_user_role() = 'rescue_member'
      and exists (
        select 1 from public.team_assignments ta
        join public.profiles p on p.assigned_team_id = ta.team_id
        where ta.incident_id = incident_ai_analysis.incident_id and p.id = auth.uid()
      )
    )
  );

-- Rescue teams & members
drop policy if exists "admins_full_teams" on public.rescue_teams;
create policy "admins_full_teams" on public.rescue_teams
  for all using (public.current_user_role() = 'admin');
drop policy if exists "ops_read_teams" on public.rescue_teams;
create policy "ops_read_teams" on public.rescue_teams
  for select using (public.current_user_role() in ('rescue_member', 'shelter_manager'));

drop policy if exists "admins_full_team_members" on public.team_members;
create policy "admins_full_team_members" on public.team_members
  for all using (public.current_user_role() = 'admin');
drop policy if exists "rescue_read_own_team_members" on public.team_members;
create policy "rescue_read_own_team_members" on public.team_members
  for select using (
    public.current_user_role() = 'rescue_member'
    and team_id = (select assigned_team_id from public.profiles where id = auth.uid())
  );

-- Team assignments
drop policy if exists "admins_full_assignments" on public.team_assignments;
create policy "admins_full_assignments" on public.team_assignments
  for all using (public.current_user_role() = 'admin');
drop policy if exists "rescue_manage_own_assignments" on public.team_assignments;
drop policy if exists "rescue_read_own_assignments" on public.team_assignments;
create policy "rescue_read_own_assignments" on public.team_assignments
  for select using (
    public.current_user_role() = 'rescue_member'
    and team_id = (select assigned_team_id from public.profiles where id = auth.uid())
  );
drop policy if exists "rescue_update_own_assignments" on public.team_assignments;
create policy "rescue_update_own_assignments" on public.team_assignments
  for update
  using (
    public.current_user_role() = 'rescue_member'
    and team_id = (select assigned_team_id from public.profiles where id = auth.uid())
  )
  with check (
    public.current_user_role() = 'rescue_member'
    and team_id = (select assigned_team_id from public.profiles where id = auth.uid())
  );

-- Resource transactions
drop policy if exists "admins_full_transactions" on public.resource_transactions;
create policy "admins_full_transactions" on public.resource_transactions
  for all using (public.current_user_role() = 'admin');
drop policy if exists "manager_own_shelter_transactions" on public.resource_transactions;
create policy "manager_own_shelter_transactions" on public.resource_transactions
  for select using (
    public.current_user_role() = 'shelter_manager'
    and shelter_id = (select assigned_shelter_id from public.profiles where id = auth.uid())
  );
drop policy if exists "manager_insert_shelter_transactions" on public.resource_transactions;
create policy "manager_insert_shelter_transactions" on public.resource_transactions
  for insert with check (
    public.current_user_role() = 'shelter_manager'
    and shelter_id = (select assigned_shelter_id from public.profiles where id = auth.uid())
  );

-- Incident status history
drop policy if exists "admins_full_history" on public.incident_status_history;
create policy "admins_full_history" on public.incident_status_history
  for all using (public.current_user_role() = 'admin');
drop policy if exists "ops_read_history" on public.incident_status_history;
create policy "ops_read_history" on public.incident_status_history
  for select using (
    is_public = true
    and (
      public.current_user_role() = 'shelter_manager'
      or (
        public.current_user_role() = 'rescue_member'
        and exists (
          select 1 from public.team_assignments ta
          join public.profiles p on p.assigned_team_id = ta.team_id
          where ta.incident_id = incident_status_history.incident_id and p.id = auth.uid()
        )
      )
    )
  );

-- Notifications (explicit auth.uid() guard prevents anonymous reads of recipient_role = 'all')
drop policy if exists "admins_full_notifications" on public.notifications;
create policy "admins_full_notifications" on public.notifications
  for all using (public.current_user_role() = 'admin');
drop policy if exists "users_read_own_notifications" on public.notifications;
create policy "users_read_own_notifications" on public.notifications
  for select using (
    auth.uid() is not null
    and (
      recipient_profile_id = auth.uid()
      or recipient_role = public.current_user_role()
      or (
        recipient_role = 'all'
        and public.current_user_role() in ('admin', 'rescue_member', 'shelter_manager')
      )
    )
  );

-- Satellite admin write policies
drop policy if exists "admins_manage_satellite" on public.satellite_observations;
create policy "admins_manage_satellite" on public.satellite_observations
  for all using (public.current_user_role() = 'admin');
drop policy if exists "admins_manage_hotspots" on public.disaster_hotspots;
create policy "admins_manage_hotspots" on public.disaster_hotspots
  for all using (public.current_user_role() = 'admin');

-- ----------------------------------------------------------------------------
-- 5. Audit log integrity (append-only: disallow UPDATE / DELETE / TRUNCATE)
--    Replaces audit_logs.actor_id FK (ON DELETE SET NULL in 001_initial_schema.sql,
--    auto-named audit_logs_actor_id_fkey) with ON DELETE RESTRICT (fk_audit_logs_actor)
--    so hard-deleting a profile with audit history fails cleanly instead of trying
--    to UPDATE append-only audit_logs. Deactivate accounts with is_active = false.
--    Never deletes, rewrites, or modifies historical audit_logs rows.
-- ----------------------------------------------------------------------------
do $$
declare
  fk_rec record;
  orphan_actors integer;
  has_restrict boolean := false;
begin
  for fk_rec in
    select c.conname, c.confdeltype
    from pg_constraint c
    join pg_attribute a
      on a.attrelid = c.conrelid and a.attnum = any(c.conkey)
    where c.conrelid = 'public.audit_logs'::regclass
      and c.confrelid = 'public.profiles'::regclass
      and c.contype = 'f'
      and array_length(c.conkey, 1) = 1
      and a.attname = 'actor_id'
  loop
    if fk_rec.confdeltype = 'r' and fk_rec.conname = 'fk_audit_logs_actor' then
      has_restrict := true;
    else
      execute format('alter table public.audit_logs drop constraint %I', fk_rec.conname);
    end if;
  end loop;

  if not has_restrict then
    select count(*) into orphan_actors
      from public.audit_logs al
      where al.actor_id is not null
        and not exists (select 1 from public.profiles p where p.id = al.actor_id);
    if orphan_actors > 0 then
      raise exception 'Cannot add fk_audit_logs_actor (ON DELETE RESTRICT): % audit_logs row(s) reference missing profiles.id values.', orphan_actors;
    end if;

    alter table public.audit_logs
      add constraint fk_audit_logs_actor
      foreign key (actor_id) references public.profiles(id) on delete restrict;
  end if;
end $$;

create or replace function public.prevent_audit_log_mutation()
returns trigger
language plpgsql
as $$
begin
  raise exception 'audit_logs is append-only; % operations are prohibited.', tg_op;
end;
$$;

drop trigger if exists trg_audit_logs_immutable on public.audit_logs;
create trigger trg_audit_logs_immutable
  before update or delete on public.audit_logs
  for each row execute function public.prevent_audit_log_mutation();

drop trigger if exists trg_audit_logs_no_truncate on public.audit_logs;
create trigger trg_audit_logs_no_truncate
  before truncate on public.audit_logs
  for each statement execute function public.prevent_audit_log_mutation();

-- Additional helpful indexes for live/demo separation and analytics
create index if not exists idx_incidents_is_demo on public.incidents(is_demo);
create index if not exists idx_satellite_obs_is_demo_acq on public.satellite_observations(is_demo, acquisition_date desc);
