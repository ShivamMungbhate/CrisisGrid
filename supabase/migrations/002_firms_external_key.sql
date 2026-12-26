-- ============================================================================
-- CrisisGrid Migration 002: Additive external_key for satellite deduplication
-- ============================================================================
-- Safe and non-destructive: leaves all existing demo and live rows untouched.

alter table public.disaster_hotspots
  add column if not exists external_key text;

create unique index if not exists idx_hotspots_external_key
  on public.disaster_hotspots (external_key)
  where external_key is not null;

create index if not exists idx_hotspots_is_demo_detected
  on public.disaster_hotspots (is_demo, detected_at desc);
