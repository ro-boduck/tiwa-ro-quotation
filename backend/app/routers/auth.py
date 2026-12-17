from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.auth import (
    create_access_token,
    create_ephemeral_token,
    get_current_user,
    hash_password,
    log_audit,
    require_roles,
    verify_password,
)
from app.database import get_db
from app.models import User
from app.schemas import LoginRequest, TokenResponse, UserCreateRequest, UserOut


router = APIRouter(prefix="/api/auth", tags=["Authentication & RBAC"])


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)) -> TokenResponse:
    user = db.query(User).filter(User.username == payload.username.strip()).first()
    if not user or not user.is_active or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Username atau password salah.",
        )
    token = create_access_token(user)
    log_audit(db, user=user, action="LOGIN", detail={"role": user.role})
    db.commit()
    return TokenResponse(access_token=token, user=UserOut.model_validate(user))


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)) -> User:
    return user


@router.post("/ephemeral-token")
def issue_ephemeral_token(user: User = Depends(get_current_user)) -> dict[str, str | int]:
    return {"token": create_ephemeral_token(user, ttl_seconds=60), "expires_in": 60}


@router.get("/users", response_model=list[UserOut])
def list_users(
    _admin: User = Depends(require_roles("ADMIN", "DIRECTOR")),
    db: Session = Depends(get_db),
) -> list[User]:
    return db.query(User).order_by(User.id).all()


@router.post("/users", response_model=UserOut)
def create_user(
    payload: UserCreateRequest,
    admin: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
) -> User:
    if db.query(User).filter(User.username == payload.username.strip()).first():
        raise HTTPException(status_code=400, detail="Username sudah digunakan.")
    u = User(
        username=payload.username.strip(),
        full_name=payload.full_name.strip(),
        role=payload.role,
        password_hash=hash_password(payload.password),
        is_active=True,
    )
    db.add(u)
    log_audit(db, user=admin, action="CREATE_USER", detail={"created": u.username, "role": u.role})
    db.commit()
    db.refresh(u)
    return u
