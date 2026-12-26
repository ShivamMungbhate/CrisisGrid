"""Shelter and relief resource inventory management endpoints."""
from __future__ import annotations

import json
import uuid
from typing import Any, Dict, List

from fastapi import APIRouter, Depends, HTTPException

from app.core.audit import create_notification, log_audit, utc_now_iso
from app.core.security import require_roles
from app.db.adapter import array_param, array_value, bool_param, col_facilities
from app.db.database import get_db
from app.schemas.models import (
    ResourceCreateRequest,
    ResourceTransactionRequest,
    ShelterCreateRequest,
    ShelterUpdateRequest,
)

router = APIRouter(prefix="/shelters", tags=["Shelters & Resources"])


def _serialize_shelter(conn, row: Any) -> Dict[str, Any]:
    s = dict(row)
    fac_col = col_facilities()
    s["facilities"] = array_value(s.pop(fac_col, s.pop("facilities_json", None)))
    s["is_demo"] = bool(s["is_demo"])
    s["available_space"] = max(0, s["total_capacity"] - s["current_occupancy"])
    s["occupancy_pct"] = round((s["current_occupancy"] / s["total_capacity"]) * 100, 1) if s["total_capacity"] > 0 else 0

    res_rows = conn.execute(
        "SELECT * FROM shelter_resources WHERE shelter_id = ? ORDER BY is_low_stock DESC, resource_type ASC",
        (s["id"],),
    ).fetchall()
    resources = []
    low_count = 0
    for r in res_rows:
        rd = dict(r)
        rd["is_low_stock"] = bool(rd["is_low_stock"])
        if rd["is_low_stock"]:
            low_count += 1
        # Clearly labeled consumption estimate (never confused with actual stock)
        est_daily = rd.get("daily_consumption_estimate")
        if est_daily and est_daily > 0:
            rd["estimated_days_of_supply"] = round(rd["quantity"] / est_daily, 1)
        else:
            rd["estimated_days_of_supply"] = None
        resources.append(rd)
    s["resources"] = resources
    s["low_stock_count"] = low_count
    return s


@router.get("")
def list_shelters(user: Dict[str, Any] = Depends(require_roles("admin", "shelter_manager", "rescue_member"))):
    with get_db() as conn:
        rows = conn.execute("SELECT * FROM shelters ORDER BY code ASC").fetchall()
        shelters = [_serialize_shelter(conn, r) for r in rows]
    return {"shelters": shelters, "total": len(shelters)}


