"""역할·관리자 계정 관리 (RBAC 2단계, 2026-12-06 사용자 결정).

권한 상승 방지 규칙 (화면·API 모두 이 함수들을 거친다):
- 내가 가진 권한 안에서만 남에게 줄 수 있다: 역할에 넣는 권한, 관리자에게 주는 역할의 권한 ⊆ 내 권한.
- 내 역할·내 계정은 내가 바꿀 수 없다 (역할 권한 수정, 역할 변경, 관리자 해제, 2FA 초기화).
- 나보다 권한이 큰 관리자(예: 슈퍼관리자)는 건드릴 수 없다.
- 슈퍼관리자(시스템 역할)는 수정·삭제할 수 없고, 활성 슈퍼관리자는 항상 1명 이상 남는다.
모든 변경은 사유가 필수이고 core.admin_role_history에 남는다.
"""

import uuid
from datetime import datetime

from sqlalchemy import delete, func, or_, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.errors import AppError
from app.models import LoginHistory, User, UserBackupCode
from app.models.rbac import (
    AdminAuditLog,
    AdminRole,
    AdminRoleHistory,
    AdminRolePermission,
    AdminUserRole,
)
from app.permissions import ACTIONS, ALL_PERMISSIONS, RESOURCES, SENSITIVE, P
from app.services import rbac, tokens

# 이력 event
ROLE_CREATED = "ROLE_CREATED"
ROLE_UPDATED = "ROLE_UPDATED"
ROLE_PERMISSIONS = "ROLE_PERMISSIONS"
ROLE_DELETED = "ROLE_DELETED"
ADMIN_GRANTED = "ADMIN_GRANTED"
ADMIN_ROLE_CHANGED = "ADMIN_ROLE_CHANGED"
ADMIN_REVOKED = "ADMIN_REVOKED"
ADMIN_2FA_RESET = "ADMIN_2FA_RESET"
ADMIN_LOGOUT = "ADMIN_LOGOUT"


def _reason(reason: str | None) -> str:
    reason = (reason or "").strip()
    if not reason:
        raise AppError(400, "reason_required", "사유를 입력해 주세요.")
    return reason


def _history(session: AsyncSession, event: str, actor: User, reason: str, **values) -> None:
    session.add(AdminRoleHistory(event=event, actor_id=actor.id, reason=reason, **values))


# ---------------------------------------------------------------- 권한 목록


def catalog() -> dict:
    """Permission Matrix의 행(메뉴)·열(액션). 행마다 쓰는 액션만 있다."""
    labels = {"view": "조회", "create": "등록", "update": "수정", "delete": "삭제",
              "approve": "승인", "execute": "실행", "export": "다운로드"}
    by_resource: dict[str, list[P]] = {}
    for p in P:
        by_resource.setdefault(p.value.split(".")[0], []).append(p)
    return {
        "actions": [{"key": a, "label": labels[a]} for a in ACTIONS],
        "resources": [
            {
                "key": r.key,
                "section": r.section,
                "label": r.label,
                "menu_ids": list(r.menu_ids),
                "permissions": [
                    {"key": p.value, "action": p.value.split(".")[1], "sensitive": p in SENSITIVE}
                    for p in by_resource.get(r.key, [])
                ],
            }
            for r in RESOURCES
        ],
    }


def _clean_keys(keys: list[str]) -> set[str]:
    unknown = sorted(set(keys) - ALL_PERMISSIONS)
    if unknown:
        raise AppError(400, "unknown_permission", "없는 권한입니다.", {"permissions": unknown})
    keys_set = set(keys)
    # 조회 없이 다른 액션은 가질 수 없다 → 조회를 자동으로 넣는다.
    for key in list(keys_set):
        resource, action = key.split(".", 1)
        view = f"{resource}.view"
        if action != "view" and view in ALL_PERMISSIONS:
            keys_set.add(view)
    return keys_set


def _ensure_can_grant(actor: rbac.AdminGrant, keys: set[str] | frozenset[str]) -> None:
    beyond = sorted(set(keys) - actor.permissions)
    if beyond:
        raise AppError(
            403, "cannot_grant_beyond_own", "내가 가지지 않은 권한은 줄 수 없습니다.", {"permissions": beyond}
        )


