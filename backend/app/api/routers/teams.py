"""Rescue team management and human-approved dispatch assignment endpoints."""
from __future__ import annotations

import json
import uuid
from typing import Any, Dict, List

from fastapi import APIRouter, Depends, HTTPException

from app.core.audit import create_notification, log_audit, utc_now_iso
from app.core.security import require_roles
from app.db.adapter import array_param, array_value, bool_param, col_capabilities
from app.db.database import get_db
from app.schemas.models import (
    AssignTeamRequest,
    AssignmentProgressRequest,
    TeamCreateRequest,
    TeamUpdateRequest,
)

router = APIRouter(tags=["Rescue Teams"])


def _serialize_team(conn, row: Any) -> Dict[str, Any]:
    t = dict(row)
    cap_col = col_capabilities()
    t["capabilities"] = array_value(t.pop(cap_col, t.pop("capabilities_json", None)))
    t["is_demo"] = bool(t["is_demo"])
    active_assignments = conn.execute(
        """
        SELECT ta.id, ta.incident_id, ta.assignment_status, ta.dispatch_notes,
               ta.field_notes, ta.assigned_at, ta.updated_at,
               i.tracking_code, i.title, i.final_priority, i.location_address,
               i.lat, i.lng, i.status AS incident_status, i.people_affected,
               i.anyone_trapped, i.medical_required, i.food_water_required
        FROM team_assignments ta
        JOIN incidents i ON i.id = ta.incident_id
        WHERE ta.team_id = ? AND ta.assignment_status NOT IN ('completed', 'cancelled')
        ORDER BY ta.assigned_at DESC
        """,
        (t["id"],),
    ).fetchall()
    normalized_assignments = []
    for a in active_assignments:
        ad = dict(a)
        for bf in ("anyone_trapped", "medical_required", "food_water_required"):
            ad[bf] = bool(ad[bf])
        normalized_assignments.append(ad)
    t["active_assignments"] = normalized_assignments
    return t


@router.get("/teams")
def list_teams(user: Dict[str, Any] = Depends(require_roles("admin", "rescue_member", "shelter_manager"))):
    with get_db() as conn:
        rows = conn.execute("SELECT * FROM rescue_teams ORDER BY name ASC").fetchall()
        teams = [_serialize_team(conn, r) for r in rows]
    return {"teams": teams, "total": len(teams)}


@router.post("/teams", status_code=201)
def create_team(payload: TeamCreateRequest, user: Dict[str, Any] = Depends(require_roles("admin"))):
    now = utc_now_iso()
    tid = str(uuid.uuid4())
    with get_db() as conn:
        dup = conn.execute("SELECT 1 FROM rescue_teams WHERE upper(code) = upper(?)", (payload.code,)).fetchone()
        if dup:
            raise HTTPException(status_code=409, detail=f"Team code '{payload.code}' already exists.")
        cap_col = col_capabilities()
        conn.execute(
            f"""
            INSERT INTO rescue_teams (
              id, code, name, leader_name, contact_phone, contact_email, {cap_col},
              member_count, availability, status, current_lat, current_lng, location_label,
              location_source, location_updated_at, is_demo, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'active', ?, ?, ?, 'manual', ?, ?, ?, ?)
            """,
            (
                tid, payload.code.upper(), payload.name, payload.leader_name,
                payload.contact_phone, payload.contact_email, array_param(payload.capabilities),
                payload.member_count, payload.availability, payload.current_lat,
                payload.current_lng, payload.location_label, now if payload.current_lat is not None else None,
                bool_param(False), now, now,
            ),
        )
        row = conn.execute("SELECT * FROM rescue_teams WHERE id = ?", (tid,)).fetchone()
        team = _serialize_team(conn, row)
    log_audit("TEAM_CREATED", "rescue_team", tid, actor=user, details={"code": team["code"], "name": team["name"]})
    return {"team": team}


