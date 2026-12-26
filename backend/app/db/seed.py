"""Idempotent demo scenario seed data for CrisisGrid.

Scenario: SIMULATED 2026 Brahmaputra Valley Flood Exercise
          (Kamrup Metropolitan & Barpeta corridor, Assam, India)

ALL seeded records are explicitly flagged is_demo = 1 and carry
data_source = 'DEMO_SCENARIO_ASSAM_FLOOD_2026'.
"""
from __future__ import annotations

import json
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List

from app.core.config import settings
from app.core.security import hash_password
from app.db.adapter import array_param, bool_param, col_capabilities, col_facilities, col_geojson
from app.db.database import get_db
from app.services.ai.pipeline import analyse_incident


def _iso_ago(hours: float) -> str:
    return (datetime.now(timezone.utc) - timedelta(hours=hours)).isoformat()


def bootstrap_admin_from_env() -> None:
    """Safely creates an initial admin account ONLY if configured via environment variables."""
    if not settings.BOOTSTRAP_ADMIN_EMAIL or not settings.BOOTSTRAP_ADMIN_PASSWORD:
        return
    with get_db() as conn:
        existing = conn.execute(
            "SELECT id FROM profiles WHERE lower(email) = lower(?)",
            (settings.BOOTSTRAP_ADMIN_EMAIL,),
        ).fetchone()
        if existing:
            return
        now = datetime.now(timezone.utc).isoformat()
        conn.execute(
            """
            INSERT INTO profiles (id, email, full_name, role, organization, password_hash, is_active, is_demo, created_at, updated_at)
            VALUES (?, ?, ?, 'admin', 'State Disaster Management Authority', ?, ?, ?, ?, ?)
            """,
            (
                str(uuid.uuid4()),
                settings.BOOTSTRAP_ADMIN_EMAIL,
                settings.BOOTSTRAP_ADMIN_NAME,
                hash_password(settings.BOOTSTRAP_ADMIN_PASSWORD),
                bool_param(True),
                bool_param(False),
                now,
                now,
            ),
        )