async def _role_keys(session: AsyncSession, role: AdminRole) -> frozenset[str]:
    if role.is_system:
        return ALL_PERMISSIONS
    rows = await session.scalars(
        select(AdminRolePermission.permission_key).where(AdminRolePermission.role_id == role.id)
    )
    return frozenset(rows)


# ---------------------------------------------------------------- 역할


async def get_role(session: AsyncSession, role_id: uuid.UUID, *, lock: bool = False) -> AdminRole:
    stmt = select(AdminRole).where(AdminRole.id == role_id)
    if lock:
        stmt = stmt.with_for_update()
    role = await session.scalar(stmt)
    if role is None:
        raise AppError(404, "role_not_found", "역할을 찾을 수 없습니다.")
    return role


async def _member_counts(session: AsyncSession) -> dict[uuid.UUID, int]:
    rows = await session.execute(
        select(AdminUserRole.role_id, func.count())
        .join(User, User.id == AdminUserRole.user_id)
        .where(User.role == "ADMIN", User.status != "WITHDRAWN")
        .group_by(AdminUserRole.role_id)
    )
    return {role_id: count for role_id, count in rows}


async def _names(session: AsyncSession, ids: set[uuid.UUID | None]) -> dict[uuid.UUID, dict]:
    ids = {i for i in ids if i}
    if not ids:
        return {}
    rows = await session.execute(select(User.id, User.email, User.first_name, User.last_name).where(User.id.in_(ids)))
    return {
        r.id: {"id": str(r.id), "email": r.email, "name": " ".join(x for x in (r.first_name, r.last_name) if x) or None}
        for r in rows
    }


def _role_out(role: AdminRole, count: int, names: dict, keys: frozenset[str] | None = None) -> dict:
    out = {
        "id": str(role.id),
        "code": role.code,
        "name": role.name,
        "description": role.description,
        "is_system": role.is_system,
        "is_active": role.is_active,
        "version": role.version,
        "admin_count": count,
        "updated_at": role.updated_at,
        "updated_by": names.get(role.updated_by),
    }
    if keys is not None:
        out["permissions"] = sorted(keys)
    return out


async def list_roles(session: AsyncSession) -> list[dict]:
    roles = list(await session.scalars(select(AdminRole).order_by(AdminRole.is_system.desc(), AdminRole.created_at)))
    counts = await _member_counts(session)
    names = await _names(session, {r.updated_by for r in roles})
    return [_role_out(r, counts.get(r.id, 0), names) for r in roles]


async def role_detail(session: AsyncSession, role: AdminRole) -> dict:
    counts = await _member_counts(session)
    names = await _names(session, {role.updated_by})
    return _role_out(role, counts.get(role.id, 0), names, await _role_keys(session, role))


async def _ensure_name_free(session: AsyncSession, name: str, exclude: uuid.UUID | None = None) -> str:
    name = name.strip()
    if not name:
        raise AppError(400, "role_name_required", "역할 이름을 입력해 주세요.")
    stmt = select(AdminRole.id).where(func.lower(AdminRole.name) == name.lower())
    if exclude:
        stmt = stmt.where(AdminRole.id != exclude)
    if await session.scalar(stmt):
        raise AppError(409, "role_name_exists", "같은 이름의 역할이 있습니다.")
    return name


async def create_role(
    session: AsyncSession, actor: User, grant: rbac.AdminGrant, *, name: str, description: str | None,
    permissions: list[str] | None, copy_from: uuid.UUID | None, reason: str | None,
) -> AdminRole:
    reason = _reason(reason)
    name = await _ensure_name_free(session, name)
    if copy_from is not None:
        keys = set(await _role_keys(session, await get_role(session, copy_from)))
        if permissions is not None:
            keys = _clean_keys(permissions)
    else:
        keys = _clean_keys(permissions or [])
    _ensure_can_grant(grant, keys)
    role = AdminRole(name=name, description=(description or "").strip() or None, created_by=actor.id, updated_by=actor.id)
    session.add(role)
    await session.flush()
    session.add_all(AdminRolePermission(role_id=role.id, permission_key=k) for k in sorted(keys))
    _history(session, ROLE_CREATED, actor, reason, role_id=role.id,
             added=sorted(keys), after={"name": name, "description": role.description})
    await session.flush()
    await session.refresh(role)
    return role


