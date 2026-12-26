"""Authentication and user profile endpoints."""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status

from app.core.audit import log_audit
from app.core.config import settings
from app.core.security import (
    create_access_token,
    get_current_user,
    hash_password,
    rate_limit,
    verify_password,
)
from app.db.adapter import bool_param
from app.db.database import get_db
from app.schemas.models import LoginRequest, RegisterRequest

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post("/login", dependencies=[Depends(rate_limit("login", max_requests=25, window_seconds=60))])
def login(payload: LoginRequest):
    with get_db() as conn:
        row = conn.execute(
            """
            SELECT id, email, full_name, role, phone, organization, password_hash,
                   assigned_team_id, assigned_shelter_id, is_active, is_demo
            FROM profiles WHERE lower(email) = lower(?)
            """,
            (payload.email,),
        ).fetchone()
    if not row or not row["is_active"] or not verify_password(payload.password, row["password_hash"]):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    profile = {k: row[k] for k in row.keys() if k != "password_hash"}
    profile["is_active"] = bool(profile["is_active"])
    profile["is_demo"] = bool(profile["is_demo"])
    token = create_access_token(profile)
    log_audit("USER_LOGIN", "profile", profile["id"], actor=profile)
    return {"access_token": token, "token_type": "bearer", "user": profile}


@router.post("/register", dependencies=[Depends(rate_limit("register", max_requests=10, window_seconds=60))])
def register_citizen(payload: RegisterRequest):
    now = datetime.now(timezone.utc).isoformat()
    with get_db() as conn:
        exists = conn.execute("SELECT id FROM profiles WHERE lower(email) = lower(?)", (payload.email,)).fetchone()
        if exists:
            raise HTTPException(status_code=409, detail="An account with this email already exists.")
        pid = str(uuid.uuid4())
        conn.execute(
            """
            INSERT INTO profiles (id, email, full_name, role, phone, password_hash, is_active, is_demo, created_at, updated_at)
            VALUES (?, ?, ?, 'citizen', ?, ?, ?, ?, ?, ?)
            """,
            (pid, payload.email, payload.full_name, payload.phone, hash_password(payload.password), bool_param(True), bool_param(False), now, now),
        )
    profile = {
        "id": pid,
        "email": payload.email,
        "full_name": payload.full_name,
        "role": "citizen",
        "phone": payload.phone,
        "organization": None,
        "assigned_team_id": None,
        "assigned_shelter_id": None,
        "is_active": True,
        "is_demo": False,
    }
    token = create_access_token(profile)
    log_audit("CITIZEN_REGISTERED", "profile", pid, actor=profile)
    return {"access_token": token, "token_type": "bearer", "user": profile}


@router.get("/me")
def get_me(user: dict = Depends(get_current_user)):
    return {"user": user}


@router.get("/demo-accounts")
def get_demo_accounts():
    """Returns non-production demonstration credentials ONLY when DEMO_MODE=true."""
    if not settings.DEMO_MODE:
        return {"demo_mode": False, "accounts": []}
    return {
        "demo_mode": True,
        "warning": "Local demonstration accounts only. Never use in production.",
        "accounts": [
            {
                "role": "admin",
                "label": "Command Centre Administrator",
                "email": "admin@crisisgrid.demo",
                "name": "Arjun Mehta (Demo Admin)",
            },
            {
                "role": "rescue_member",
                "label": "Rescue Team Member (NDRF-A1)",
                "email": "rescue@crisisgrid.demo",
                "name": "Insp. Rajiv Borah (Demo Rescue)",
            },
            {
                "role": "shelter_manager",
                "label": "Shelter Manager (SHL-01)",
                "email": "shelter@crisisgrid.demo",
                "name": "Sujata Baruah (Demo Shelter Mgr)",
            },
        ],
    }
