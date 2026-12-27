"""Incidents API: public reporting, public tracking, AI triage, file uploads, and admin management."""
from __future__ import annotations

import json
import re
import secrets
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from fastapi.responses import FileResponse

from app.core.audit import create_notification, log_audit, utc_now_iso
from app.core.config import settings
from app.core.security import get_optional_user, rate_limit, require_roles
from app.db.adapter import bool_param, json_value, like_op
from app.db.database import get_db
from app.schemas.models import IncidentCreateRequest, IncidentUpdateRequest
from app.services.ai.duplicate_detector import compute_image_dhash
from app.services.ai.pipeline import analyse_incident

router = APIRouter(prefix="/incidents", tags=["Incidents"])


_TRACKING_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def _generate_tracking_code(conn) -> str:
    """Generate a long, cryptographically random, unguessable tracking code (60 bits entropy)."""
    year = datetime.now(timezone.utc).year
    for _ in range(25):
        token = "".join(secrets.choice(_TRACKING_ALPHABET) for _ in range(12))
        code = f"CG-{year}-{token}"
        exists = conn.execute("SELECT 1 FROM incidents WHERE tracking_code = ?", (code,)).fetchone()
        if not exists:
            return code
    return f"CG-{year}-{secrets.token_hex(8).upper()}"


def _sanitize_filename(name: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9._-]", "_", Path(name).name)
    return cleaned[:80] or "upload.jpg"


def _fetch_candidates_for_dedup(conn, exclude_id: Optional[str] = None) -> List[Dict[str, Any]]:
    query = """
        SELECT i.id, i.tracking_code, i.title, i.description, i.location_address,
               i.lat, i.lng, i.submitted_at, i.status,
               (SELECT a.image_dhash FROM incident_attachments a
                WHERE a.incident_id = i.id AND a.image_dhash IS NOT NULL
                ORDER BY a.created_at ASC LIMIT 1) AS image_dhash
        FROM incidents i
        WHERE i.status NOT IN ('rejected')
    """
    params: list = []
    if exclude_id:
        query += " AND i.id != ?"
        params.append(exclude_id)
    query += " ORDER BY i.submitted_at DESC LIMIT 200"
    return [dict(r) for r in conn.execute(query, params).fetchall()]


def _serialize_incident(conn, row: Any, include_private: bool = True) -> Dict[str, Any]:
    inc = dict(row)
    inc["anyone_trapped"] = bool(inc["anyone_trapped"])
    inc["medical_required"] = bool(inc["medical_required"])
    inc["food_water_required"] = bool(inc["food_water_required"])
    inc["priority_overridden"] = bool(inc["priority_overridden"])
    inc["is_demo"] = bool(inc["is_demo"])

    ai_row = conn.execute(
        "SELECT * FROM incident_ai_analysis WHERE incident_id = ?", (inc["id"],)
    ).fetchone()
    if ai_row:
        inc["ai_analysis"] = {
            "predicted_category": ai_row["predicted_category"],
            "category_confidence": ai_row["category_confidence"],
            "top_categories": json_value(ai_row["top_categories_json"], []),
            "recommended_priority": ai_row["recommended_priority"],
            "priority_score": ai_row["priority_score"],
            "priority_factors": json_value(ai_row["priority_factors_json"], []),
            "ai_summary": ai_row["ai_summary"],
            "potential_duplicates": json_value(ai_row["potential_duplicates_json"], []),
            "model_name": ai_row["model_name"],
            "similarity_engine": ai_row["similarity_engine"],
            "disclaimer": ai_row["disclaimer"],
            "analysed_at": ai_row["analysed_at"],
        }
    else:
        inc["ai_analysis"] = None

    att_rows = conn.execute(
        "SELECT id, original_filename, mime_type, size_bytes, attachment_kind, created_at FROM incident_attachments WHERE incident_id = ? ORDER BY created_at ASC",
        (inc["id"],),
    ).fetchall()
    inc["attachments"] = [
        {**dict(a), "url": f"/api/v1/incidents/{inc['id']}/attachments/{a['id']}"}
        for a in att_rows
    ]

    assign_rows = conn.execute(
        """
        SELECT ta.id, ta.team_id, ta.assignment_status, ta.dispatch_notes, ta.field_notes,
               ta.assigned_at, ta.updated_at, ta.completed_at,
               rt.code AS team_code, rt.name AS team_name, rt.leader_name, rt.contact_phone
        FROM team_assignments ta
        JOIN rescue_teams rt ON rt.id = ta.team_id
        WHERE ta.incident_id = ?
        ORDER BY ta.assigned_at DESC
        """,
        (inc["id"],),
    ).fetchall()
    inc["assignments"] = [dict(r) for r in assign_rows]

    hist_params: list = [inc["id"]]
    pub_clause = ""
    if not include_private:
        pub_clause = "AND is_public = ?"
        hist_params.append(bool_param(True))
    hist_rows = conn.execute(
        f"""
        SELECT id, from_status, to_status, changed_by_role, reason, is_public, created_at
        FROM incident_status_history
        WHERE incident_id = ? {pub_clause}
        ORDER BY created_at ASC
        """,
        hist_params,
    ).fetchall()
    inc["status_history"] = [{**dict(h), "is_public": bool(h["is_public"])} for h in hist_rows]

    if not include_private:
        inc.pop("internal_notes", None)
        inc.pop("reporter_contact", None)
        inc.pop("reporter_name", None)
        if inc.get("ai_analysis"):
            inc["ai_analysis"] = {
                "predicted_category": inc["ai_analysis"]["predicted_category"],
                "recommended_priority": inc["ai_analysis"]["recommended_priority"],
                "disclaimer": inc["ai_analysis"]["disclaimer"],
            }
    return inc