def _ensure_editable(role: AdminRole, grant: rbac.AdminGrant) -> None:
    if role.is_system:
        raise AppError(400, "system_role_locked", "슈퍼관리자 역할은 바꿀 수 없습니다.")
    if grant.role is not None and grant.role.id == role.id:
        raise AppError(403, "cannot_edit_own_role", "내가 속한 역할은 바꿀 수 없습니다.")


def _check_version(role: AdminRole, version: int | None) -> None:
    if version is not None and version != role.version:
        raise AppError(409, "role_version_conflict", "다른 관리자가 먼저 바꿨습니다. 다시 불러와 주세요.",
                       {"version": role.version})


async def update_role(
    session: AsyncSession, actor: User, grant: rbac.AdminGrant, role: AdminRole, data: dict, reason: str | None
) -> None:
    reason = _reason(reason)
    _ensure_editable(role, grant)
    _check_version(role, data.get("version"))
    before = {"name": role.name, "description": role.description, "is_active": role.is_active}
    if data.get("name") is not None:
        role.name = await _ensure_name_free(session, data["name"], exclude=role.id)
    if "description" in data:
        role.description = (data["description"] or "").strip() or None
    if data.get("is_active") is not None:
        role.is_active = data["is_active"]
    after = {"name": role.name, "description": role.description, "is_active": role.is_active}
    if before == after:
        return
    role.version += 1
    role.updated_by = actor.id
    role.updated_at = func.now()
    _history(session, ROLE_UPDATED, actor, reason, role_id=role.id, before=before, after=after)


async def save_permissions(
    session: AsyncSession, actor: User, grant: rbac.AdminGrant, role: AdminRole,
    permissions: list[str], version: int, reason: str | None,
) -> dict:
    reason = _reason(reason)
    _ensure_editable(role, grant)
    _check_version(role, version)
    new = _clean_keys(permissions)
    old = set(await _role_keys(session, role))
    added, removed = sorted(new - old), sorted(old - new)
    # 넣는 권한도, 빼는 권한도 내가 가진 것이어야 한다 (내가 모르는 권한을 남에게서 빼앗지도 못한다).
    _ensure_can_grant(grant, set(added) | set(removed))
    if added or removed:
        await session.execute(
            delete(AdminRolePermission).where(
                AdminRolePermission.role_id == role.id, AdminRolePermission.permission_key.in_(removed)
            )
        )
        session.add_all(AdminRolePermission(role_id=role.id, permission_key=k) for k in added)
        role.version += 1
        role.updated_by = actor.id
        role.updated_at = func.now()
        _history(session, ROLE_PERMISSIONS, actor, reason, role_id=role.id, added=added, removed=removed)
    return {"added": added, "removed": removed}


async def delete_role(session: AsyncSession, actor: User, grant: rbac.AdminGrant, role: AdminRole, reason: str | None) -> None:
    reason = _reason(reason)
    _ensure_editable(role, grant)
    used = await session.scalar(select(func.count()).select_from(AdminUserRole).where(AdminUserRole.role_id == role.id))
    if used:
        raise AppError(409, "role_in_use", "이 역할을 가진 관리자가 있어 삭제할 수 없습니다.", {"admin_count": used})
    keys = sorted(await _role_keys(session, role))
    _history(session, ROLE_DELETED, actor, reason, role_id=role.id,
             removed=keys, before={"name": role.name, "description": role.description})
    await session.delete(role)


async def history(session: AsyncSession, *, role_id: uuid.UUID | None = None, user_id: uuid.UUID | None = None,
                  page: int = 1, size: int = 20) -> tuple[list[dict], int]:
    stmt = select(AdminRoleHistory)
    if role_id:
        stmt = stmt.where(AdminRoleHistory.role_id == role_id)
    if user_id:
        stmt = stmt.where(AdminRoleHistory.target_user_id == user_id)
    total = await session.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = list(await session.scalars(
        stmt.order_by(AdminRoleHistory.id.desc()).offset((page - 1) * size).limit(size)
    ))
    role_names = dict((await session.execute(select(AdminRole.id, AdminRole.name))).all())
    names = await _names(session, {r.actor_id for r in rows} | {r.target_user_id for r in rows})
    items = [
        {
            "id": r.id, "event": r.event, "role_id": str(r.role_id) if r.role_id else None,
            "role_name": role_names.get(r.role_id) or (r.before or {}).get("name") or (r.after or {}).get("name"),
            "target_user": names.get(r.target_user_id), "actor": names.get(r.actor_id),
            "added": r.added, "removed": r.removed, "before": r.before, "after": r.after,
            "reason": r.reason, "created_at": r.created_at,
        }
        for r in rows
    ]
    return items, total


