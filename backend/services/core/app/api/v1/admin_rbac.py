"""백오피스 관리자 권한 (RBAC).

1단계: 내 역할·권한 조회. 2단계: 역할(Permission Matrix)·관리자 계정·감사 로그 관리.
역할·관리자·감사 로그 API는 RBAC_MODE와 상관없이 항상 권한으로 막는다 (always_enforce).
"""

import math
import uuid
from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Query
from pydantic import BaseModel, Field
from sqlalchemy import or_, select

from app.config import settings
from app.deps import AdminUser, RequirePerm, Session
from app.errors import AppError
from app.models import User
from app.permissions import P
from app.security import verify_password
from app.services import admin_access, rbac, tokens, two_factor

router = APIRouter(prefix="/admin", tags=["admin-rbac"])

Page = Annotated[int, Query(ge=1)]
Size = Annotated[int, Query(ge=1, le=100)]


def _perm(key: P, **kw):  # reauth=True: 재인증 토큰 필요
    return Annotated[User, RequirePerm(key, always_enforce=True, **kw)]


def _page(items: list, total: int, page: int, size: int) -> dict:
    return {"items": items, "total": total, "page": page, "size": size, "pages": math.ceil(total / size) if total else 0}


class Reason(BaseModel):
    reason: str = Field(min_length=1, max_length=500)


class RoleCreate(Reason):
    name: str = Field(min_length=1, max_length=50)
    description: str | None = Field(default=None, max_length=200)
    permissions: list[str] | None = None
    copy_from: uuid.UUID | None = None


class RoleUpdate(Reason):
    name: str | None = Field(default=None, min_length=1, max_length=50)
    description: str | None = Field(default=None, max_length=200)
    is_active: bool | None = None
    version: int | None = None


class RolePermissions(Reason):
    permissions: list[str]
    version: int


class AdminGrantRequest(Reason):
    user_id: uuid.UUID
    role_id: uuid.UUID


class AdminRoleChange(Reason):
    role_id: uuid.UUID


@router.get("/me/permissions", summary="내 관리자 역할과 권한 키 목록")
async def my_permissions(admin: AdminUser, session: Session) -> dict:
    """백오피스가 로그인 직후 받아 메뉴·버튼을 보이거나 숨긴다. 역할이 없는 관리자는 권한이 비어 있다.

    mode가 shadow이면 서버는 아직 권한으로 막지 않는다 (권한 밖 요청은 감사 로그에만 남김).
    """
    grant = await rbac.load_grant(session, admin.id)
    role = grant.role
    return {
        "role": (
            {"id": str(role.id), "code": role.code, "name": role.name, "is_system": role.is_system} if role else None
        ),
        "is_super": grant.is_super,
        "permissions": sorted(grant.permissions),
        "mode": settings.rbac_mode,
        # 4단계 보안: 2FA 필수인데 아직 안 켰으면 백오피스는 2FA 설정 화면만 보여 준다.
        "two_factor_enabled": admin.is_2fa_enabled,
        "two_factor_required": settings.admin_2fa_required,
        "reauth_required": settings.admin_reauth_required,
        "reauth_method": "otp" if admin.is_2fa_enabled else "password",
    }


class ReauthRequest(BaseModel):
    code: str | None = Field(default=None, max_length=20)
    password: str | None = Field(default=None, max_length=200)


@router.post("/me/reauth", summary="재인증 (OTP 또는 비밀번호 다시 확인)")
async def reauth(body: ReauthRequest, admin: AdminUser, session: Session) -> dict:
    """역할·권한 변경, 관리자 지정·해제, 입출금·펀디드 출금 승인 전에 부른다.

    2FA를 켠 관리자는 OTP(또는 백업 코드), 안 켠 관리자는 비밀번호로 확인한다. 받은 reauth_token을
    X-Reauth-Token 헤더에 넣으면 expires_at까지 위 작업을 할 수 있다.
    """
    user = await session.get(User, admin.id, with_for_update=True)
    if user.is_2fa_enabled:
        if not body.code:
            raise AppError(400, "reauth_code_required", "OTP 코드를 입력해 주세요.")
        await two_factor.verify_code(session, user, body.code)
    else:
        if settings.admin_2fa_required:
            raise AppError(403, "admin_2fa_required", "관리자 계정은 2단계 인증(2FA)을 먼저 설정해야 합니다.")
        if not body.password or not user.password_hash or not verify_password(body.password, user.password_hash):
            raise AppError(400, "invalid_credentials", "비밀번호가 올바르지 않습니다.")
    await session.commit()
    token, expires_at = tokens.create_reauth_token(user)
    return {"reauth_token": token, "expires_at": expires_at}


