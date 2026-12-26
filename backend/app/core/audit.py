"""Centralized audit logging and notification helpers."""
from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from app.db.adapter import bool_param
from app.db.database import get_db


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def log_audit(
    action: str,
    entity_type: str,
    entity_id: Optional[str] = None,
    actor: Optional[Dict[str, Any]] = None,
    details: Optional[Dict[str, Any]] = None,
) -> None:
    with get_db() as conn:
        conn.execute(
            """
            INSERT INTO audit_logs (id, actor_id, actor_email, actor_role, action, entity_type, entity_id, details_json, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                str(uuid.uuid4()),
                actor.get("id") if actor else None,
                actor.get("email") if actor else "public/system",
                actor.get("role") if actor else "system",
                action,
                entity_type,
                entity_id,
                json.dumps(details or {}),
                utc_now_iso(),
            ),
        )


def create_notification(
    title: str,
    message: str,
    severity: str = "info",
    recipient_role: str = "admin",
    recipient_profile_id: Optional[str] = None,
    link_path: Optional[str] = None,
) -> str:
    nid = str(uuid.uuid4())
    with get_db() as conn:
        conn.execute(
            """
            INSERT INTO notifications (id, recipient_role, recipient_profile_id, severity, title, message, link_path, is_read, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (nid, recipient_role, recipient_profile_id, severity, title, message, link_path, bool_param(False), utc_now_iso()),
        )
    return nid