# ---------------------------------------------------------------- 관리자 계정


async def _active_super_count(session: AsyncSession, exclude: uuid.UUID) -> int:
    return await session.scalar(
        select(func.count())
        .select_from(AdminUserRole)
        .join(AdminRole, AdminRole.id == AdminUserRole.role_id)
        .join(User, User.id == AdminUserRole.user_id)
        .where(AdminRole.is_system.is_(True), User.role == "ADMIN", User.status == "ACTIVE", User.id != exclude)
    ) or 0


async def ensure_covers(session: AsyncSession, actor: User, grant: rbac.AdminGrant, target: User) -> rbac.AdminGrant:
    """나보다 권한이 큰 관리자는 건드릴 수 없다. target이 관리자가 아니면 그냥 통과."""
    if target.role != "ADMIN":
        return rbac.AdminGrant(role=None)
    target_grant = await rbac.load_grant(session, target.id)
    if not grant.is_super and (target_grant.is_super or not target_grant.permissions <= grant.permissions):
        raise AppError(403, "cannot_manage_higher_admin", "나보다 권한이 큰 관리자는 바꿀 수 없습니다.")
    return target_grant


async def ensure_not_last_super(session: AsyncSession, target_grant: rbac.AdminGrant, target_id: uuid.UUID) -> None:
    """target을 빼면 활성 슈퍼관리자가 0명이 되는 변경은 막는다."""
    if target_grant.is_super and await _active_super_count(session, target_id) < 1:
        raise AppError(409, "last_super_admin", "마지막 슈퍼관리자는 바꾸거나 해제할 수 없습니다.")


def _not_self(actor: User, target: User) -> None:
    if actor.id == target.id:
        raise AppError(403, "cannot_manage_self", "내 관리자 계정은 내가 바꿀 수 없습니다.")


async def get_user(session: AsyncSession, user_id: uuid.UUID, *, lock: bool = False) -> User:
    stmt = select(User).where(User.id == user_id)
    if lock:
        stmt = stmt.with_for_update()
    user = await session.scalar(stmt)
    if user is None or user.status == "WITHDRAWN":
        raise AppError(404, "user_not_found", "회원을 찾을 수 없습니다.")
    return user


async def _assignable_role(session: AsyncSession, grant: rbac.AdminGrant, role_id: uuid.UUID) -> AdminRole:
    role = await get_role(session, role_id)
    if not role.is_active:
        raise AppError(400, "role_inactive", "비활성 역할은 줄 수 없습니다.")
    if role.is_system and not grant.is_super:
        raise AppError(403, "cannot_grant_beyond_own", "슈퍼관리자 역할은 슈퍼관리자만 줄 수 있습니다.")
    _ensure_can_grant(grant, await _role_keys(session, role))
    return role


async def list_admins(session: AsyncSession, *, keyword: str | None = None, role_id: uuid.UUID | None = None) -> list[dict]:
    last_login = (
        select(LoginHistory.user_id, func.max(LoginHistory.id).label("last_id"))
        .group_by(LoginHistory.user_id)
        .subquery()
    )
    stmt = (
        select(User, AdminRole, LoginHistory)
        .outerjoin(AdminUserRole, AdminUserRole.user_id == User.id)
        .outerjoin(AdminRole, AdminRole.id == AdminUserRole.role_id)
        .outerjoin(last_login, last_login.c.user_id == User.id)
        .outerjoin(LoginHistory, LoginHistory.id == last_login.c.last_id)
        .where(User.role == "ADMIN", User.status != "WITHDRAWN")
        .order_by(User.created_at)
    )
    if keyword:
        like = f"%{keyword.strip()}%"
        stmt = stmt.where(or_(User.email.ilike(like), User.first_name.ilike(like), User.last_name.ilike(like)))
    if role_id:
        stmt = stmt.where(AdminRole.id == role_id)
    rows = (await session.execute(stmt)).all()
    return [
        {
            "user_id": str(u.id), "uid": u.uid, "email": u.email,
            "name": " ".join(x for x in (u.first_name, u.last_name) if x) or None,
            "status": u.status, "is_2fa_enabled": u.is_2fa_enabled,
            "role": {"id": str(r.id), "code": r.code, "name": r.name, "is_system": r.is_system,
                     "is_active": r.is_active} if r else None,
            "last_login_at": lh.created_at if lh else None,
            "last_login_ip": lh.ip_address if lh else None,
        }
        for u, r, lh in rows
    ]


