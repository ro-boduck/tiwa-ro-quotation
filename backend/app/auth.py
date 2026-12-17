from __future__ import annotations

import hashlib
import hmac
import os
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any, Callable

import jwt
from fastapi import Depends, HTTPException, Query, Request, status
from sqlalchemy.orm import Session

from app.config import get_auth_secret
from app.database import get_db
from app.models import AuditLog, User


ALGORITHM = "HS256"
TOKEN_TTL_HOURS = 24


def hash_password(password: str, salt: str | None = None) -> str:
    salt_val = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt_val.encode("utf-8"), 120_000)
    return f"pbkdf2_sha256${salt_val}${digest.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        scheme, salt_val, expected_hex = stored_hash.split("$", 2)
        if scheme != "pbkdf2_sha256":
            return False
        candidate = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt_val.encode("utf-8"), 120_000).hex()
        return hmac.compare_digest(candidate, expected_hex)
    except Exception:
        return False


def create_access_token(user: User) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": user.username,
        "role": user.role,
        "full_name": user.full_name,
        "scope": "api",
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(hours=TOKEN_TTL_HOURS)).timestamp()),
    }
    return jwt.encode(payload, get_auth_secret(), algorithm=ALGORITHM)


def create_ephemeral_token(user: User, ttl_seconds: int = 60) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": user.username,
        "role": user.role,
        "scope": "query_media",
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(seconds=ttl_seconds)).timestamp()),
    }
    return jwt.encode(payload, get_auth_secret(), algorithm=ALGORITHM)


def decode_token(token: str) -> dict[str, Any]:
    try:
        return jwt.decode(token, get_auth_secret(), algorithms=[ALGORITHM])
    except jwt.PyJWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token autentikasi tidak valid atau sudah kedaluwarsa.",
        ) from exc


def ensure_default_users(db: Session) -> None:
    env = os.environ.get("TIWA_ENV", "development").strip().lower()
    if env == "production":
        return

    dev_password = os.environ.get("TIWA_DEVELOPER_PASSWORD", "tiwa-dev-2026")
    defaults = [
        ("engineer", "Lead Process Engineer TiWA", "ENGINEER", "tiwa2026"),
        ("sales", "Sales Engineer TiWA", "SALES", "tiwa2026"),
        ("director", "Boen Welly (Direktur)", "DIRECTOR", "tiwa-dir-2026"),
        ("admin", "System Administrator", "ADMIN", "tiwa-admin-2026"),
        ("developer", "System Developer TiWA", "DEVELOPER", dev_password),
    ]
    changed = False
    for uname, fname, role, pwd in defaults:
        if not db.query(User).filter(User.username == uname).first():
            db.add(
                User(
                    username=uname,
                    full_name=fname,
                    role=role,
                    password_hash=hash_password(pwd),
                    is_active=True,
                )
            )
            changed = True
    if changed:
        db.commit()


def get_current_user(
    request: Request,
    token: str | None = Query(None, description="Optional bearer token for authenticated file downloads"),
    db: Session = Depends(get_db),
) -> User:
    auth_header = request.headers.get("Authorization", "")
    raw_token = None
    from_query = False
    if auth_header.lower().startswith("bearer "):
        raw_token = auth_header.split(" ", 1)[1].strip()
    elif token:
        raw_token = token.strip()
        from_query = True

    if not raw_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Autentikasi diperlukan. Silakan login terlebih dahulu.",
        )

    payload = decode_token(raw_token)
    if from_query and payload.get("scope") != "query_media":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token API penuh tidak diizinkan pada URL query string.",
        )
    username = str(payload.get("sub") or "")
    user = db.query(User).filter(User.username == username, User.is_active == True).first()  # noqa: E712
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Akun pengguna tidak aktif atau tidak ditemukan.",
        )
    return user


def require_roles(*allowed_roles: str, allow_developer: bool = False) -> Callable[..., User]:
    def _dep(user: User = Depends(get_current_user)) -> User:
        effective_roles = set(allowed_roles)
        if allow_developer:
            effective_roles.add("DEVELOPER")
        if user.role not in effective_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Akses ditolak: role '{user.role}' tidak memiliki izin ({', '.join(allowed_roles)}).",
            )
        return user

    return _dep


def log_audit(
    db: Session,
    *,
    user: User | None,
    action: str,
    project_id: int | None = None,
    detail: dict[str, Any] | None = None,
) -> None:
    db.add(
        AuditLog(
            project_id=project_id,
            actor_username=user.username if user else "system",
            actor_role=user.role if user else "SYSTEM",
            action=action,
            detail_json=detail or {},
        )
    )