@router.post("/submit", status_code=201, dependencies=[Depends(rate_limit("submit_incident", max_requests=20, window_seconds=60))])
async def submit_public_incident(
    reported_category: str = Form(...),
    title: str = Form(...),
    description: str = Form(...),
    location_address: str = Form(...),
    district: Optional[str] = Form(default=None),
    lat: Optional[float] = Form(default=None),
    lng: Optional[float] = Form(default=None),
    location_source: str = Form(default="manual_text"),
    people_affected: int = Form(default=1),
    anyone_trapped: bool = Form(default=False),
    medical_required: bool = Form(default=False),
    food_water_required: bool = Form(default=False),
    reporter_name: Optional[str] = Form(default=None),
    reporter_contact: Optional[str] = Form(default=None),
    image: Optional[UploadFile] = File(default=None),
    user: Optional[Dict[str, Any]] = Depends(get_optional_user),
):
    # Validate core fields via Pydantic
    validated = IncidentCreateRequest(
        reported_category=reported_category,  # type: ignore[arg-type]
        title=title.strip(),
        description=description.strip(),
        location_address=location_address.strip(),
        district=district.strip() if district else None,
        lat=lat,
        lng=lng,
        location_source=location_source,  # type: ignore[arg-type]
        people_affected=people_affected,
        anyone_trapped=anyone_trapped,
        medical_required=medical_required,
        food_water_required=food_water_required,
        reporter_name=reporter_name.strip() if reporter_name else None,
        reporter_contact=reporter_contact.strip() if reporter_contact else None,
    )

    # Validate optional uploaded image safely
    saved_attachment: Optional[Dict[str, Any]] = None
    image_dhash: Optional[str] = None
    if image and image.filename:
        if image.content_type not in settings.ALLOWED_IMAGE_TYPES:
            raise HTTPException(
                status_code=400,
                detail="Only JPEG, PNG, or WebP images are accepted.",
            )
        ext = Path(image.filename).suffix.lower()
        if ext not in settings.ALLOWED_IMAGE_EXTS:
            ext = ".jpg"
        data = await image.read()
        max_bytes = settings.MAX_UPLOAD_MB * 1024 * 1024
        if len(data) == 0 or len(data) > max_bytes:
            raise HTTPException(
                status_code=400,
                detail=f"Image size must be between 1 byte and {settings.MAX_UPLOAD_MB} MB.",
            )
        safe_name = f"{uuid.uuid4().hex}{ext}"
        dest = settings.UPLOAD_DIR / safe_name
        dest.write_bytes(data)
        image_dhash = compute_image_dhash(dest)
        saved_attachment = {
            "id": str(uuid.uuid4()),
            "storage_path": safe_name,
            "original_filename": _sanitize_filename(image.filename),
            "mime_type": image.content_type,
            "size_bytes": len(data),
            "image_dhash": image_dhash,
        }

    now = utc_now_iso()
    inc_id = str(uuid.uuid4())

    with get_db() as conn:
        tracking_code = _generate_tracking_code(conn)
        candidates = _fetch_candidates_for_dedup(conn)
        ai = analyse_incident(
            title=validated.title,
            description=validated.description,
            reported_category=validated.reported_category,
            location_address=validated.location_address,
            lat=validated.lat,
            lng=validated.lng,
            people_affected=validated.people_affected,
            anyone_trapped=validated.anyone_trapped,
            medical_required=validated.medical_required,
            food_water_required=validated.food_water_required,
            submitted_at=now,
            has_image=saved_attachment is not None,
            image_dhash=image_dhash,
            existing_candidates=candidates,
        )

        conn.execute(
            """
            INSERT INTO incidents (
              id, tracking_code, reported_category, title, description, location_address, district,
              lat, lng, location_source, people_affected, anyone_trapped, medical_required,
              food_water_required, reporter_name, reporter_contact, reported_by_profile_id,
              submitted_at, status, final_priority, is_demo, data_source, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'ai_analysed', ?, ?, 'citizen_portal', ?, ?)
            """,
            (
                inc_id, tracking_code, validated.reported_category, validated.title,
                validated.description, validated.location_address, validated.district,
                validated.lat, validated.lng, validated.location_source, validated.people_affected,
                bool_param(validated.anyone_trapped), bool_param(validated.medical_required),
                bool_param(validated.food_water_required), validated.reporter_name,
                validated.reporter_contact, user["id"] if user else None, now,
                ai["recommended_priority"], bool_param(False), now, now,
            ),
        )

        if saved_attachment:
            conn.execute(
                """
                INSERT INTO incident_attachments (
                  id, incident_id, storage_path, original_filename, mime_type, size_bytes,
                  attachment_kind, uploaded_by, image_dhash, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, 'citizen_report', ?, ?, ?)
                """,
                (
                    saved_attachment["id"], inc_id, saved_attachment["storage_path"],
                    saved_attachment["original_filename"], saved_attachment["mime_type"],
                    saved_attachment["size_bytes"], user["id"] if user else None,
                    saved_attachment["image_dhash"], now,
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
                json.dumps(ai["potential_duplicates"]), ai["model_name"],
                ai["similarity_engine"], ai["disclaimer"], now,
            ),
        )

        conn.execute(
            """
            INSERT INTO incident_status_history (id, incident_id, from_status, to_status, changed_by_role, reason, is_public, created_at)
            VALUES (?, ?, NULL, 'reported', 'citizen', 'Emergency report submitted by citizen', ?, ?)
            """,
            (str(uuid.uuid4()), inc_id, bool_param(True), now),
        )
        conn.execute(
            """
            INSERT INTO incident_status_history (id, incident_id, from_status, to_status, changed_by_role, reason, is_public, created_at)
            VALUES (?, ?, 'reported', 'ai_analysed', 'system', 'Automated baseline AI triage completed (awaiting human verification)', ?, ?)
            """,
            (str(uuid.uuid4()), inc_id, bool_param(True), now),
        )

    sev = "critical" if ai["recommended_priority"] == "critical" else ("warning" if ai["recommended_priority"] == "high" else "info")
    create_notification(
        title=f"New {ai['recommended_priority'].upper()} Incident: {tracking_code}",
        message=f"{validated.title} — {validated.location_address}",
        severity=sev,
        recipient_role="admin",
        link_path="/command/incidents",
    )
    if ai["potential_duplicates"]:
        create_notification(
            title=f"Potential Duplicate Flagged: {tracking_code}",
            message=f"Matches {ai['potential_duplicates'][0]['tracking_code']} (score {ai['potential_duplicates'][0]['combined_score']}). Human review required.",
            severity="warning",
            recipient_role="admin",
            link_path="/command/incidents",
        )

    log_audit("INCIDENT_SUBMITTED", "incident", inc_id, actor=user, details={"tracking_code": tracking_code, "priority": ai["recommended_priority"]})

    return {
        "id": inc_id,
        "tracking_code": tracking_code,
        "status": "ai_analysed",
        "submitted_at": now,
        "ai_triage_preview": {
            "predicted_category": ai["predicted_category"],
            "recommended_priority": ai["recommended_priority"],
            "priority_score": ai["priority_score"],
            "potential_duplicate_count": len(ai["potential_duplicates"]),
            "disclaimer": ai["disclaimer"],
        },
        "message": "Report received and queued for human verification by the Disaster Management Command Centre.",
    }