# ------------------------------------------------------------------ 역할


@router.get("/permissions", summary="권한 목록 (Permission Matrix 행·열)")
async def permission_catalog(admin: _perm(P.ADMIN_ROLE_VIEW)) -> dict:
    return admin_access.catalog()


@router.get("/roles", summary="역할 목록")
async def list_roles(admin: _perm(P.ADMIN_ROLE_VIEW), session: Session) -> list[dict]:
    return await admin_access.list_roles(session)


@router.post("/roles", summary="역할 추가 (copy_from이 있으면 그 역할을 복제)")
async def create_role(body: RoleCreate, admin: _perm(P.ADMIN_ROLE_CREATE, reauth=True), session: Session) -> dict:
    grant = await rbac.load_grant(session, admin.id)
    role = await admin_access.create_role(
        session, admin, grant, name=body.name, description=body.description,
        permissions=body.permissions, copy_from=body.copy_from, reason=body.reason,
    )
    await session.commit()
    return await admin_access.role_detail(session, role)


@router.get("/roles/{role_id}", summary="역할 상세 (권한 키 포함)")
async def get_role(role_id: uuid.UUID, admin: _perm(P.ADMIN_ROLE_VIEW), session: Session) -> dict:
    return await admin_access.role_detail(session, await admin_access.get_role(session, role_id))


@router.patch("/roles/{role_id}", summary="역할 이름·설명·활성 수정")
async def update_role(role_id: uuid.UUID, body: RoleUpdate, admin: _perm(P.ADMIN_ROLE_UPDATE, reauth=True), session: Session) -> dict:
    grant = await rbac.load_grant(session, admin.id)
    role = await admin_access.get_role(session, role_id, lock=True)
    await admin_access.update_role(session, admin, grant, role, body.model_dump(exclude_unset=True), body.reason)
    await session.commit()
    return await admin_access.role_detail(session, await admin_access.get_role(session, role_id))


@router.put("/roles/{role_id}/permissions", summary="역할 권한 저장 (Permission Matrix)")
async def save_role_permissions(
    role_id: uuid.UUID, body: RolePermissions, admin: _perm(P.ADMIN_ROLE_UPDATE, reauth=True), session: Session
) -> dict:
    """조회 없이 다른 권한은 가질 수 없어 조회는 자동으로 들어간다. version이 다르면 409 (다른 사람이 먼저 저장)."""
    grant = await rbac.load_grant(session, admin.id)
    role = await admin_access.get_role(session, role_id, lock=True)
    change = await admin_access.save_permissions(session, admin, grant, role, body.permissions, body.version, body.reason)
    await session.commit()
    return {**await admin_access.role_detail(session, await admin_access.get_role(session, role_id)), **change}


@router.delete("/roles/{role_id}", summary="역할 삭제 (관리자가 0명일 때만)")
async def delete_role(role_id: uuid.UUID, body: Reason, admin: _perm(P.ADMIN_ROLE_DELETE, reauth=True), session: Session) -> dict:
    grant = await rbac.load_grant(session, admin.id)
    role = await admin_access.get_role(session, role_id, lock=True)
    await admin_access.delete_role(session, admin, grant, role, body.reason)
    await session.commit()
    return {"ok": True}


@router.get("/roles/{role_id}/history", summary="역할 변경 이력")
async def role_history(
    role_id: uuid.UUID, admin: _perm(P.ADMIN_ROLE_VIEW), session: Session, page: Page = 1, size: Size = 20
) -> dict:
    items, total = await admin_access.history(session, role_id=role_id, page=page, size=size)
    return _page(items, total, page, size)


@router.get("/role-history", summary="역할·관리자 지정 변경 이력 전체")
async def all_role_history(admin: _perm(P.ADMIN_ROLE_VIEW), session: Session, page: Page = 1, size: Size = 20) -> dict:
    items, total = await admin_access.history(session, page=page, size=size)
    return _page(items, total, page, size)


# ------------------------------------------------------------------ 관리자 계정


@router.get("/admins", summary="관리자 계정 목록")
async def list_admins(
    admin: _perm(P.ADMIN_ACCOUNT_VIEW), session: Session, keyword: str | None = None, role_id: uuid.UUID | None = None
) -> list[dict]:
    return await admin_access.list_admins(session, keyword=keyword, role_id=role_id)