@router.post("", status_code=201)
def create_shelter(payload: ShelterCreateRequest, user: Dict[str, Any] = Depends(require_roles("admin"))):
    now = utc_now_iso()
    sid = str(uuid.uuid4())
    with get_db() as conn:
        dup = conn.execute("SELECT 1 FROM shelters WHERE upper(code) = upper(?)", (payload.code,)).fetchone()
        if dup:
            raise HTTPException(status_code=409, detail=f"Shelter code '{payload.code}' already exists.")
        fac_col = col_facilities()
        conn.execute(
            f"""
            INSERT INTO shelters (
              id, code, name, address, district, lat, lng, total_capacity, current_occupancy,
              contact_person, contact_phone, operational_status, {fac_col}, is_demo, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                sid, payload.code.upper(), payload.name, payload.address, payload.district,
                payload.lat, payload.lng, payload.total_capacity, payload.current_occupancy,
                payload.contact_person, payload.contact_phone, payload.operational_status,
                array_param(payload.facilities), bool_param(False), now, now,
            ),
        )
        row = conn.execute("SELECT * FROM shelters WHERE id = ?", (sid,)).fetchone()
        shelter = _serialize_shelter(conn, row)
    log_audit("SHELTER_CREATED", "shelter", sid, actor=user, details={"code": shelter["code"]})
    return {"shelter": shelter}


@router.patch("/{shelter_id}")
def update_shelter(
    shelter_id: str,
    payload: ShelterUpdateRequest,
    user: Dict[str, Any] = Depends(require_roles("admin", "shelter_manager")),
):
    if user["role"] == "shelter_manager" and user.get("assigned_shelter_id") != shelter_id:
        raise HTTPException(status_code=403, detail="You may only manage your assigned shelter.")

    now = utc_now_iso()
    with get_db() as conn:
        row = conn.execute("SELECT * FROM shelters WHERE id = ?", (shelter_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Shelter not found.")
        updates: List[str] = ["updated_at = ?"]
        params: list = [now]
        new_cap = payload.total_capacity if payload.total_capacity is not None else row["total_capacity"]
        new_occ = payload.current_occupancy if payload.current_occupancy is not None else row["current_occupancy"]
        if payload.total_capacity is not None:
            updates.append("total_capacity = ?")
            params.append(payload.total_capacity)
        if payload.current_occupancy is not None:
            updates.append("current_occupancy = ?")
            params.append(payload.current_occupancy)
        if payload.contact_person is not None:
            updates.append("contact_person = ?")
            params.append(payload.contact_person)
        if payload.contact_phone is not None:
            updates.append("contact_phone = ?")
            params.append(payload.contact_phone)

        status_val = payload.operational_status
        if status_val is None and payload.current_occupancy is not None:
            ratio = new_occ / max(1, new_cap)
            if ratio >= 0.98:
                status_val = "full"
            elif ratio >= 0.85:
                status_val = "near_capacity"
            else:
                status_val = "operational"
        if status_val is not None:
            updates.append("operational_status = ?")
            params.append(status_val)

        params.append(shelter_id)
        conn.execute(f"UPDATE shelters SET {', '.join(updates)} WHERE id = ?", params)
        updated = conn.execute("SELECT * FROM shelters WHERE id = ?", (shelter_id,)).fetchone()
        shelter = _serialize_shelter(conn, updated)
    log_audit("SHELTER_UPDATED", "shelter", shelter_id, actor=user, details={"occupancy": shelter["current_occupancy"], "status": shelter["operational_status"]})
    return {"shelter": shelter}


@router.post("/{shelter_id}/resources", status_code=201)
def add_shelter_resource(
    shelter_id: str,
    payload: ResourceCreateRequest,
    user: Dict[str, Any] = Depends(require_roles("admin", "shelter_manager")),
):
    if user["role"] == "shelter_manager" and user.get("assigned_shelter_id") != shelter_id:
        raise HTTPException(status_code=403, detail="You may only manage inventory for your assigned shelter.")
    now = utc_now_iso()
    rid = str(uuid.uuid4())
    is_low = bool_param(payload.quantity <= payload.min_threshold)
    with get_db() as conn:
        exists = conn.execute("SELECT name FROM shelters WHERE id = ?", (shelter_id,)).fetchone()
        if not exists:
            raise HTTPException(status_code=404, detail="Shelter not found.")
        conn.execute(
            """
            INSERT INTO shelter_resources (
              id, shelter_id, resource_type, item_name, unit, quantity, min_threshold,
              daily_consumption_estimate, is_low_stock, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                rid, shelter_id, payload.resource_type, payload.item_name, payload.unit,
                payload.quantity, payload.min_threshold, payload.daily_consumption_estimate,
                is_low, now,
            ),
        )
        conn.execute(
            """
            INSERT INTO resource_transactions (
              id, shelter_id, resource_id, transaction_type, quantity_delta,
              previous_quantity, new_quantity, notes, recorded_by, created_at
            ) VALUES (?, ?, ?, 'incoming', ?, 0, ?, 'Initial stock added', ?, ?)
            """,
            (str(uuid.uuid4()), shelter_id, rid, payload.quantity, payload.quantity, user["id"], now),
        )
    log_audit("RESOURCE_ADDED", "shelter_resource", rid, actor=user, details={"shelter_id": shelter_id, "item": payload.item_name})
    return {"id": rid, "is_low_stock": bool(is_low)}