@router.get("/track/{tracking_code}", dependencies=[Depends(rate_limit("track_incident", max_requests=40, window_seconds=60))])
def track_public_incident(tracking_code: str):
    """Public status lookup — returns ONLY code, status, priority, and public timeline (no free-text notes)."""
    code = tracking_code.strip().upper()
    with get_db() as conn:
        row = conn.execute(
            "SELECT id, tracking_code, status, final_priority FROM incidents WHERE upper(tracking_code) = ?",
            (code,),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail=f"No incident found with tracking ID '{code}'.")
        hist_rows = conn.execute(
            """
            SELECT to_status, created_at
            FROM incident_status_history
            WHERE incident_id = ? AND is_public = ?
            ORDER BY created_at ASC
            """,
            (row["id"], bool_param(True)),
        ).fetchall()
    return {
        "incident": {
            "tracking_code": row["tracking_code"],
            "status": row["status"],
            "final_priority": row["final_priority"],
            "status_history": [
                {"to_status": h["to_status"], "created_at": h["created_at"]}
                for h in hist_rows
            ],
        }
    }


@router.get("", dependencies=[Depends(require_roles("admin", "rescue_member", "shelter_manager"))])
def list_incidents(
    status_filter: Optional[str] = Query(default=None, alias="status"),
    priority: Optional[str] = Query(default=None),
    category: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    has_duplicates: Optional[bool] = Query(default=None),
    is_demo: Optional[bool] = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    user: Dict[str, Any] = Depends(require_roles("admin", "rescue_member", "shelter_manager")),
):
    query = "SELECT * FROM incidents WHERE 1=1"
    params: list = []

    # Rescue members only see incidents assigned to their team
    if user["role"] == "rescue_member":
        if not user.get("assigned_team_id"):
            return {"incidents": [], "total": 0}
        query += " AND id IN (SELECT incident_id FROM team_assignments WHERE team_id = ?)"
        params.append(user["assigned_team_id"])

    if status_filter and status_filter != "all":
        query += " AND status = ?"
        params.append(status_filter)
    if priority and priority != "all":
        query += " AND final_priority = ?"
        params.append(priority)
    if category and category != "all":
        query += " AND (reported_category = ? OR verified_category = ?)"
        params.extend([category, category])
    if is_demo is not None:
        query += " AND is_demo = ?"
        params.append(bool_param(is_demo))
    if search:
        like = f"%{search.strip()}%"
        op = like_op()
        query += f" AND (tracking_code {op} ? OR title {op} ? OR description {op} ? OR location_address {op} ? OR district {op} ?)"
        params.extend([like, like, like, like, like])

    query += " ORDER BY submitted_at DESC LIMIT ?"
    params.append(limit)

    with get_db() as conn:
        rows = conn.execute(query, params).fetchall()
        results = [_serialize_incident(conn, r, include_private=(user["role"] == "admin")) for r in rows]

    if has_duplicates is True:
        results = [
            i for i in results
            if i.get("ai_analysis") and len(i["ai_analysis"].get("potential_duplicates", [])) > 0
        ]

    return {"incidents": results, "total": len(results)}