@router.patch("/teams/{team_id}")
def update_team(
    team_id: str,
    payload: TeamUpdateRequest,
    user: Dict[str, Any] = Depends(require_roles("admin", "rescue_member")),
):
    if user["role"] == "rescue_member" and user.get("assigned_team_id") != team_id:
        raise HTTPException(status_code=403, detail="You can only update your own assigned team.")

    now = utc_now_iso()
    with get_db() as conn:
        row = conn.execute("SELECT * FROM rescue_teams WHERE id = ?", (team_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Rescue team not found.")

        updates: List[str] = ["updated_at = ?"]
        params: list = [now]
        for field in ("name", "leader_name", "contact_phone", "member_count", "availability", "status", "location_label"):
            val = getattr(payload, field)
            if val is not None:
                updates.append(f"{field} = ?")
                params.append(val)
        if payload.capabilities is not None:
            updates.append(f"{col_capabilities()} = ?")
            params.append(array_param(payload.capabilities))
        if payload.current_lat is not None and payload.current_lng is not None:
            updates.extend(["current_lat = ?", "current_lng = ?", "location_source = ?", "location_updated_at = ?"])
            params.extend([payload.current_lat, payload.current_lng, payload.location_source or "manual", now])

        params.append(team_id)
        conn.execute(f"UPDATE rescue_teams SET {', '.join(updates)} WHERE id = ?", params)
        updated = conn.execute("SELECT * FROM rescue_teams WHERE id = ?", (team_id,)).fetchone()
        team = _serialize_team(conn, updated)
    log_audit("TEAM_UPDATED", "rescue_team", team_id, actor=user)
    return {"team": team}


@router.post("/incidents/{incident_id}/assign", status_code=201)
def assign_team_to_incident(
    incident_id: str,
    payload: AssignTeamRequest,
    user: Dict[str, Any] = Depends(require_roles("admin")),
):
    """Human-approved rescue team assignment. Strictly restricted to Administrator role."""
    now = utc_now_iso()
    aid = str(uuid.uuid4())
    with get_db() as conn:
        inc = conn.execute("SELECT * FROM incidents WHERE id = ?", (incident_id,)).fetchone()
        if not inc:
            raise HTTPException(status_code=404, detail="Incident not found.")
        team = conn.execute("SELECT * FROM rescue_teams WHERE id = ?", (payload.team_id,)).fetchone()
        if not team:
            raise HTTPException(status_code=404, detail="Rescue team not found.")

        conn.execute(
            """
            INSERT INTO team_assignments (
              id, incident_id, team_id, assigned_by, assignment_status,
              dispatch_notes, assigned_at, updated_at
            ) VALUES (?, ?, ?, ?, 'assigned', ?, ?, ?)
            """,
            (aid, incident_id, payload.team_id, user["id"], payload.dispatch_notes, now, now),
        )
        conn.execute(
            "UPDATE rescue_teams SET availability = 'deployed', status = 'en_route', updated_at = ? WHERE id = ?",
            (now, payload.team_id),
        )
        old_status = inc["status"]
        new_status = "team_assigned" if old_status in ("reported", "ai_analysed", "under_verification", "verified") else old_status
        conn.execute(
            "UPDATE incidents SET status = ?, verified_by = COALESCE(verified_by, ?), verified_at = COALESCE(verified_at, ?), updated_at = ? WHERE id = ?",
            (new_status, user["id"], now, now, incident_id),
        )
        conn.execute(
            """
            INSERT INTO incident_status_history (id, incident_id, from_status, to_status, changed_by, changed_by_role, reason, is_public, created_at)
            VALUES (?, ?, ?, ?, ?, 'admin', ?, ?, ?)
            """,
            (str(uuid.uuid4()), incident_id, old_status, new_status, user["id"], f"Administrator approved dispatch of {team['name']} ({team['code']})", bool_param(True), now),
        )

    create_notification(
        title=f"Team Assigned: {team['code']} → {inc['tracking_code']}",
        message=payload.dispatch_notes or f"Respond to {inc['title']} at {inc['location_address']}",
        severity="info",
        recipient_role="rescue_member",
        link_path="/rescue",
    )
    log_audit("TEAM_ASSIGNED", "team_assignment", aid, actor=user, details={"incident_id": incident_id, "team_id": payload.team_id, "team_code": team["code"]})
    return {"assignment_id": aid, "incident_status": new_status, "team_name": team["name"]}


@router.get("/rescue/my-assignments")
def get_my_assignments(user: Dict[str, Any] = Depends(require_roles("rescue_member", "admin"))):
    team_id = user.get("assigned_team_id")
    with get_db() as conn:
        if user["role"] == "admin":
            rows = conn.execute(
                """
                SELECT ta.*, rt.code AS team_code, rt.name AS team_name,
                       i.tracking_code, i.title, i.description, i.reported_category,
                       i.verified_category, i.final_priority, i.status AS incident_status,
                       i.location_address, i.district, i.lat, i.lng, i.people_affected,
                       i.anyone_trapped, i.medical_required, i.food_water_required,
                       i.resolution_notes, i.is_demo
                FROM team_assignments ta
                JOIN rescue_teams rt ON rt.id = ta.team_id
                JOIN incidents i ON i.id = ta.incident_id
                ORDER BY ta.assigned_at DESC
                """
            ).fetchall()
            team = None
        else:
            if not team_id:
                return {"team": None, "assignments": []}
            trow = conn.execute("SELECT * FROM rescue_teams WHERE id = ?", (team_id,)).fetchone()
            team = _serialize_team(conn, trow) if trow else None
            rows = conn.execute(
                """
                SELECT ta.*, rt.code AS team_code, rt.name AS team_name,
                       i.tracking_code, i.title, i.description, i.reported_category,
                       i.verified_category, i.final_priority, i.status AS incident_status,
                       i.location_address, i.district, i.lat, i.lng, i.people_affected,
                       i.anyone_trapped, i.medical_required, i.food_water_required,
                       i.resolution_notes, i.is_demo
                FROM team_assignments ta
                JOIN rescue_teams rt ON rt.id = ta.team_id
                JOIN incidents i ON i.id = ta.incident_id
                WHERE ta.team_id = ?
                ORDER BY ta.assigned_at DESC
                """,
                (team_id,),
            ).fetchall()

    assignments = []
    for r in rows:
        d = dict(r)
        for bf in ("anyone_trapped", "medical_required", "food_water_required", "is_demo"):
            d[bf] = bool(d[bf])
        assignments.append(d)
    return {"team": team, "assignments": assignments}


@router.patch("/assignments/{assignment_id}")
def update_assignment_progress(
    assignment_id: str,
    payload: AssignmentProgressRequest,
    user: Dict[str, Any] = Depends(require_roles("rescue_member", "admin")),
):
    now = utc_now_iso()
    with get_db() as conn:
        ta = conn.execute("SELECT * FROM team_assignments WHERE id = ?", (assignment_id,)).fetchone()
        if not ta:
            raise HTTPException(status_code=404, detail="Assignment not found.")
        if user["role"] == "rescue_member" and ta["team_id"] != user.get("assigned_team_id"):
            raise HTTPException(status_code=403, detail="You may only update your own team's assignments.")

        inc = conn.execute("SELECT * FROM incidents WHERE id = ?", (ta["incident_id"],)).fetchone()
        completed_at = now if payload.assignment_status == "completed" else None

        conn.execute(
            """
            UPDATE team_assignments
            SET assignment_status = ?, field_notes = COALESCE(?, field_notes),
                updated_at = ?, completed_at = COALESCE(?, completed_at)
            WHERE id = ?
            """,
            (payload.assignment_status, payload.field_notes, now, completed_at, assignment_id),
        )

        # Optionally update active browser GPS location
        if payload.current_lat is not None and payload.current_lng is not None:
            conn.execute(
                """
                UPDATE rescue_teams
                SET current_lat = ?, current_lng = ?, location_source = 'browser_gps',
                    location_updated_at = ?, updated_at = ?
                WHERE id = ?
                """,
                (payload.current_lat, payload.current_lng, now, now, ta["team_id"]),
            )

        # Synchronize incident status & team status transparently
        new_inc_status = inc["status"]
        if payload.assignment_status in ("acknowledged", "en_route", "on_site"):
            new_inc_status = "in_progress"
            team_st = "on_site" if payload.assignment_status == "on_site" else "en_route"
            conn.execute("UPDATE rescue_teams SET status = ?, updated_at = ? WHERE id = ?", (team_st, now, ta["team_id"]))
        elif payload.assignment_status == "completed":
            new_inc_status = "resolved"
            conn.execute(
                "UPDATE incidents SET resolved_at = ?, resolution_notes = COALESCE(?, resolution_notes), updated_at = ? WHERE id = ?",
                (now, payload.resolution_notes or payload.field_notes, now, ta["incident_id"]),
            )
            # Check remaining active assignments before freeing team
            remaining = conn.execute(
                "SELECT COUNT(*) AS cnt FROM team_assignments WHERE team_id = ? AND id != ? AND assignment_status NOT IN ('completed', 'cancelled')",
                (ta["team_id"], assignment_id),
            ).fetchone()["cnt"]
            if remaining == 0:
                conn.execute("UPDATE rescue_teams SET availability = 'available', status = 'active', updated_at = ? WHERE id = ?", (now, ta["team_id"]))

        if new_inc_status != inc["status"]:
            conn.execute("UPDATE incidents SET status = ?, updated_at = ? WHERE id = ?", (new_inc_status, now, ta["incident_id"]))
            conn.execute(
                """
                INSERT INTO incident_status_history (id, incident_id, from_status, to_status, changed_by, changed_by_role, reason, is_public, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (str(uuid.uuid4()), ta["incident_id"], inc["status"], new_inc_status, user["id"], user["role"], payload.field_notes or f"Field update: {payload.assignment_status}", bool_param(True), now),
            )

    create_notification(
        title=f"Field Update: {inc['tracking_code']} ({payload.assignment_status.replace('_', ' ').title()})",
        message=payload.field_notes or payload.resolution_notes or "Rescue team submitted a progress update.",
        severity="success" if payload.assignment_status == "completed" else "info",
        recipient_role="admin",
        link_path="/command/incidents",
    )
    log_audit("ASSIGNMENT_UPDATED", "team_assignment", assignment_id, actor=user, details={"status": payload.assignment_status})
    return {"status": "ok", "assignment_status": payload.assignment_status, "incident_status": new_inc_status}
