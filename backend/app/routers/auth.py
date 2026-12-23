from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..auth import create_access_token, get_current_user, hash_password, require_roles, verify_password
from ..db import get_db
from ..models import Tenant, User
from ..schemas import LoginRequest, TenantOut, TokenResponse, UserCreateRequest, UserOut

router = APIRouter()


@router.post("/api/v1/auth/login", response_model=TokenResponse, tags=["auth"])
async def login(body: LoginRequest, db: AsyncSession = Depends(get_db)) -> TokenResponse:
    user = await db.scalar(select(User).where(User.username == body.username.strip()))
    if not user or not user.is_active or not verify_password(body.password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Неверный логин или пароль")
    token = create_access_token(user)
    return TokenResponse(access_token=token, user=UserOut.model_validate(user))


@router.get("/api/v1/auth/me", response_model=UserOut, tags=["auth"])
async def me(user: User = Depends(get_current_user)) -> UserOut:
    return UserOut.model_validate(user)


@router.get("/api/v1/tenants", response_model=list[TenantOut], tags=["tenants"])
async def list_tenants(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[TenantOut]:
    stmt = select(Tenant).order_by(Tenant.id)
    if user.role == "client":
        stmt = stmt.where(Tenant.id == user.tenant_id)
    rows = list(await db.scalars(stmt))
    return [TenantOut.model_validate(t) for t in rows]


@router.get("/api/v1/users", response_model=list[UserOut], tags=["auth"])
async def list_users(
    _admin: User = Depends(require_roles("admin")),
    db: AsyncSession = Depends(get_db),
) -> list[UserOut]:
    rows = list(await db.scalars(select(User).order_by(User.id)))
    return [UserOut.model_validate(u) for u in rows]


@router.post("/api/v1/users", response_model=UserOut, status_code=201, tags=["auth"])
async def create_user(
    body: UserCreateRequest,
    _admin: User = Depends(require_roles("admin")),
    db: AsyncSession = Depends(get_db),
) -> UserOut:
    exists = await db.scalar(select(User.id).where(User.username == body.username.strip()))
    if exists:
        raise HTTPException(status_code=409, detail=f"Пользователь {body.username} уже существует")
    user = User(
        username=body.username.strip(),
        full_name=body.full_name.strip(),
        password_hash=hash_password(body.password),
        role=body.role,
        tenant_id=body.tenant_id,
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)
    return UserOut.model_validate(user)
