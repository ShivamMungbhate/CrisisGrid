export type UserRole = "admin" | "rescue_member" | "shelter_manager" | "citizen";

export type PriorityLevel = "critical" | "high" | "medium" | "low";

export type IncidentStatus =
  | "reported"
  | "ai_analysed"
  | "under_verification"
  | "verified"
  | "team_assigned"
  | "in_progress"
  | "resolved"
  | "rejected"
  | "duplicate";

export type IncidentCategory =
  | "flood"
  | "cyclone"
  | "landslide"
  | "fire"
  | "earthquake"
  | "medical_emergency"
  | "trapped_person"
  | "infrastructure_damage"
  | "food_water_shortage"
  | "other";

export interface UserProfile {
  id: string;
  email: string;
  full_name: string;
  role: UserRole;
  phone?: string | null;
  organization?: string | null;
  assigned_team_id?: string | null;
  assigned_shelter_id?: string | null;
  is_active: boolean;
  is_demo: boolean;
}

export interface PriorityFactor {
  factor: string;
  points: number;
  max_points: number;
  detail: string;
}

export interface DuplicateMatch {
  incident_id: string;
  tracking_code: string;
  title: string;
  status: string;
  location_address: string;
  combined_score: number;
  text_similarity: number;
  distance_km: number | null;
  time_diff_hours: number | null;
  image_similarity: number | null;
}

export interface AIAnalysis {
  predicted_category: string;
  category_confidence?: number;
  top_categories?: { category: string; confidence: number }[];
  recommended_priority: PriorityLevel;
  priority_score?: number;
  priority_factors?: PriorityFactor[];
  ai_summary?: string;
  potential_duplicates?: DuplicateMatch[];
  model_name?: string;
  similarity_engine?: string;
  disclaimer: string;
  analysed_at?: string;
}

export interface IncidentAttachment {
  id: string;
  original_filename: string;
  mime_type: string;
  size_bytes: number;
  attachment_kind: string;
  created_at: string;
  url: string;
}

export interface IncidentAssignment {
  id: string;
  team_id: string;
  team_code: string;
  team_name: string;
  leader_name: string;
  contact_phone: string;
  assignment_status: string;
  dispatch_notes?: string | null;
  field_notes?: string | null;
  assigned_at: string;
  updated_at: string;
  completed_at?: string | null;
}

export interface StatusHistoryEntry {
  id: string;
  from_status: string | null;
  to_status: string;
  changed_by_role: string | null;
  reason: string | null;
  is_public: number;
  created_at: string;
}

export interface Incident {
  id: string;
  tracking_code: string;
  reported_category: IncidentCategory;
  title: string;
  description: string;
  location_address: string;
  district?: string | null;
  lat: number | null;
  lng: number | null;
  location_source: string;
  people_affected: number;
  anyone_trapped: boolean;
  medical_required: boolean;
  food_water_required: boolean;
  reporter_name?: string | null;
  reporter_contact?: string | null;
  submitted_at: string;
  status: IncidentStatus;
  verified_category?: string | null;
  final_priority: PriorityLevel | null;
  priority_overridden: boolean;
  priority_override_reason?: string | null;
  verified_at?: string | null;
  duplicate_of_incident_id?: string | null;
  internal_notes?: string | null;
  resolution_notes?: string | null;
  resolved_at?: string | null;
  is_demo: boolean;
  data_source: string;
  ai_analysis: AIAnalysis | null;
  attachments: IncidentAttachment[];
  assignments: IncidentAssignment[];
  status_history: StatusHistoryEntry[];
}

export interface RescueTeam {
  id: string;
  code: string;
  name: string;
  leader_name: string;
  contact_phone: string;
  contact_email?: string | null;
  capabilities: string[];
  member_count: number;
  availability: "available" | "deployed" | "standby" | "offline";
  status: "active" | "en_route" | "on_site" | "returning" | "inactive";
  current_lat: number | null;
  current_lng: number | null;
  location_label?: string | null;
  location_source: string;
  location_updated_at?: string | null;
  is_demo: boolean;
  active_assignments: {
    id: string;
    incident_id: string;
    tracking_code: string;
    title: string;
    final_priority: PriorityLevel | null;
    assignment_status: string;
    location_address: string;
    incident_status: string;
  }[];
}

export interface ShelterResource {
  id: string;
  shelter_id: string;
  resource_type: "food" | "water" | "medicines" | "first_aid" | "blankets" | "clothing" | "other";
  item_name: string;
  unit: string;
  quantity: number;
  min_threshold: number;
  daily_consumption_estimate: number | null;
  estimated_days_of_supply: number | null;
  is_low_stock: boolean;
  updated_at: string;
}

export interface Shelter {
  id: string;
  code: string;
  name: string;
  address: string;
  district: string;
  lat: number;
  lng: number;
  total_capacity: number;
  current_occupancy: number;
  available_space: number;
  occupancy_pct: number;
  contact_person: string;
  contact_phone: string;
  operational_status: "operational" | "near_capacity" | "full" | "temporarily_closed";
  facilities: string[];
  is_demo: boolean;
  resources: ShelterResource[];
  low_stock_count: number;
}

