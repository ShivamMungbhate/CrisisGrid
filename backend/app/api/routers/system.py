"""System health, notifications, audit log, and Demo Scenario Control endpoints."""
from __future__ import annotations

import json
import random
import uuid
from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException

from app.core.audit import create_notification, log_audit, utc_now_iso
from app.core.config import settings
from app.core.security import require_roles
from app.db.adapter import bool_param, json_value
from app.db.database import get_db
from app.db.seed import seed_demo_data
from app.schemas.models import DemoSimulateIncidentRequest
from app.services.ai.pipeline import analyse_incident
from app.services.satellite.registry import list_provider_statuses

router = APIRouter(tags=["System & Demo Controls"])


@router.get("/health")
def health_check():
    return {
        "status": "ok",
        "service": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "database_mode": settings.DATABASE_MODE,
        "demo_mode": settings.DEMO_MODE,
        "satellite_providers": len(list_provider_statuses()),
    }


@router.get("/notifications")
def list_notifications(user: Dict[str, Any] = Depends(require_roles("admin", "rescue_member", "shelter_manager"))):
    with get_db() as conn:
        if user["role"] == "admin":
            rows = conn.execute(
                "SELECT * FROM notifications ORDER BY created_at DESC LIMIT 30"
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM notifications WHERE recipient_role IN (?, 'all') OR recipient_profile_id = ? ORDER BY created_at DESC LIMIT 20",
                (user["role"], user["id"]),
            ).fetchall()
    return {
        "notifications": [{**dict(r), "is_read": bool(r["is_read"])} for r in rows],
        "unread_count": sum(1 for r in rows if not r["is_read"]),
    }


@router.post("/notifications/{notification_id}/read")
def mark_notification_read(
    notification_id: str,
    user: Dict[str, Any] = Depends(require_roles("admin", "rescue_member", "shelter_manager")),
):
    with get_db() as conn:
        if user["role"] == "admin":
            conn.execute("UPDATE notifications SET is_read = ? WHERE id = ?", (bool_param(True), notification_id))
        else:
            conn.execute(
                "UPDATE notifications SET is_read = ? WHERE id = ? AND (recipient_role IN (?, 'all') OR recipient_profile_id = ?)",
                (bool_param(True), notification_id, user["role"], user["id"]),
            )
    return {"status": "ok"}


@router.post("/notifications/read-all")
def mark_all_read(user: Dict[str, Any] = Depends(require_roles("admin", "rescue_member", "shelter_manager"))):
    with get_db() as conn:
        if user["role"] == "admin":
            conn.execute("UPDATE notifications SET is_read = ?", (bool_param(True),))
        else:
            conn.execute(
                "UPDATE notifications SET is_read = ? WHERE recipient_role IN (?, 'all')",
                (bool_param(True), user["role"]),
            )
    return {"status": "ok"}


@router.get("/audit-logs")
def get_audit_logs(user: Dict[str, Any] = Depends(require_roles("admin"))):
    with get_db() as conn:
        rows = conn.execute(
            "SELECT * FROM audit_logs ORDER BY created_at DESC LIMIT 120"
        ).fetchall()
    return {
        "logs": [
            {
                "id": r["id"],
                "actor_email": r["actor_email"],
                "actor_role": r["actor_role"],
                "action": r["action"],
                "entity_type": r["entity_type"],
                "entity_id": r["entity_id"],
                "details": json_value(r["details_json"], {}),
                "created_at": r["created_at"],
            }
            for r in rows
        ]
    }


@router.post("/demo/reset")
def reset_demo_scenario(user: Dict[str, Any] = Depends(require_roles("admin"))):
    if not settings.DEMO_MODE:
        raise HTTPException(status_code=403, detail="DEMO_MODE is disabled on this deployment.")
    result = seed_demo_data(force_reset=True)
    log_audit("DEMO_SCENARIO_RESET", "scenario", "assam_flood_2026", actor=user, details=result)
    return {"status": "reset", "result": result}