@router.get("/{incident_id}")
def get_incident_detail(
    incident_id: str,
    user: Dict[str, Any] = Depends(require_roles("admin", "rescue_member", "shelter_manager")),
):
    with get_db() as conn:
        row = conn.execute("SELECT * FROM incidents WHERE id = ?", (incident_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Incident not found.")
        if user["role"] == "rescue_member":
            assigned = conn.execute(
                "SELECT 1 FROM team_assignments WHERE incident_id = ? AND team_id = ?",
                (incident_id, user.get("assigned_team_id")),
            ).fetchone()
            if not assigned:
                raise HTTPException(status_code=403, detail="Access denied: incident is not assigned to your team.")
        inc = _serialize_incident(conn, row, include_private=(user["role"] == "admin"))
    return {"incident": inc}


@router.patch("/{incident_id}")
def update_incident_admin(
    incident_id: str,
    payload: IncidentUpdateRequest,
    user: Dict[str, Any] = Depends(require_roles("admin")),
):
    now = utc_now_iso()
    with get_db() as conn:
        row = conn.execute("SELECT * FROM incidents WHERE id = ?", (incident_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Incident not found.")

        updates: List[str] = ["updated_at = ?"]
        params: list = [now]
        audit_details: Dict[str, Any] = {}

        if payload.status and payload.status != row["status"]:
            updates.append("status = ?")
            params.append(payload.status)
            audit_details["status"] = {"from": row["status"], "to": payload.status}
            if payload.status == "verified":
                updates.extend(["verified_by = ?", "verified_at = ?"])
                params.extend([user["id"], now])
            if payload.status == "resolved":
                updates.append("resolved_at = ?")
                params.append(now)

            conn.execute(
                """
                INSERT INTO incident_status_history (id, incident_id, from_status, to_status, changed_by, changed_by_role, reason, is_public, created_at)
                VALUES (?, ?, ?, ?, ?, 'admin', ?, ?, ?)
                """,
                (
                    str(uuid.uuid4()), incident_id, row["status"], payload.status,
                    user["id"], payload.reason or f"Updated by administrator to {payload.status}", bool_param(True), now,
                ),
            )

        if payload.verified_category is not None:
            updates.append("verified_category = ?")
            params.append(payload.verified_category)
            audit_details["verified_category"] = payload.verified_category

        if payload.final_priority is not None and payload.final_priority != row["final_priority"]:
            updates.extend(["final_priority = ?", "priority_overridden = ?", "priority_override_reason = ?"])
            params.extend([payload.final_priority, bool_param(True), payload.priority_override_reason or "Administrator override"])
            audit_details["priority_override"] = {
                "from": row["final_priority"],
                "to": payload.final_priority,
                "reason": payload.priority_override_reason,
            }

        if payload.duplicate_of_incident_id is not None:
            updates.append("duplicate_of_incident_id = ?")
            params.append(payload.duplicate_of_incident_id or None)
            audit_details["duplicate_of"] = payload.duplicate_of_incident_id

        if payload.internal_notes is not None:
            updates.append("internal_notes = ?")
            params.append(payload.internal_notes)

        if payload.resolution_notes is not None:
            updates.append("resolution_notes = ?")
            params.append(payload.resolution_notes)

        params.append(incident_id)
        conn.execute(f"UPDATE incidents SET {', '.join(updates)} WHERE id = ?", params)
        updated = conn.execute("SELECT * FROM incidents WHERE id = ?", (incident_id,)).fetchone()
        serialized = _serialize_incident(conn, updated, include_private=True)

    log_audit("INCIDENT_UPDATED", "incident", incident_id, actor=user, details=audit_details)
    return {"incident": serialized}


@router.get("/{incident_id}/attachments/{attachment_id}")
def serve_attachment(
    incident_id: str,
    attachment_id: str,
    user: Dict[str, Any] = Depends(require_roles("admin", "rescue_member", "shelter_manager")),
):
    with get_db() as conn:
        if user["role"] == "rescue_member":
            assigned = conn.execute(
                "SELECT 1 FROM team_assignments WHERE incident_id = ? AND team_id = ?",
                (incident_id, user.get("assigned_team_id")),
            ).fetchone()
            if not assigned:
                raise HTTPException(status_code=403, detail="Access denied: incident is not assigned to your team.")
        row = conn.execute(
            "SELECT * FROM incident_attachments WHERE id = ? AND incident_id = ?",
            (attachment_id, incident_id),
        ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Attachment not found.")
    upload_root = settings.UPLOAD_DIR.resolve()
    file_path = (upload_root / row["storage_path"]).resolve()
    if not file_path.is_relative_to(upload_root) or not file_path.exists():
        raise HTTPException(status_code=404, detail="Stored file not found.")
    return FileResponse(path=str(file_path), media_type=row["mime_type"], filename=row["original_filename"])