def seed_demo_data(force_reset: bool = False) -> Dict[str, Any]:
    """Populate the database with the clearly labeled Assam flood demonstration scenario."""
    if not settings.DEMO_MODE and not force_reset:
        return {"seeded": False, "reason": "DEMO_MODE disabled"}

    with get_db() as conn:
        existing_incidents = conn.execute("SELECT COUNT(*) AS cnt FROM incidents").fetchone()["cnt"]
        if existing_incidents > 0 and not force_reset:
            return {"seeded": False, "reason": "Database already contains records"}

        if force_reset:
            delete_order = [
                "notifications",
                "disaster_hotspots",
                "satellite_observations",
                "incident_status_history",
                "resource_transactions",
                "shelter_resources",
                "team_assignments",
                "incident_ai_analysis",
                "incident_attachments",
                "incidents",
                "team_members",
                "shelters",
                "rescue_teams",
                "profiles",
            ]
            # Preserve append-only audit_logs on PostgreSQL (Migration 003 trigger prohibits DELETE).
            if not conn.is_postgres:
                delete_order.insert(0, "audit_logs")
            for tbl in delete_order:
                conn.execute(f"DELETE FROM {tbl}")

        now = datetime.now(timezone.utc).isoformat()

        # ------------------------------------------------------------------
        # 1. RESCUE TEAMS (5 realistic demo teams in Assam flood corridor)
        # ------------------------------------------------------------------
        teams_data = [
            {
                "id": "11111111-1111-4111-8111-111111111101",
                "code": "NDRF-A1",
                "name": "Alpha Flood Boat Unit",
                "leader_name": "Insp. Rajiv Borah",
                "contact_phone": "+91-98640-11001",
                "contact_email": "alpha.demo@crisisgrid.local",
                "capabilities": ["Flood Rescue", "Evacuation", "Search and Rescue"],
                "member_count": 12,
                "availability": "deployed",
                "status": "on_site",
                "lat": 26.1880,
                "lng": 91.7410,
                "location_label": "Fancy Bazar River Ghat, Guwahati [DEMO]",
            },
            {
                "id": "11111111-1111-4111-8111-111111111102",
                "code": "SDRF-B2",
                "name": "Bravo Rapid Medical Unit",
                "leader_name": "Dr. Ananya Kalita",
                "contact_phone": "+91-98640-11002",
                "contact_email": "bravo.demo@crisisgrid.local",
                "capabilities": ["Medical Assistance", "Evacuation", "Flood Rescue"],
                "member_count": 8,
                "availability": "available",
                "status": "active",
                "lat": 26.1545,
                "lng": 91.7712,
                "location_label": "GMCH Staging Point, Bhangagarh [DEMO]",
            },
            {
                "id": "11111111-1111-4111-8111-111111111103",
                "code": "SDRF-C3",
                "name": "Charlie Search & Extraction",
                "leader_name": "Sub-Insp. Pranab Das",
                "contact_phone": "+91-98640-11003",
                "contact_email": "charlie.demo@crisisgrid.local",
                "capabilities": ["Search and Rescue", "Flood Rescue", "Relief Distribution"],
                "member_count": 10,
                "availability": "deployed",
                "status": "en_route",
                "lat": 26.1695,
                "lng": 91.5760,
                "location_label": "Sualkuchi Approach Road [DEMO]",
            },
            {
                "id": "11111111-1111-4111-8111-111111111104",
                "code": "FIRE-D4",
                "name": "Delta Fire & Hazmat Response",
                "leader_name": "Officer Bikash Gogoi",
                "contact_phone": "+91-98640-11004",
                "contact_email": "delta.demo@crisisgrid.local",
                "capabilities": ["Fire Response", "Search and Rescue", "Medical Assistance"],
                "member_count": 9,
                "availability": "available",
                "status": "active",
                "lat": 26.1445,
                "lng": 91.7362,
                "location_label": "Dispur Fire Station [DEMO]",
            },
            {
                "id": "11111111-1111-4111-8111-111111111105",
                "code": "REL-E5",
                "name": "Echo Relief Logistics Convoy",
                "leader_name": "Meera Sarmah",
                "contact_phone": "+91-98640-11005",
                "contact_email": "echo.demo@crisisgrid.local",
                "capabilities": ["Relief Distribution", "Evacuation"],
                "member_count": 14,
                "availability": "standby",
                "status": "active",
                "lat": 26.1210,
                "lng": 91.6150,
                "location_label": "Mirza Logistics Hub, Palasbari [DEMO]",
            },
        ]

        cap_col = col_capabilities()
        fac_col = col_facilities()
        geo_col = col_geojson()
        b_true = bool_param(True)
        b_false = bool_param(False)

        for t in teams_data:
            conn.execute(
                f"""
                INSERT INTO rescue_teams (
                  id, code, name, leader_name, contact_phone, contact_email, {cap_col},
                  member_count, availability, status, current_lat, current_lng, location_label,
                  location_source, location_updated_at, is_demo, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'demo_simulated', ?, ?, ?, ?)
                """,
                (
                    t["id"], t["code"], t["name"], t["leader_name"], t["contact_phone"],
                    t["contact_email"], array_param(t["capabilities"]), t["member_count"],
                    t["availability"], t["status"], t["lat"], t["lng"], t["location_label"],
                    _iso_ago(0.4), b_true, now, now,
                ),
            )
            conn.execute(
                """
                INSERT INTO team_members (id, team_id, full_name, specialty, phone, is_leader, is_active, is_demo, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (str(uuid.uuid4()), t["id"], t["leader_name"], t["capabilities"][0], t["contact_phone"], b_true, b_true, b_true, now),
            )

        # ------------------------------------------------------------------
        # 2. SHELTERS (4 operational camps) & RESOURCE INVENTORY
        # ------------------------------------------------------------------
        shelters_data = [
            {
                "id": "22222222-2222-4222-8222-222222222201",
                "code": "SHL-01",
                "name": "Cotton University Relief Camp [DEMO]",
                "address": "Panbazar, Guwahati, Assam",
                "district": "Kamrup Metropolitan",
                "lat": 26.1859,
                "lng": 91.7478,
                "total_capacity": 450,
                "current_occupancy": 388,
                "contact_person": "Sujata Baruah",
                "contact_phone": "+91-98640-22001",
                "operational_status": "near_capacity",
                "facilities": ["Medical Desk", "Drinking Water", "Power Backup", "Women & Child Zone"],
            },
            {
                "id": "22222222-2222-4222-8222-222222222202",
                "code": "SHL-02",
                "name": "North Guwahati High School Shelter [DEMO]",
                "address": "College Nagar, North Guwahati",
                "district": "Kamrup",
                "lat": 26.1972,
                "lng": 91.7185,
                "total_capacity": 320,
                "current_occupancy": 245,
                "contact_person": "Hemanta Hazarika",
                "contact_phone": "+91-98640-22002",
                "operational_status": "operational",
                "facilities": ["Community Kitchen", "Drinking Water", "First Aid"],
            },
            {
                "id": "22222222-2222-4222-8222-222222222203",
                "code": "SHL-03",
                "name": "Palasbari Community Hall [DEMO]",
                "address": "NH-17 Corridor, Palasbari",
                "district": "Kamrup",
                "lat": 26.1275,
                "lng": 91.5030,
                "total_capacity": 280,
                "current_occupancy": 274,
                "contact_person": "Rina Choudhury",
                "contact_phone": "+91-98640-22003",
                "operational_status": "full",
                "facilities": ["Boats Staging", "Kitchen", "Basic Medical"],
            },
            {
                "id": "22222222-2222-4222-8222-222222222204",
                "code": "SHL-04",
                "name": "Hajo Stadium Relief Facility [DEMO]",
                "address": "Hajo Town Center, Kamrup",
                "district": "Kamrup",
                "lat": 26.2455,
                "lng": 91.5260,
                "total_capacity": 500,
                "current_occupancy": 165,
                "contact_person": "Dipak Talukdar",
                "contact_phone": "+91-98640-22004",
                "operational_status": "operational",
                "facilities": ["Helipad Nearby", "Medical Triage", "Dry Storage", "Sanitation"],
            },
        ]

        for s in shelters_data:
            conn.execute(
                f"""
                INSERT INTO shelters (
                  id, code, name, address, district, lat, lng, total_capacity, current_occupancy,
                  contact_person, contact_phone, operational_status, {fac_col}, is_demo, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    s["id"], s["code"], s["name"], s["address"], s["district"], s["lat"], s["lng"],
                    s["total_capacity"], s["current_occupancy"], s["contact_person"], s["contact_phone"],
                    s["operational_status"], array_param(s["facilities"]), b_true, now, now,
                ),
            )

        resources_seed = [
            # SHL-01
            ("22222222-2222-4222-8222-222222222201", "food", "Dry Ration Packs", "kits", 420, 150, 130),
            ("22222222-2222-4222-8222-222222222201", "water", "Potable Water Bottles (1L)", "litres", 380, 500, 390),
            ("22222222-2222-4222-8222-222222222201", "medicines", "ORS & Fever Kits", "packs", 95, 100, 38),
            ("22222222-2222-4222-8222-222222222201", "blankets", "Thermal Blankets", "units", 310, 120, 20),
            # SHL-02
            ("22222222-2222-4222-8222-222222222202", "food", "Rice & Dal Sacks", "kg", 640, 200, 125),
            ("22222222-2222-4222-8222-222222222202", "water", "Purified Water Drums", "litres", 920, 400, 240),
            ("22222222-2222-4222-8222-222222222202", "first_aid", "Trauma First-Aid Kits", "kits", 28, 30, 8),
            # SHL-03 (critical shortages!)
            ("22222222-2222-4222-8222-222222222203", "food", "Cooked Meal / Ration Kits", "kits", 85, 220, 180),
            ("22222222-2222-4222-8222-222222222203", "water", "Drinking Water Tankers/Bottles", "litres", 210, 600, 275),
            ("22222222-2222-4222-8222-222222222203", "medicines", "Chlorine Tablets & Antibiotics", "strips", 40, 120, 45),
            ("22222222-2222-4222-8222-222222222203", "clothing", "Dry Clothing Sets", "sets", 110, 100, 25),
            # SHL-04 (well-stocked staging)
            ("22222222-2222-4222-8222-222222222204", "food", "Dry Ration Packs", "kits", 980, 250, 85),
            ("22222222-2222-4222-8222-222222222204", "water", "Potable Water Bottles (1L)", "litres", 2400, 600, 165),
            ("22222222-2222-4222-8222-222222222204", "medicines", "Emergency Medical Packs", "kits", 180, 60, 18),
            ("22222222-2222-4222-8222-222222222204", "blankets", "Tarpaulins & Blankets", "units", 520, 150, 30),
        ]

        for shl_id, rtype, name, unit, qty, min_th, est_daily in resources_seed:
            rid = str(uuid.uuid4())
            is_low = bool_param(qty <= min_th)
            conn.execute(
                """
                INSERT INTO shelter_resources (
                  id, shelter_id, resource_type, item_name, unit, quantity, min_threshold,
                  daily_consumption_estimate, is_low_stock, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (rid, shl_id, rtype, name, unit, qty, min_th, est_daily, is_low, now),
            )
            conn.execute(
                """
                INSERT INTO resource_transactions (
                  id, shelter_id, resource_id, transaction_type, quantity_delta,
                  previous_quantity, new_quantity, notes, created_at
                ) VALUES (?, ?, ?, 'incoming', ?, 0, ?, 'Initial DEMO scenario baseline stock', ?)
                """,
                (str(uuid.uuid4()), shl_id, rid, qty, qty, _iso_ago(14)),
            )

        # ------------------------------------------------------------------
        # 3. DEMO PROFILES (Clearly marked demonstration accounts)
        #    Note: Only created when DEMO_MODE=true; never production defaults.
        # ------------------------------------------------------------------
        demo_profiles = [
            (
                "33333333-3333-4333-8333-333333333301",
                "admin@crisisgrid.demo",
                "Arjun Mehta (Demo Admin)",
                "admin",
                "Assam SDMA Command Centre [DEMO]",
                hash_password("DemoAdmin#2026"),
                None,
                None,
            ),
            (
                "33333333-3333-4333-8333-333333333302",
                "rescue@crisisgrid.demo",
                "Insp. Rajiv Borah (Demo Rescue)",
                "rescue_member",
                "NDRF Alpha Flood Boat Unit [DEMO]",
                hash_password("DemoRescue#2026"),
                "11111111-1111-4111-8111-111111111101",
                None,
            ),
            (
                "33333333-3333-4333-8333-333333333303",
                "shelter@crisisgrid.demo",
                "Sujata Baruah (Demo Shelter Mgr)",
                "shelter_manager",
                "Cotton University Relief Camp [DEMO]",
                hash_password("DemoShelter#2026"),
                None,
                "22222222-2222-4222-8222-222222222201",
            ),
        ]
        for pid, email, fname, role, org, phash, tid, sid in demo_profiles:
            conn.execute(
                """
                INSERT INTO profiles (
                  id, email, full_name, role, organization, password_hash,
                  assigned_team_id, assigned_shelter_id, is_active, is_demo, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (pid, email, fname, role, org, phash, tid, sid, b_true, b_true, now, now),
            )

        # ------------------------------------------------------------------
        # 4. SATELLITE OBSERVATIONS & HOTSPOTS (Clearly labeled DEMO)
        # ------------------------------------------------------------------
        flood_obs_id = "44444444-4444-4444-8444-444444444401"
        flood_geojson = {
            "type": "FeatureCollection",
            "features": [
                {
                    "type": "Feature",
                    "properties": {
                        "name": "Lower Brahmaputra North Bank Inundation Zone [DEMO]",
                        "severity": "critical",
                        "estimated_area_sqkm": 24.8,
                        "provider": "Sentinel-1 SAR (Simulated Demo Layer)",
                    },
                    "geometry": {
                        "type": "Polygon",
                        "coordinates": [[
                            [91.47, 26.15], [91.55, 26.14], [91.64, 26.17],
                            [91.73, 26.19], [91.77, 26.21], [91.70, 26.23],
                            [91.59, 26.21], [91.50, 26.19], [91.47, 26.15],
                        ]],
                    },
                },
                {
                    "type": "Feature",
                    "properties": {
                        "name": "Palasbari–Chaygaon Low-Lying Overflow Belt [DEMO]",
                        "severity": "high",
                        "estimated_area_sqkm": 16.2,
                        "provider": "Sentinel-1 SAR (Simulated Demo Layer)",
                    },
                    "geometry": {
                        "type": "Polygon",
                        "coordinates": [[
                            [91.41, 26.08], [91.50, 26.09], [91.57, 26.12],
                            [91.53, 26.14], [91.44, 26.13], [91.41, 26.08],
                        ]],
                    },
                },
            ],
        }
        conn.execute(
            f"""
            INSERT INTO satellite_observations (
              id, provider, mission_or_product, hazard_type, region_name, acquisition_date,
              last_updated, verification_status, confidence_label, {geo_col}, metadata_json, is_demo
            ) VALUES (?, ?, ?, 'flood_extent', ?, ?, ?, 'demo_simulated', ?, ?, ?, ?)
            """,
            (
                flood_obs_id,
                "Copernicus Sentinel-1 [DEMO SIMULATED]",
                "S1A_IW_GRDH Simulated Flood Extent Mask",
                "Kamrup & Lower Brahmaputra Corridor, Assam",
                _iso_ago(5.5),
                _iso_ago(1.0),
                "Simulated SAR backscatter threshold (DEMO ONLY — NOT live satellite data)",
                json.dumps(flood_geojson),
                json.dumps({"orbit": "Descending", "polarization": "VH/VV", "total_area_sqkm": 41.0, "demo_disclaimer": "Synthetic polygon representing illustrative flood corridor"}),
                b_true,
            ),
        )

        fire_obs_id = "44444444-4444-4444-8444-444444444402"
        fire_geojson = {
            "type": "FeatureCollection",
            "features": [
                {
                    "type": "Feature",
                    "properties": {"name": "Simulated Thermal Anomaly — Garbhanga Ridge [DEMO]", "confidence": "nominal", "frp": 18.4},
                    "geometry": {"type": "Point", "coordinates": [91.692, 26.095]},
                }
            ],
        }
        conn.execute(
            f"""
            INSERT INTO satellite_observations (
              id, provider, mission_or_product, hazard_type, region_name, acquisition_date,
              last_updated, verification_status, confidence_label, {geo_col}, metadata_json, is_demo
            ) VALUES (?, ?, ?, 'active_fire', ?, ?, ?, 'demo_simulated', ?, ?, ?, ?)
            """,
            (
                fire_obs_id,
                "NASA FIRMS VIIRS [DEMO SIMULATED]",
                "VIIRS_SNPP_NRT Simulated Thermal Hotspots",
                "Garbhanga / Rani Forest Fringe, Kamrup",
                _iso_ago(3.2),
                _iso_ago(0.8),
                "Synthetic demonstration hotspots — configure NASA_FIRMS_MAP_KEY for live data",
                json.dumps(fire_geojson),
                json.dumps({"note": "Demo only"}),
                b_true,
            ),
        )

        hotspots_seed = [
            (flood_obs_id, "flood", 26.183, 91.689, "critical", 0.91, 5.2, "Copernicus Sentinel-1 [DEMO]", "Brahmaputra Embankment Stress Zone"),
            (flood_obs_id, "flood", 26.171, 91.584, "high", 0.84, 5.1, "Copernicus Sentinel-1 [DEMO]", "Sualkuchi Riverbank Overflow"),
            (flood_obs_id, "flood", 26.122, 91.495, "critical", 0.88, 5.0, "Copernicus Sentinel-1 [DEMO]", "Palasbari Lowland Submergence"),
            (flood_obs_id, "flood", 26.205, 91.630, "medium", 0.72, 4.8, "Copernicus Sentinel-1 [DEMO]", "North Bank Crop Inundation"),
            (fire_obs_id, "fire", 26.095, 91.692, "high", 0.79, 3.2, "NASA FIRMS [DEMO]", "Garbhanga Ridge Thermal Anomaly"),
            (fire_obs_id, "fire", 26.088, 91.704, "medium", 0.63, 3.1, "NASA FIRMS [DEMO]", "Rani Reserve Edge Heat Signature"),
        ]
        for obs_id, htype, lat, lng, sev, conf, hrs, prov, lbl in hotspots_seed:
            conn.execute(
                """
                INSERT INTO disaster_hotspots (
                  id, observation_id, hazard_type, lat, lng, severity, confidence,
                  detected_at, source_provider, verification_status, label, metadata_json, is_demo
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'demo_simulated', ?, '{}', ?)
                """,
                (str(uuid.uuid4()), obs_id, htype, lat, lng, sev, conf, _iso_ago(hrs), prov, lbl, b_true),
            )

        # ------------------------------------------------------------------
        # 5. INCIDENTS (14 realistic incidents across lifecycle + duplicates)
        # ------------------------------------------------------------------
        raw_incidents = [
            {
                "id": "55555555-5555-4555-8555-555555555501",
                "code": "CG-2026-1001",
                "category": "trapped_person",
                "title": "Family of 6 trapped on rooftop near Bharalu sluice gate",
                "desc": "Six family members including two children and an elderly grandmother are trapped on a rooftop surrounded by chest deep rapidly rising flood water near Bharalu embankment. Power is out and they are waving flashlights for boat rescue.",
                "addr": "Bharalumukh Embankment Lane 4, Guwahati",
                "district": "Kamrup Metropolitan",
                "lat": 26.1782, "lng": 91.7248,
                "affected": 6, "trapped": True, "medical": True, "fw": True,
                "status": "team_assigned", "hours": 4.2, "reporter": "Bimal Nath", "contact": "+91-94350-00101",
                "team_id": "11111111-1111-4111-8111-111111111101",
            },
            {
                "id": "55555555-5555-4555-8555-555555555502",
                "code": "CG-2026-1002",
                "category": "flood",
                "title": "Embankment seepage and water entering Palasbari homes",
                "desc": "River embankment wall partially collapsed near Palasbari ferry ghat. Flood water entered 35 ground floor houses rapidly and approach road is submerged blocking vehicles.",
                "addr": "Palasbari Ferry Ghat Road, Ward 3",
                "district": "Kamrup",
                "lat": 26.1288, "lng": 91.5072,
                "affected": 140, "trapped": False, "medical": False, "fw": True,
                "status": "verified", "hours": 3.5, "reporter": "Ramen Kalita", "contact": "+91-94350-00102",
            },
            {
                "id": "55555555-5555-4555-8555-555555555503",
                "code": "CG-2026-1003",
                "category": "flood",
                "title": "Embankment breach flooding homes at Palasbari ferry ghat",
                "desc": "Major embankment wall breach near Palasbari ferry ghat Ward 3. Flood water entering dozens of ground floor houses rapidly and main approach road is completely submerged.",
                "addr": "Near Palasbari Ferry Ghat, Ward 3",
                "district": "Kamrup",
                "lat": 26.1294, "lng": 91.5081,
                "affected": 120, "trapped": False, "medical": False, "fw": True,
                "status": "under_verification", "hours": 3.1, "reporter": "Anonymous Citizen", "contact": None,
            },
            {
                "id": "55555555-5555-4555-8555-555555555504",
                "code": "CG-2026-1004",
                "category": "medical_emergency",
                "title": "Pregnant woman in active labor stranded by flood water",
                "desc": "Pregnant woman in active labor cut off from main hospital due to waist deep water in Sualkuchi weaving colony. Urgent boat evacuation and paramedics required immediately.",
                "addr": "Sualkuchi East Colony, Kamrup",
                "district": "Kamrup",
                "lat": 26.1678, "lng": 91.5735,
                "affected": 2, "trapped": True, "medical": True, "fw": False,
                "status": "in_progress", "hours": 2.4, "reporter": "Parvati Das", "contact": "+91-94350-00104",
                "team_id": "11111111-1111-4111-8111-111111111103",
            },
            {
                "id": "55555555-5555-4555-8555-555555555505",
                "code": "CG-2026-1005",
                "category": "infrastructure_damage",
                "title": "Cracked culvert & tilted bridge pillar on Hajo approach",
                "desc": "Concrete bridge pillar cracked and tilted during strong river current. Unsafe for ambulances and heavy relief trucks crossing to Hajo.",
                "addr": "Hajo–Amingaon Connector Culvert",
                "district": "Kamrup",
                "lat": 26.2190, "lng": 91.6110,
                "affected": 500, "trapped": False, "medical": False, "fw": False,
                "status": "verified", "hours": 6.5, "reporter": "PWD Field Inspector", "contact": "+91-94350-00105",
            },
            {
                "id": "55555555-5555-4555-8555-555555555506",
                "code": "CG-2026-1006",
                "category": "food_water_shortage",
                "title": "Drinking water & baby formula exhausted in Chaygaon hamlet",
                "desc": "Isolated village has no clean drinking water as all hand pumps are submerged in dirty flood water. Urgent need for bottled water, chlorine tablets, and baby milk formula for 85 residents.",
                "addr": "Boko–Chaygaon Riverbank Hamlet",
                "district": "Kamrup",
                "lat": 26.0580, "lng": 91.3750,
                "affected": 85, "trapped": False, "medical": False, "fw": True,
                "status": "ai_analysed", "hours": 5.0, "reporter": "Kishore Rabha", "contact": "+91-94350-00106",
            },
            {
                "id": "55555555-5555-4555-8555-555555555507",
                "code": "CG-2026-1007",
                "category": "fire",
                "title": "Short-circuit electrical fire near flooded warehouse depot",
                "desc": "Waterlogged transformer exploded causing electrical fire spreading toward dry timber stalls and warehouse storage. Thick black smoke visible from main road.",
                "addr": "Azara Industrial Fringe, Guwahati",
                "district": "Kamrup Metropolitan",
                "lat": 26.1355, "lng": 91.6225,
                "affected": 25, "trapped": False, "medical": True, "fw": False,
                "status": "under_verification", "hours": 1.4, "reporter": "Niraj Sharma", "contact": "+91-94350-00107",
            },
            {
                "id": "55555555-5555-4555-8555-555555555508",
                "code": "CG-2026-1008",
                "category": "landslide",
                "title": "Landslide mud & boulders blocking Kamakhya hillside road",
                "desc": "Heavy monsoon rain triggered landslide mud and boulders shutting down only access road to uphill homes. Fallen electricity pole sparking on roadside.",
                "addr": "Nilachal Foothills Access Road",
                "district": "Kamrup Metropolitan",
                "lat": 26.1652, "lng": 91.7068,
                "affected": 60, "trapped": False, "medical": False, "fw": False,
                "status": "verified", "hours": 7.8, "reporter": "Ward Volunteer", "contact": "+91-94350-00108",
            },
            {
                "id": "55555555-5555-4555-8555-555555555509",
                "code": "CG-2026-1009",
                "category": "medical_emergency",
                "title": "Snakebite victim needing antivenom evacuation",
                "desc": "Middle-aged farmer suffered snakebite while moving livestock from flooded field. Requires immediate antivenom and urgent ambulance transfer to GMCH.",
                "addr": "Rani Tea Estate Lower Line",
                "district": "Kamrup",
                "lat": 26.0715, "lng": 91.6480,
                "affected": 1, "trapped": False, "medical": True, "fw": False,
                "status": "ai_analysed", "hours": 0.9, "reporter": "Mantu Boro", "contact": "+91-94350-00109",
            },
            {
                "id": "55555555-5555-4555-8555-555555555510",
                "code": "CG-2026-1010",
                "category": "flood",
                "title": "Waterlogging cleared around Dispur Secretariat annex",
                "desc": "Severe drain overflow caused ankle to knee deep waterlogging on service lane. Municipal pump crews cleared obstruction and water receded.",
                "addr": "Dispur GS Road Service Lane",
                "district": "Kamrup Metropolitan",
                "lat": 26.1432, "lng": 91.7890,
                "affected": 18, "trapped": False, "medical": False, "fw": False,
                "status": "resolved", "hours": 18.0, "reporter": "Traffic Control Desk", "contact": "+91-94350-00110",
                "resolution": "Storm drain debris cleared; traffic resumed normally.",
            },
            {
                "id": "55555555-5555-4555-8555-555555555511",
                "code": "CG-2026-1011",
                "category": "food_water_shortage",
                "title": "Dry ration stock dropping at North Guwahati camp annex",
                "desc": "Community kitchen at secondary school wing running short on rice dal and drinking water for forty newly displaced families arriving by ferry.",
                "addr": "North Guwahati Ferry Terminal Annex",
                "district": "Kamrup",
                "lat": 26.1920, "lng": 91.7290,
                "affected": 160, "trapped": False, "medical": False, "fw": True,
                "status": "resolved", "hours": 24.5, "reporter": "Volunteer Coordinator", "contact": "+91-94350-00111",
                "resolution": "Dispatched 150 ration kits and 600L potable water from Hajo hub.",
            },
            {
                "id": "55555555-5555-4555-8555-555555555512",
                "code": "CG-2026-1012",
                "category": "infrastructure_damage",
                "title": "Fallen high-tension pole across Mirza market lane",
                "desc": "High tension power pole fallen across street blocking evacuation vans. Live wires disconnected by electricity board, awaiting debris removal.",
                "addr": "Mirza Weekly Market Square",
                "district": "Kamrup",
                "lat": 26.1145, "lng": 91.5715,
                "affected": 40, "trapped": False, "medical": False, "fw": False,
                "status": "reported", "hours": 1.1, "reporter": "Shopkeepers Assoc.", "contact": "+91-94350-00112",
            },
            {
                "id": "55555555-5555-4555-8555-555555555513",
                "code": "CG-2026-1013",
                "category": "trapped_person",
                "title": "Four workers stranded on sandbar ferry near Umananda",
                "desc": "Engine stalled on small wooden boat carrying four construction workers; stranded on isolated river island sandbar cut off by strong current.",
                "addr": "Brahmaputra Channel West of Umananda",
                "district": "Kamrup Metropolitan",
                "lat": 26.1965, "lng": 91.7418,
                "affected": 4, "trapped": True, "medical": False, "fw": False,
                "status": "resolved", "hours": 12.0, "reporter": "River Police Watch", "contact": "+91-94350-00113",
                "resolution": "All four workers evacuated safely via inflatable rescue boat.",
            },
            {
                "id": "55555555-5555-4555-8555-555555555514",
                "code": "CG-2026-1014",
                "category": "other",
                "title": "Volunteer group offering 3 inflatable boats & tarpaulins",
                "desc": "Local youth volunteer group asking where to drop spare tarpaulins and three inflatable boats to coordinate safely with district officials.",
                "addr": "Amingaon Stadium Gate 2",
                "district": "Kamrup",
                "lat": 26.1852, "lng": 91.6815,
                "affected": 0, "trapped": False, "medical": False, "fw": False,
                "status": "ai_analysed", "hours": 8.6, "reporter": "Assam Youth Volunteers", "contact": "+91-94350-00114",
            },
        ]

        existing_candidates: List[Dict[str, Any]] = []

        for item in raw_incidents:
            sub_ts = _iso_ago(item["hours"])
            ai = analyse_incident(
                title=item["title"],
                description=item["desc"],
                reported_category=item["category"],
                location_address=item["addr"],
                lat=item["lat"],
                lng=item["lng"],
                people_affected=item["affected"],
                anyone_trapped=item["trapped"],
                medical_required=item["medical"],
                food_water_required=item["fw"],
                submitted_at=sub_ts,
                has_image=False,
                image_dhash=None,
                existing_candidates=existing_candidates,
            )

            verified_by = "33333333-3333-4333-8333-333333333301" if item["status"] in ("verified", "team_assigned", "in_progress", "resolved") else None
            verified_at = _iso_ago(max(0.2, item["hours"] - 0.5)) if verified_by else None
            resolved_at = _iso_ago(max(0.1, item["hours"] - 2.0)) if item["status"] == "resolved" else None

            conn.execute(
                """
                INSERT INTO incidents (
                  id, tracking_code, reported_category, title, description, location_address, district,
                  lat, lng, location_source, people_affected, anyone_trapped, medical_required,
                  food_water_required, reporter_name, reporter_contact, submitted_at, status,
                  verified_category, final_priority, verified_by, verified_at, resolution_notes,
                  resolved_at, is_demo, data_source, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'demo_simulated', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'DEMO_SCENARIO_ASSAM_FLOOD_2026', ?, ?)
                """,
                (
                    item["id"], item["code"], item["category"], item["title"], item["desc"],
                    item["addr"], item["district"], item["lat"], item["lng"], item["affected"],
                    bool_param(item["trapped"]), bool_param(item["medical"]), bool_param(item["fw"]),
                    item["reporter"], item["contact"], sub_ts, item["status"],
                    ai["predicted_category"] if verified_by else None,
                    ai["recommended_priority"],
                    verified_by, verified_at, item.get("resolution"), resolved_at, b_true, sub_ts, now,
                ),
            )

            conn.execute(
                """
                INSERT INTO incident_ai_analysis (
                  id, incident_id, predicted_category, category_confidence, top_categories_json,
                  recommended_priority, priority_score, priority_factors_json, ai_summary,
                  potential_duplicates_json, model_name, similarity_engine, disclaimer, analysed_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    str(uuid.uuid4()), item["id"], ai["predicted_category"], ai["category_confidence"],
                    json.dumps(ai["top_categories"]), ai["recommended_priority"], ai["priority_score"],
                    json.dumps(ai["priority_factors"]), ai["ai_summary"],
                    json.dumps(ai["potential_duplicates"]), ai["model_name"], ai["similarity_engine"],
                    ai["disclaimer"], sub_ts,
                ),
            )

            conn.execute(
                """
                INSERT INTO incident_status_history (id, incident_id, from_status, to_status, changed_by_role, reason, is_public, created_at)
                VALUES (?, ?, NULL, 'reported', 'citizen', 'Submitted via DEMO scenario generator', ?, ?)
                """,
                (str(uuid.uuid4()), item["id"], b_true, sub_ts),
            )
            if item["status"] != "reported":
                conn.execute(
                    """
                    INSERT INTO incident_status_history (id, incident_id, from_status, to_status, changed_by, changed_by_role, reason, is_public, created_at)
                    VALUES (?, ?, 'reported', ?, ?, 'admin', 'Demo scenario progression', ?, ?)
                    """,
                    (str(uuid.uuid4()), item["id"], item["status"], verified_by, b_true, _iso_ago(max(0.1, item["hours"] - 0.3))),
                )

            if item.get("team_id"):
                a_status = "on_site" if item["status"] == "team_assigned" else "en_route"
                conn.execute(
                    """
                    INSERT INTO team_assignments (
                      id, incident_id, team_id, assigned_by, assignment_status, dispatch_notes,
                      field_notes, assigned_at, updated_at
                    ) VALUES (?, ?, ?, '33333333-3333-4333-8333-333333333301', ?, ?, ?, ?, ?)
                    """,
                    (
                        str(uuid.uuid4()), item["id"], item["team_id"], a_status,
                        "Human-approved dispatch for priority life-safety extraction [DEMO].",
                        "Boat crew launched from ghat; approaching waterlogged lane." if a_status == "on_site" else "Medical kayak en route via west channel.",
                        _iso_ago(max(0.2, item["hours"] - 0.4)), _iso_ago(0.3),
                    ),
                )

            existing_candidates.append({
                "id": item["id"],
                "tracking_code": item["code"],
                "title": item["title"],
                "description": item["desc"],
                "location_address": item["addr"],
                "lat": item["lat"],
                "lng": item["lng"],
                "submitted_at": sub_ts,
                "status": item["status"],
                "image_dhash": None,
            })

        # Notifications
        notifs = [
            ("critical", "Possible Duplicate Detected [DEMO]", "CG-2026-1003 closely matches CG-2026-1002 near Palasbari Ferry Ghat. Human review required.", "/command/incidents"),
            ("critical", "Critical Resource Shortage [DEMO]", "Palasbari Community Hall (SHL-03) water & ration stocks are below minimum thresholds.", "/command/shelters"),
            ("warning", "Priority Medical Evacuation [DEMO]", "CG-2026-1004 (Sualkuchi) flagged trapped + medical required; Bravo/Charlie units coordinated.", "/command/incidents"),
            ("info", "Simulated Satellite Layer Loaded", "Sentinel-1 & NASA FIRMS overlays are currently showing clearly labeled DEMO data.", "/command/map"),
        ]
        for sev, title, msg, link in notifs:
            conn.execute(
                """
                INSERT INTO notifications (id, recipient_role, severity, title, message, link_path, is_read, created_at)
                VALUES (?, 'admin', ?, ?, ?, ?, ?, ?)
                """,
                (str(uuid.uuid4()), sev, title, msg, link, b_false, now),
            )

        conn.execute(
            """
            INSERT INTO audit_logs (id, actor_email, actor_role, action, entity_type, entity_id, details_json, created_at)
            VALUES (?, 'system', 'system', 'DEMO_SCENARIO_SEEDED', 'scenario', 'assam_flood_2026', ?, ?)
            """,
            (str(uuid.uuid4()), json.dumps({"incidents": len(raw_incidents), "teams": len(teams_data), "shelters": len(shelters_data)}), now),
        )

    return {"seeded": True, "incidents": len(raw_incidents), "teams": len(teams_data), "shelters": len(shelters_data)}