@router.post("/demo/simulate-incident", status_code=201)
def simulate_incoming_incident(
    payload: DemoSimulateIncidentRequest,
    user: Dict[str, Any] = Depends(require_roles("admin")),
):
    if not settings.DEMO_MODE:
        raise HTTPException(status_code=403, detail="DEMO_MODE is disabled on this deployment.")

    templates = {
        "flood_rooftop": {
            "category": "trapped_person",
            "title": "[DEMO] 5 residents stranded on Pandu terrace by rising river",
            "desc": "SIMULATED REPORT: Five residents including one infant trapped on second-floor terrace as Brahmaputra water rises fast around Pandu ghat lanes. Urgent boat extraction requested.",
            "addr": "Pandu Riverbank Lane 2, Guwahati [DEMO]",
            "district": "Kamrup Metropolitan",
            "lat": 26.1715, "lng": 91.6820,
            "affected": 5, "trapped": True, "medical": False, "fw": True,
        },
        "medical_boat": {
            "category": "medical_emergency",
            "title": "[DEMO] Elderly cardiac patient cut off near Sualkuchi ghat",
            "desc": "SIMULATED REPORT: 72-year-old man experiencing severe chest pain requires oxygen cylinder and urgent ambulance evacuation across flooded road.",
            "addr": "Sualkuchi South Ghat Road [DEMO]",
            "district": "Kamrup",
            "lat": 26.1642, "lng": 91.5648,
            "affected": 2, "trapped": False, "medical": True, "fw": False,
        },
        "duplicate_embankment": {
            "category": "flood",
            "title": "[DEMO] Flooding near Palasbari ferry ghat embankment breach",
            "desc": "SIMULATED REPORT: River embankment wall breached near Palasbari ferry ghat Ward 3. Flood water entering homes rapidly and approach road is submerged.",
            "addr": "Palasbari Ferry Ghat, Ward 3 [DEMO]",
            "district": "Kamrup",
            "lat": 26.1290, "lng": 91.5076,
            "affected": 130, "trapped": False, "medical": False, "fw": True,
        },
        "landslide_road": {
            "category": "landslide",
            "title": "[DEMO] Mudslide blocking Jalukbari bypass service lane",
            "desc": "SIMULATED REPORT: Heavy rain washed mud and boulders onto Jalukbari hillside connector blocking relief vans from reaching western camps.",
            "addr": "Jalukbari Bypass Hill Fringe [DEMO]",
            "district": "Kamrup Metropolitan",
            "lat": 26.1495, "lng": 91.6625,
            "affected": 35, "trapped": False, "medical": False, "fw": False,
        },
    }
    tpl = templates[payload.scenario or "flood_rooftop"]
    now = utc_now_iso()
    inc_id = str(uuid.uuid4())
    code = f"CG-DEMO-{random.randint(3000, 9999)}"

    with get_db() as conn:
        candidates = [
            dict(r)
            for r in conn.execute(
                "SELECT id, tracking_code, title, description, location_address, lat, lng, submitted_at, status, NULL AS image_dhash FROM incidents LIMIT 150"
            ).fetchall()
        ]
        ai = analyse_incident(
            title=tpl["title"],
            description=tpl["desc"],
            reported_category=tpl["category"],
            location_address=tpl["addr"],
            lat=tpl["lat"],
            lng=tpl["lng"],
            people_affected=tpl["affected"],
            anyone_trapped=tpl["trapped"],
            medical_required=tpl["medical"],
            food_water_required=tpl["fw"],
            submitted_at=now,
            has_image=False,
            image_dhash=None,
            existing_candidates=candidates,
        )
        conn.execute(
            """
            INSERT INTO incidents (
              id, tracking_code, reported_category, title, description, location_address, district,
              lat, lng, location_source, people_affected, anyone_trapped, medical_required,
              food_water_required, reporter_name, submitted_at, status, final_priority,
              is_demo, data_source, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'demo_simulated', ?, ?, ?, ?, 'Demo Simulator', ?, 'ai_analysed', ?, ?, 'DEMO_SIMULATED_LIVE_INJECT', ?, ?)
            """,
            (
                inc_id, code, tpl["category"], tpl["title"], tpl["desc"], tpl["addr"],
                tpl["district"], tpl["lat"], tpl["lng"], tpl["affected"],
                bool_param(tpl["trapped"]), bool_param(tpl["medical"]), bool_param(tpl["fw"]),
                now, ai["recommended_priority"], bool_param(True), now, now,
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
                str(uuid.uuid4()), inc_id, ai["predicted_category"], ai["category_confidence"],
                json.dumps(ai["top_categories"]), ai["recommended_priority"], ai["priority_score"],
                json.dumps(ai["priority_factors"]), ai["ai_summary"],
                json.dumps(ai["potential_duplicates"]), ai["model_name"], ai["similarity_engine"],
                ai["disclaimer"], now,
            ),
        )
        conn.execute(
            """
            INSERT INTO incident_status_history (id, incident_id, from_status, to_status, changed_by_role, reason, is_public, created_at)
            VALUES (?, ?, NULL, 'ai_analysed', 'system', 'Injected via Demo Scenario Control and analysed by AI triage engine', ?, ?)
            """,
            (str(uuid.uuid4()), inc_id, bool_param(True), now),
        )

    create_notification(
        title=f"Simulated Alert: {code}",
        message=f"{tpl['title']} — AI priority: {ai['recommended_priority'].upper()}",
        severity="critical" if ai["recommended_priority"] == "critical" else "warning",
        recipient_role="admin",
        link_path="/command/incidents",
    )
    log_audit("DEMO_INCIDENT_SIMULATED", "incident", inc_id, actor=user, details={"code": code, "scenario": payload.scenario})
    return {"id": inc_id, "tracking_code": code, "ai_analysis": ai}