async def grant_admin(
    session: AsyncSession, actor: User, grant: rbac.AdminGrant, target: User, role_id: uuid.UUID, reason: str | None
) -> None:
    reason = _reason(reason)
    _not_self(actor, target)
    if target.role == "ADMIN":
        raise AppError(409, "already_admin", "이미 관리자입니다. 역할 변경을 써 주세요.")
    if target.status != "ACTIVE":
        raise AppError(400, "cannot_block_admin", "활성 상태의 회원만 관리자로 지정할 수 있습니다.")
    if target.partner_member_id:
        raise AppError(400, "partner_account_not_allowed", "제휴사 회원 계정은 관리자로 지정할 수 없습니다.")
    role = await _assignable_role(session, grant, role_id)
    target.role = "ADMIN"
    session.add(AdminUserRole(user_id=target.id, role_id=role.id, granted_by=actor.id))
    await tokens.revoke_all_for_user(session, target.id)
    _history(session, ADMIN_GRANTED, actor, reason, role_id=role.id, target_user_id=target.id,
             after={"role": role.name})


async def change_admin_role(
    session: AsyncSession, actor: User, grant: rbac.AdminGrant, target: User, role_id: uuid.UUID, reason: str | None
) -> None:
    reason = _reason(reason)
    _not_self(actor, target)
    if target.role != "ADMIN":
        raise AppError(400, "not_admin", "관리자 계정이 아닙니다.")
    target_grant = await ensure_covers(session, actor, grant, target)
    role = await _assignable_role(session, grant, role_id)
    if target_grant.role is not None and target_grant.role.id == role.id:
        return
    if not role.is_system:
        await ensure_not_last_super(session, target_grant, target.id)
    current = await session.scalar(select(AdminUserRole).where(AdminUserRole.user_id == target.id).with_for_update())
    if current is None:
        session.add(AdminUserRole(user_id=target.id, role_id=role.id, granted_by=actor.id))
    else:
        current.role_id, current.granted_by, current.granted_at = role.id, actor.id, func.now()
    await tokens.revoke_all_for_user(session, target.id)
    _history(session, ADMIN_ROLE_CHANGED, actor, reason, role_id=role.id, target_user_id=target.id,
             before={"role": target_grant.role.name if target_grant.role else None}, after={"role": role.name})


async def revoke_admin(session: AsyncSession, actor: User, grant: rbac.AdminGrant, target: User, reason: str | None) -> None:
    reason = _reason(reason)
    _not_self(actor, target)
    if target.role != "ADMIN":
        raise AppError(400, "not_admin", "관리자 계정이 아닙니다.")
    target_grant = await ensure_covers(session, actor, grant, target)
    await ensure_not_last_super(session, target_grant, target.id)
    await remove_admin_role(session, target)
    _history(session, ADMIN_REVOKED, actor, reason, role_id=target_grant.role.id if target_grant.role else None,
             target_user_id=target.id, before={"role": target_grant.role.name if target_grant.role else None})


async def remove_admin_role(session: AsyncSession, target: User) -> None:
    target.role = "USER"
    await session.execute(delete(AdminUserRole).where(AdminUserRole.user_id == target.id))
    await tokens.revoke_all_for_user(session, target.id)


