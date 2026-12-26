"""Authentication, password hashing, JWT tokens, RBAC guards, and simple rate limiting."""
from __future__ import annotations

import time
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Deque, Dict, Optional

import bcrypt
import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.config import settings
from app.db.database import get_db

bearer_scheme = HTTPBearer(auto_error=False)


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt(rounds=10)).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    if not password_hash:
        return False
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
    except ValueError:
        return False


def create_access_token(profile: Dict[str, Any]) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": profile["id"],
        "email": profile["email"],
        "role": profile["role"],
        "name": profile["full_name"],
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=settings.JWT_ACCESS_TOKEN_MINUTES)).timestamp()),
    }
    return jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def decode_token(token: str) -> Dict[str, Any]:
    try:
        return jwt.decode(token, settings.JWT_SECRET_KEY, algorithms=[settings.JWT_ALGORITHM])
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Session token expired.")
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid authentication token.")


def get_optional_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
) -> Optional[Dict[str, Any]]:
    if not credentials or not credentials.credentials:
        return None
    payload = decode_token(credentials.credentials)
    with get_db() as conn:
        row = conn.execute(
            """
            SELECT id, email, full_name, role, phone, organization,
                   assigned_team_id, assigned_shelter_id, is_active, is_demo
            FROM profiles WHERE id = ?
            """,
            (payload["sub"],),
        ).fetchone()
    if not row or not row["is_active"]:
        return None
    user = dict(row)
    user["is_active"] = bool(user["is_active"])
    user["is_demo"] = bool(user["is_demo"])
    return user


def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
) -> Dict[str, Any]:
    if not credentials or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required. Please sign in.",
        )
    user = get_optional_user(credentials)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account not found or deactivated.",
        )
    return user


def require_roles(*allowed_roles: str) -> Callable:
    def dependency(user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
        if user["role"] not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Insufficient permissions. Required role: {', '.join(allowed_roles)}.",
            )
        return user

    return dependency


# Simple sliding-window in-memory rate limiter for public endpoints
_rate_buckets: Dict[str, Deque[float]] = defaultdict(deque)


def rate_limit(key_prefix: str, max_requests: int = 20, window_seconds: int = 60) -> Callable:
    def dependency(request: Request) -> None:
        client_ip = request.client.host if request.client else "unknown"
        bucket_key = f"{key_prefix}:{client_ip}"
        now = time.monotonic()
        dq = _rate_buckets[bucket_key]
        while dq and now - dq[0] > window_seconds:
            dq.popleft()
        if len(dq) >= max_requests:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Rate limit exceeded. Please wait briefly before retrying.",
            )
        dq.append(now)

    return dependency