export interface SatelliteObservation {
  id: string;
  provider: string;
  mission_or_product: string;
  hazard_type: "flood_extent" | "active_fire" | "landslide" | "cyclone" | "infrastructure";
  region_name: string;
  acquisition_date: string;
  last_updated: string;
  age_hours?: number | null;
  is_stale?: boolean;
  verification_status: "auto_detected" | "human_verified" | "demo_simulated";
  confidence_label: string;
  geojson: GeoJSON.FeatureCollection;
  metadata: Record<string, unknown>;
  is_demo: boolean;
}

export interface DisasterHotspot {
  id: string;
  observation_id: string | null;
  hazard_type: string;
  lat: number;
  lng: number;
  severity: PriorityLevel;
  confidence: number | null;
  detected_at: string;
  age_hours?: number | null;
  is_stale?: boolean;
  source_provider: string;
  verification_status: "auto_detected" | "human_verified" | "demo_simulated";
  label: string;
  metadata?: Record<string, unknown>;
  is_demo: boolean;
}

export interface FirmsHealth {
  configured: boolean;
  source: string;
  default_bbox: string;
  stale_threshold_hours: number;
  live_hotspot_count: number;
  demo_hotspot_count: number;
  last_live_sync: string | null;
  last_live_acquisition: string | null;
  last_sync_age_hours: number | null;
  latest_acquisition_age_hours?: number | null;
  is_stale: boolean;
}

export interface FirmsSyncResponse {
  synced: boolean;
  status: string;
  reason?: string;
  provider?: string;
  fetched_at?: string;
  fetched_count: number;
  inserted_count: number;
  duplicate_skipped_count: number;
  skipped_invalid_rows?: number;
  observation_id?: string | null;
  latest_detected_at?: string | null;
  latest_age_hours?: number | null;
  is_stale?: boolean;
}

export interface HotspotMatch {
  hotspot_id: string;
  label: string;
  hazard_type: string;
  severity: PriorityLevel;
  confidence: number | null;
  source_provider: string;
  verification_status: "auto_detected" | "human_verified" | "demo_simulated";
  is_demo: boolean;
  lat: number;
  lng: number;
  detected_at: string;
  age_hours: number | null;
  is_stale: boolean;
  distance_km: number;
  time_diff_hours: number | null;
  metadata: Record<string, unknown>;
}

export interface IncidentHotspotCorrelation {
  incident_id: string;
  tracking_code: string;
  title?: string;
  incident_status?: string;
  incident_priority?: PriorityLevel | null;
  incident_category?: string;
  incident_lat?: number;
  incident_lng?: number;
  has_coordinates: boolean;
  radius_km: number;
  max_hours: number;
  matches: HotspotMatch[];
  live_match_count: number;
  demo_match_count: number;
  disclaimer: string;
}

export interface CorrelationsSummaryResponse {
  radius_km: number;
  max_hours: number;
  include_demo: boolean;
  active_incidents_checked: number;
  hotspots_checked: number;
  correlated_incident_count: number;
  live_match_count: number;
  demo_match_count: number;
  correlations: IncidentHotspotCorrelation[];
  disclaimer: string;
}

export interface Facility {
  id: string;
  name: string;
  type: "hospital" | "helipad" | string;
  lat: number;
  lng: number;
  status: string;
}

export interface SatelliteProviderStatus {
  id: string;
  name: string;
  provider: string;
  product: string;
  endpoint: string;
  configured: boolean;
  status: string;
  registration_url: string;
  required_env: string[];
  notes: string;
  attribution?: string;
}

export interface NotificationItem {
  id: string;
  severity: "critical" | "warning" | "info" | "success";
  title: string;
  message: string;
  link_path?: string | null;
  is_read: boolean;
  created_at: string;
}

export interface CommandOverview {
  kpis: {
    total_incidents: number;
    critical_incidents: number;
    high_priority_incidents: number;
    awaiting_verification: number;
    in_progress_incidents: number;
    resolved_incidents: number;
    duplicate_flagged: number;
    active_rescue_teams: number;
    available_rescue_teams: number;
    total_rescue_teams: number;
    operational_shelters: number;
    total_shelter_capacity: number;
    total_shelter_occupancy: number;
    resource_shortage_alerts: number;
    demo_incident_count: number;
  };
  charts: {
    by_priority: { name: string; key: string; value: number }[];
    by_category: { name: string; key: string; value: number }[];
    by_status: { name: string; key: string; value: number }[];
    trend: { period: string; incidents: number }[];
  };
  shortage_alerts: {
    id: string;
    item_name: string;
    quantity: number;
    min_threshold: number;
    unit: string;
    shelter_code: string;
    shelter_name: string;
  }[];
}