@router.get("/admins/candidates", summary="관리자로 지정할 회원 찾기 (이메일·이름)")
async def admin_candidates(
    admin: _perm(P.ADMIN_ACCOUNT_CREATE), session: Session, keyword: Annotated[str, Query(min_length=2)]
) -> list[dict]:
    like = f"%{keyword.strip()}%"
    rows = await session.scalars(
        select(User)
        .where(User.role == "USER", User.status == "ACTIVE", User.partner_member_id.is_(None),
               or_(User.email.ilike(like), User.first_name.ilike(like), User.last_name.ilike(like)))
        .order_by(User.email)
        .limit(20)
    )
    return [
        {"user_id": str(u.id), "uid": u.uid, "email": u.email,
         "name": " ".join(x for x in (u.first_name, u.last_name) if x) or None}
        for u in rows
    ]


@router.post("/admins", summary="회원을 관리자로 지정")
async def grant_admin(body: AdminGrantRequest, admin: _perm(P.ADMIN_ACCOUNT_CREATE, reauth=True), session: Session) -> dict:
    grant = await rbac.load_grant(session, admin.id)
    target = await admin_access.get_user(session, body.user_id, lock=True)
    await admin_access.grant_admin(session, admin, grant, target, body.role_id, body.reason)
    await session.commit()
    return {"ok": True, "user_id": str(target.id)}


@router.put("/admins/{user_id}/role", summary="관리자 역할 변경")
async def change_admin_role(
    user_id: uuid.UUID, body: AdminRoleChange, admin: _perm(P.ADMIN_ACCOUNT_UPDATE, reauth=True), session: Session
) -> dict:
    grant = await rbac.load_grant(session, admin.id)
    target = await admin_access.get_user(session, user_id, lock=True)
    await admin_access.change_admin_role(session, admin, grant, target, body.role_id, body.reason)
    await session.commit()
    return {"ok": True}


@router.post("/admins/{user_id}/revoke", summary="관리자 해제 (일반 회원으로)")
async def revoke_admin(user_id: uuid.UUID, body: Reason, admin: _perm(P.ADMIN_ACCOUNT_EXECUTE, reauth=True), session: Session) -> dict:
    grant = await rbac.load_grant(session, admin.id)
    target = await admin_access.get_user(session, user_id, lock=True)
    await admin_access.revoke_admin(session, admin, grant, target, body.reason)
    await session.commit()
    return {"ok": True}


@router.post("/admins/{user_id}/reset-2fa", summary="관리자 2FA 초기화 (다시 설정해야 함)")
async def reset_admin_2fa(user_id: uuid.UUID, body: Reason, admin: _perm(P.ADMIN_ACCOUNT_EXECUTE, reauth=True), session: Session) -> dict:
    grant = await rbac.load_grant(session, admin.id)
    target = await admin_access.get_user(session, user_id, lock=True)
    await admin_access.reset_2fa(session, admin, grant, target, body.reason)
    await session.commit()
    return {"ok": True}


@router.post("/admins/{user_id}/logout", summary="관리자 강제 로그아웃 (모든 기기)")
async def logout_admin(user_id: uuid.UUID, body: Reason, admin: _perm(P.ADMIN_ACCOUNT_EXECUTE, reauth=True), session: Session) -> dict:
    grant = await rbac.load_grant(session, admin.id)
    target = await admin_access.get_user(session, user_id, lock=True)
    await admin_access.force_logout(session, admin, grant, target, body.reason)
    await session.commit()
    return {"ok": True}


@router.get("/admins/{user_id}/history", summary="관리자 계정 변경 이력")
async def admin_history(
    user_id: uuid.UUID, admin: _perm(P.ADMIN_ACCOUNT_VIEW), session: Session, page: Page = 1, size: Size = 20
) -> dict:
    items, total = await admin_access.history(session, user_id=user_id, page=page, size=size)
    return _page(items, total, page, size)


# ------------------------------------------------------------------ 감사 로그


@router.get("/audit-logs", summary="관리자 감사 로그 (archived=true면 3개월 지난 보관 기록)")
async def audit_logs(
    admin: _perm(P.AUDIT_LOG_VIEW),
    session: Session,
    archived: bool = False,
    actor_id: uuid.UUID | None = None,
    result: Literal["ALLOWED", "DENIED", "WOULD_DENY", "ERROR"] | None = None,
    permission: str | None = None,
    keyword: str | None = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    page: Page = 1,
    size: Annotated[int, Query(ge=1, le=200)] = 50,
) -> dict:
    items, total = await admin_access.audit_logs(
        session, archived=archived, actor_id=actor_id, result=result, permission=permission, keyword=keyword,
        date_from=date_from, date_to=date_to, page=page, size=size,
    )
    return _page(items, total, page, size)
