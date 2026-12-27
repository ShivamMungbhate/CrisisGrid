"""Analytics, KPI summary, and CSV export endpoints — computed strictly from DB records."""
from __future__ import annotations

import csv
import io
from collections import Counter, defaultdict
from datetime import datetime, timezone
from statistics import median
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse

from app.core.security import require_roles
from app.db.adapter import bool_param, json_value
from app.db.database import get_db

router = APIRouter(prefix="/analytics", tags=["Analytics & Reporting"])


def _parse_iso(ts: Optional[str]) -> Optional[datetime]:
    if not ts:
        return None
    try:
        dt = datetime.fromisoformat(str(ts).replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except ValueError:
        return None


def _compute_duration_stats(minutes_list: List[float]) -> Dict[str, Any]:
    if not minutes_list:
        return {"avg_minutes": None, "median_minutes": None, "sample_count": 0}
    return {
        "avg_minutes": round(sum(minutes_list) / len(minutes_list), 1),
        "median_minutes": round(float(median(minutes_list)), 1),
        "sample_count": len(minutes_list),
    }


@router.get("/overview")
def get_command_overview(user: Dict[str, Any] = Depends(require_roles("admin", "shelter_manager", "rescue_member"))):
    with get_db() as conn:
        incidents = conn.execute("SELECT * FROM incidents").fetchall()
        teams = conn.execute("SELECT * FROM rescue_teams").fetchall()
        shelters = conn.execute("SELECT * FROM shelters").fetchall()
        low_stock_rows = conn.execute(
            "SELECT sr.id, sr.item_name, sr.quantity, sr.min_threshold, sr.unit, s.code AS shelter_code, s.name AS shelter_name "
            "FROM shelter_resources sr JOIN shelters s ON s.id = sr.shelter_id WHERE sr.is_low_stock = ?",
            (bool_param(True),),
        ).fetchall()
        ai_rows = conn.execute("SELECT potential_duplicates_json FROM incident_ai_analysis").fetchall()

    total_incidents = len(incidents)
    critical = sum(1 for i in incidents if i["final_priority"] == "critical" and i["status"] not in ("resolved", "rejected"))
    high = sum(1 for i in incidents if i["final_priority"] == "high" and i["status"] not in ("resolved", "rejected"))
    awaiting_verification = sum(1 for i in incidents if i["status"] in ("reported", "ai_analysed", "under_verification"))
    resolved = sum(1 for i in incidents if i["status"] == "resolved")
    in_progress = sum(1 for i in incidents if i["status"] in ("team_assigned", "in_progress"))
    demo_count = sum(1 for i in incidents if i["is_demo"])

    dup_flagged = 0
    for ar in ai_rows:
        try:
            if len(json_value(ar["potential_duplicates_json"], [])) > 0:
                dup_flagged += 1
        except Exception:
            pass

    active_teams = sum(1 for t in teams if t["availability"] == "deployed")
    available_teams = sum(1 for t in teams if t["availability"] == "available")
    operational_shelters = sum(1 for s in shelters if s["operational_status"] != "temporarily_closed")
    total_cap = sum(s["total_capacity"] for s in shelters)
    total_occ = sum(s["current_occupancy"] for s in shelters)

    prio_counter = Counter(i["final_priority"] or "unassigned" for i in incidents)
    cat_counter = Counter(i["reported_category"] for i in incidents)
    status_counter = Counter(i["status"] for i in incidents)

    # Hourly / bucketed incident trend from real submitted_at timestamps
    trend_buckets: Dict[str, int] = defaultdict(int)
    for i in incidents:
        ts = (i["submitted_at"] or "")[:13]  # YYYY-MM-DDTHH
        if ts:
            label = ts[5:10] + " " + ts[11:13] + "h"
            trend_buckets[label] += 1
    trend_series = [
        {"period": k, "incidents": v}
        for k, v in sorted(trend_buckets.items())
    ]

    return {
        "kpis": {
            "total_incidents": total_incidents,
            "critical_incidents": critical,
            "high_priority_incidents": high,
            "awaiting_verification": awaiting_verification,
            "in_progress_incidents": in_progress,
            "resolved_incidents": resolved,
            "duplicate_flagged": dup_flagged,
            "active_rescue_teams": active_teams,
            "available_rescue_teams": available_teams,
            "total_rescue_teams": len(teams),
            "operational_shelters": operational_shelters,
            "total_shelter_capacity": total_cap,
            "total_shelter_occupancy": total_occ,
            "resource_shortage_alerts": len(low_stock_rows),
            "demo_incident_count": demo_count,
        },
        "charts": {
            "by_priority": [
                {"name": p.title(), "key": p, "value": prio_counter.get(p, 0)}
                for p in ("critical", "high", "medium", "low")
            ],
            "by_category": [
                {"name": k.replace("_", " ").title(), "key": k, "value": v}
                for k, v in cat_counter.most_common()
            ],
            "by_status": [
                {"name": k.replace("_", " ").title(), "key": k, "value": v}
                for k, v in status_counter.items()
            ],
            "trend": trend_series,
        },
        "shortage_alerts": [dict(r) for r in low_stock_rows],
    }


@router.get("/report")
def get_filtered_analytics(
    category: Optional[str] = Query(default=None),
    priority: Optional[str] = Query(default=None),
    status_filter: Optional[str] = Query(default=None, alias="status"),
    district: Optional[str] = Query(default=None),
    date_from: Optional[str] = Query(default=None),
    date_to: Optional[str] = Query(default=None),
    user: Dict[str, Any] = Depends(require_roles("admin", "shelter_manager")),
):
    query = "SELECT * FROM incidents WHERE 1=1"
    params: list = []
    if category and category != "all":
        query += " AND reported_category = ?"
        params.append(category)
    if priority and priority != "all":
        query += " AND final_priority = ?"
        params.append(priority)
    if status_filter and status_filter != "all":
        query += " AND status = ?"
        params.append(status_filter)
    if district and district != "all":
        query += " AND district = ?"
        params.append(district)
    if date_from:
        query += " AND submitted_at >= ?"
        params.append(date_from)
    if date_to:
        query += " AND submitted_at <= ?"
        params.append(date_to + "T23:59:59.999999+00:00")

    with get_db() as conn:
        rows = conn.execute(query, params).fetchall()
        teams = conn.execute("SELECT * FROM rescue_teams").fetchall()
        shelters = conn.execute("SELECT * FROM shelters").fetchall()
        resources = conn.execute("SELECT resource_type, SUM(quantity) AS qty, SUM(min_threshold) AS min_th FROM shelter_resources GROUP BY resource_type").fetchall()
        districts = [r["district"] for r in conn.execute("SELECT DISTINCT district FROM incidents WHERE district IS NOT NULL ORDER BY district").fetchall()]
        active_assignments = conn.execute("SELECT team_id, COUNT(*) AS cnt FROM team_assignments WHERE assignment_status NOT IN ('completed','cancelled') GROUP BY team_id").fetchall()
        first_dispatch_rows = conn.execute("SELECT incident_id, MIN(assigned_at) AS first_assigned_at FROM team_assignments GROUP BY incident_id").fetchall()

    assign_map = {r["team_id"]: r["cnt"] for r in active_assignments}
    dispatch_map = {r["incident_id"]: r["first_assigned_at"] for r in first_dispatch_rows}
    total = len(incidents_filtered := rows)
    resolved = sum(1 for r in incidents_filtered if r["status"] == "resolved")
    affected = sum(int(r["people_affected"] or 0) for r in incidents_filtered)

    dispatch_minutes: List[float] = []
    resolve_minutes: List[float] = []
    for r in incidents_filtered:
        sub_dt = _parse_iso(r["submitted_at"])
        if not sub_dt:
            continue
        disp_dt = _parse_iso(dispatch_map.get(r["id"]))
        if disp_dt and disp_dt >= sub_dt:
            dispatch_minutes.append((disp_dt - sub_dt).total_seconds() / 60.0)
        if r["status"] == "resolved":
            res_dt = _parse_iso(r["resolved_at"])
            if res_dt and res_dt >= sub_dt:
                resolve_minutes.append((res_dt - sub_dt).total_seconds() / 60.0)

    dispatch_stats = _compute_duration_stats(dispatch_minutes)
    resolve_stats = _compute_duration_stats(resolve_minutes)

    by_cat = Counter(r["reported_category"] for r in rows)
    by_prio = Counter(r["final_priority"] or "unassigned" for r in rows)
    by_status = Counter(r["status"] for r in rows)
    trend: Dict[str, int] = defaultdict(int)
    for r in rows:
        day = (r["submitted_at"] or "")[:10]
        if day:
            trend[day] += 1

    return {
        "filters_available": {"districts": districts},
        "summary": {
            "total_incidents": total,
            "resolved_incidents": resolved,
            "resolution_rate_pct": round((resolved / total) * 100, 1) if total > 0 else 0,
            "total_people_affected": affected,
            "trapped_flagged": sum(1 for r in rows if r["anyone_trapped"]),
            "medical_flagged": sum(1 for r in rows if r["medical_required"]),
            "avg_time_to_dispatch_minutes": dispatch_stats["avg_minutes"],
            "median_time_to_dispatch_minutes": dispatch_stats["median_minutes"],
            "dispatch_sample_count": dispatch_stats["sample_count"],
            "avg_time_to_resolve_minutes": resolve_stats["avg_minutes"],
            "median_time_to_resolve_minutes": resolve_stats["median_minutes"],
            "resolve_sample_count": resolve_stats["sample_count"],
        },
        "response_times": {
            "time_to_dispatch": dispatch_stats,
            "time_to_resolve": resolve_stats,
        },
        "by_category": [{"name": k.replace("_", " ").title(), "value": v} for k, v in by_cat.most_common()],
        "by_priority": [{"name": p.title(), "key": p, "value": by_prio.get(p, 0)} for p in ("critical", "high", "medium", "low")],
        "by_status": [{"name": k.replace("_", " ").title(), "value": v} for k, v in by_status.items()],
        "trend": [{"date": d, "incidents": c} for d, c in sorted(trend.items())],
        "team_utilization": [
            {
                "code": t["code"],
                "name": t["name"],
                "availability": t["availability"],
                "active_assignments": assign_map.get(t["id"], 0),
                "members": t["member_count"],
            }
            for t in teams
        ],
        "shelter_occupancy": [
            {
                "code": s["code"],
                "name": s["name"],
                "occupancy": s["current_occupancy"],
                "capacity": s["total_capacity"],
                "available": max(0, s["total_capacity"] - s["current_occupancy"]),
            }
            for s in shelters
        ],
        "resource_totals": [
            {
                "type": r["resource_type"].replace("_", " ").title(),
                "quantity": round(float(r["qty"] or 0.0), 1),
                "min_threshold": round(float(r["min_th"] or 0.0), 1),
            }
            for r in resources
        ],
    }


@router.get("/export/csv")
def export_incidents_csv(
    category: Optional[str] = Query(default=None),
    priority: Optional[str] = Query(default=None),
    status_filter: Optional[str] = Query(default=None, alias="status"),
    user: Dict[str, Any] = Depends(require_roles("admin")),
):
    query = """
        SELECT i.tracking_code, i.reported_category, i.verified_category, i.title,
               i.location_address, i.district, i.lat, i.lng, i.location_source,
               i.people_affected, i.anyone_trapped, i.medical_required, i.food_water_required,
               i.status, i.final_priority, i.priority_overridden, i.submitted_at, i.resolved_at,
               i.is_demo, i.data_source,
               a.predicted_category AS ai_predicted_category,
               a.recommended_priority AS ai_recommended_priority,
               a.priority_score AS ai_priority_score
        FROM incidents i
        LEFT JOIN incident_ai_analysis a ON a.incident_id = i.id
        WHERE 1=1
    """
    params: list = []
    if category and category != "all":
        query += " AND i.reported_category = ?"
        params.append(category)
    if priority and priority != "all":
        query += " AND i.final_priority = ?"
        params.append(priority)
    if status_filter and status_filter != "all":
        query += " AND i.status = ?"
        params.append(status_filter)
    query += " ORDER BY i.submitted_at DESC"

    with get_db() as conn:
        rows = conn.execute(query, params).fetchall()

    buf = io.StringIO()
    writer = csv.writer(buf)
    if rows:
        keys = list(rows[0].keys())
        writer.writerow(keys)
        for r in rows:
            writer.writerow([r[k] for k in keys])
    else:
        writer.writerow(["tracking_code", "status", "message"])
        writer.writerow(["", "", "No matching incidents"])

    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=crisisgrid_incidents_export.csv"},
    )