@router.post("/{shelter_id}/resources/{resource_id}/transactions", status_code=201)
def record_resource_transaction(
    shelter_id: str,
    resource_id: str,
    payload: ResourceTransactionRequest,
    user: Dict[str, Any] = Depends(require_roles("admin", "shelter_manager")),
):
    if user["role"] == "shelter_manager" and user.get("assigned_shelter_id") != shelter_id:
        raise HTTPException(status_code=403, detail="You may only record transactions for your assigned shelter.")
    now = utc_now_iso()
    with get_db() as conn:
        res = conn.execute(
            "SELECT * FROM shelter_resources WHERE id = ? AND shelter_id = ?",
            (resource_id, shelter_id),
        ).fetchone()
        if not res:
            raise HTTPException(status_code=404, detail="Resource item not found.")
        shelter = conn.execute("SELECT name, code FROM shelters WHERE id = ?", (shelter_id,)).fetchone()
        prev_qty = float(res["quantity"])
        if payload.transaction_type == "incoming":
            new_qty = prev_qty + payload.quantity
            delta = payload.quantity
        elif payload.transaction_type == "distributed":
            if payload.quantity > prev_qty:
                raise HTTPException(status_code=400, detail=f"Cannot distribute {payload.quantity} {res['unit']}; only {prev_qty} available.")
            new_qty = prev_qty - payload.quantity
            delta = -payload.quantity
        else:
            new_qty = payload.quantity
            delta = new_qty - prev_qty

        is_low = bool_param(new_qty <= float(res["min_threshold"]))
        conn.execute(
            "UPDATE shelter_resources SET quantity = ?, is_low_stock = ?, updated_at = ? WHERE id = ?",
            (new_qty, is_low, now, resource_id),
        )
        tid = str(uuid.uuid4())
        conn.execute(
            """
            INSERT INTO resource_transactions (
              id, shelter_id, resource_id, transaction_type, quantity_delta,
              previous_quantity, new_quantity, notes, recorded_by, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (tid, shelter_id, resource_id, payload.transaction_type, delta, prev_qty, new_qty, payload.notes, user["id"], now),
        )

    if is_low:
        create_notification(
            title=f"Low Stock Alert: {res['item_name']} ({shelter['code']})",
            message=f"{shelter['name']} has {new_qty:.0f} {res['unit']} left (minimum threshold: {res['min_threshold']:.0f}).",
            severity="critical",
            recipient_role="admin",
            link_path="/command/shelters",
        )
    log_audit("RESOURCE_TRANSACTION", "resource_transaction", tid, actor=user, details={"type": payload.transaction_type, "delta": delta, "new_quantity": new_qty})
    return {"transaction_id": tid, "previous_quantity": prev_qty, "new_quantity": new_qty, "is_low_stock": bool(is_low)}


@router.get("/transactions/recent")
def list_recent_transactions(user: Dict[str, Any] = Depends(require_roles("admin", "shelter_manager"))):
    with get_db() as conn:
        query = """
            SELECT rt.*, s.code AS shelter_code, s.name AS shelter_name,
                   sr.item_name, sr.unit, sr.resource_type,
                   p.full_name AS recorded_by_name
            FROM resource_transactions rt
            JOIN shelters s ON s.id = rt.shelter_id
            JOIN shelter_resources sr ON sr.id = rt.resource_id
            LEFT JOIN profiles p ON p.id = rt.recorded_by
        """
        params: list = []
        if user["role"] == "shelter_manager" and user.get("assigned_shelter_id"):
            query += " WHERE rt.shelter_id = ?"
            params.append(user["assigned_shelter_id"])
        query += " ORDER BY rt.created_at DESC LIMIT 40"
        rows = conn.execute(query, params).fetchall()
    return {"transactions": [dict(r) for r in rows]}