async def reset_2fa(session: AsyncSession, actor: User, grant: rbac.AdminGrant, target: User, reason: str | None) -> None:
    reason = _reason(reason)
    _not_self(actor, target)
    if target.role != "ADMIN":
        raise AppError(400, "not_admin", "관리자 계정이 아닙니다.")
    await ensure_covers(session, actor, grant, target)
    target.is_2fa_enabled = False
    target.totp_secret_encrypted = None
    target.totp_last_used_step = None
    target.two_factor_failed_count = 0
    target.two_factor_locked_until = None
    await session.execute(delete(UserBackupCode).where(UserBackupCode.user_id == target.id))
    await tokens.revoke_all_for_user(session, target.id)
    _history(session, ADMIN_2FA_RESET, actor, reason, target_user_id=target.id)


async def force_logout(session: AsyncSession, actor: User, grant: rbac.AdminGrant, target: User, reason: str | None) -> None:
    reason = _reason(reason)
    if target.role != "ADMIN":
        raise AppError(400, "not_admin", "관리자 계정이 아닙니다.")
    if actor.id != target.id:
        await ensure_covers(session, actor, grant, target)
    await tokens.revoke_all_for_user(session, target.id)
    _history(session, ADMIN_LOGOUT, actor, reason, target_user_id=target.id)


# ---------------------------------------------------------------- 감사 로그


async def audit_logs(
    session: AsyncSession, *, archived: bool = False, actor_id: uuid.UUID | None = None,
    result: str | None = None, permission: str | None = None, keyword: str | None = None,
    date_from: datetime | None = None, date_to: datetime | None = None, page: int = 1, size: int = 50,
) -> tuple[list[dict], int]:
    table = AdminAuditLog.__table__ if not archived else _archive_table()
    c = table.c
    conds = []
    if actor_id:
        conds.append(c.actor_id == actor_id)
    if result:
        conds.append(c.result == result)
    if permission:
        conds.append(c.permission_key.like(f"{permission}%"))
    if keyword:
        like = f"%{keyword.strip()}%"
        conds.append(or_(c.path.ilike(like), c.target_id.ilike(like), c.ip.ilike(like)))
    if date_from:
        conds.append(c.created_at >= date_from)
    if date_to:
        conds.append(c.created_at < date_to)
    total = await session.scalar(select(func.count()).select_from(table).where(*conds)) or 0
    rows = (await session.execute(
        select(table).where(*conds).order_by(c.id.desc()).offset((page - 1) * size).limit(size)
    )).mappings().all()
    names = await _names(session, {r["actor_id"] for r in rows})
    role_names = dict((await session.execute(select(AdminRole.id, AdminRole.name))).all())
    items = [
        {**{k: r[k] for k in ("id", "permission_key", "method", "path", "target_type", "target_id", "result",
                              "status_code", "mode", "ip", "user_agent", "detail", "created_at")},
         "actor": names.get(r["actor_id"]), "role_name": role_names.get(r["role_id"])}
        for r in rows
    ]
    return items, total


_ARCHIVE = None


def _archive_table():
    global _ARCHIVE
    if _ARCHIVE is None:
        _ARCHIVE = AdminAuditLog.__table__.to_metadata(
            AdminAuditLog.metadata, schema="core", name="admin_audit_logs_archive"
        )
    return _ARCHIVE


async def archive_audit_logs(session: AsyncSession, *, months: int, batch: int = 5000) -> int:
    """온라인 조회 기간(months)이 지난 감사 로그를 보관 표로 옮긴다 (삭제 안 함, 2026-12-06 결정)."""
    await session.execute(text("select set_config('core.audit_archive', 'on', true)"))
    result = await session.execute(
        text(
            "with moved as ("
            "  delete from core.admin_audit_logs where id in ("
            "    select id from core.admin_audit_logs"
            "    where created_at < now() - make_interval(months => :months)"
            "    order by id limit :batch)"
            "  returning *)"
            " insert into core.admin_audit_logs_archive overriding system value select * from moved"
        ),
        {"months": months, "batch": batch},
    )
    await session.commit()
    return result.rowcount or 0


async def run_archive(sessionmaker) -> dict:
    """Worker: 한 번에 batch씩, 옮길 것이 없을 때까지."""
    from app.config import settings

    moved = 0
    while True:
        async with sessionmaker() as session:
            n = await archive_audit_logs(session, months=settings.audit_log_online_months)
        moved += n
        if n < 5000:
            return {"moved": moved}
