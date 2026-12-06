"""백오피스 관리자 역할·권한 (RBAC, 2026-12-06 사용자 결정).

- 관리자(users.role = ADMIN) 1명 = 역할 1개 (core.admin_user_roles).
- 역할의 권한 = core.admin_role_permissions. 시스템 역할(슈퍼관리자)은 행과 상관없이 모든 권한.
- 권한은 토큰에 넣지 않고 요청마다 DB에서 읽는다 → 바꾼 권한이 다음 요청부터 바로 적용된다.
- RBAC_MODE: shadow = 막지 않고 '막았을 요청'만 감사 로그에 남김, enforce = 403.
"""

import ipaddress
import logging
import uuid
from dataclasses import dataclass, field

from fastapi import Request
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app import db
from app.config import settings
from app.models.rbac import AdminAuditLog, AdminRole, AdminRolePermission, AdminUserRole
from app.permissions import ALL_PERMISSIONS

log = logging.getLogger(__name__)

# 감사 로그 결과
ALLOWED = "ALLOWED"
DENIED = "DENIED"
WOULD_DENY = "WOULD_DENY"  # shadow 모드에서 권한이 없었지만 통과시킨 요청

# 요청 본문은 남기지 않는다. 경로 값·쿼리만 남기되 이 이름은 가린다.
_MASKED_QUERY_KEYS = {"password", "new_password", "code", "otp", "token", "secret"}


@dataclass
class AdminGrant:
    role: AdminRole | None
    permissions: frozenset[str] = field(default_factory=frozenset)

    @property
    def is_super(self) -> bool:
        return bool(self.role and self.role.is_system)


def enforcing() -> bool:
    return settings.rbac_mode == "enforce"


async def load_grant(session: AsyncSession, user_id: uuid.UUID) -> AdminGrant:
    role = await session.scalar(
        select(AdminRole)
        .join(AdminUserRole, AdminUserRole.role_id == AdminRole.id)
        .where(AdminUserRole.user_id == user_id, AdminRole.is_active.is_(True))
    )
    if role is None:
        return AdminGrant(role=None)
    if role.is_system:
        return AdminGrant(role=role, permissions=ALL_PERMISSIONS)
    keys = await session.scalars(
        select(AdminRolePermission.permission_key).where(AdminRolePermission.role_id == role.id)
    )
    return AdminGrant(role=role, permissions=frozenset(keys))


def ip_allowed(ip: str | None) -> bool:
    """백오피스 접속 IP 허용 목록(ADMIN_IP_ALLOWLIST). 목록이 비어 있으면 모두 허용(기본, 꺼짐)."""
    raw = [x.strip() for x in settings.admin_ip_allowlist.split(",") if x.strip()]
    if not raw:
        return True
    if not ip:
        return False
    try:
        addr = ipaddress.ip_address(ip)
    except ValueError:
        return False
    for item in raw:
        try:
            if addr in ipaddress.ip_network(item, strict=False):
                return True
        except ValueError:
            log.warning("ADMIN_IP_ALLOWLIST 값이 올바르지 않습니다: %s", item)
    return False


def client_ip(request: Request) -> str | None:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else None


@dataclass
class AuditContext:
    actor_id: uuid.UUID
    role_id: uuid.UUID | None
    permission_key: str | None
    result: str
    read_audit: bool = False


def remember(request: Request, ctx: AuditContext) -> None:
    """require_perm이 판단한 결과를 요청에 남긴다. 응답 뒤 미들웨어(write_audit)가 감사 로그로 쓴다."""
    request.state.rbac_audit = ctx


def _should_write(method: str, ctx: AuditContext) -> bool:
    if ctx.result != ALLOWED:
        return True
    if method != "GET":
        return True
    return ctx.read_audit or (ctx.permission_key or "").endswith(".export")


def _target(path_params: dict) -> tuple[str | None, str | None]:
    if not path_params:
        return None, None
    name, value = next(reversed(path_params.items()))
    return name.removesuffix("_id"), str(value)


async def write_audit(request: Request, status_code: int) -> None:
    ctx: AuditContext | None = getattr(request.state, "rbac_audit", None)
    if ctx is None or not _should_write(request.method, ctx):
        return
    target_type, target_id = _target(dict(request.path_params))
    query = {k: ("***" if k.lower() in _MASKED_QUERY_KEYS else v) for k, v in request.query_params.items()}
    detail = {"path_params": {k: str(v) for k, v in request.path_params.items()}, "query": query}
    route = request.scope.get("route")
    row = AdminAuditLog(
        actor_id=ctx.actor_id,
        role_id=ctx.role_id,
        permission_key=ctx.permission_key,
        method=request.method,
        path=getattr(route, "path", request.url.path),
        target_type=target_type,
        target_id=target_id,
        result=ctx.result,
        status_code=status_code,
        mode=settings.rbac_mode,
        ip=client_ip(request),
        user_agent=(request.headers.get("user-agent") or "")[:500] or None,
        detail=detail,
    )
    try:
        async for session in db.get_session():
            session.add(row)
            await session.commit()
    except Exception:  # 감사 로그 실패로 응답을 바꾸지 않는다. 로그로 알린다.
        log.exception("관리자 감사 로그 기록 실패: %s %s", request.method, request.url.path)


async def assign_super_admins(session: AsyncSession) -> int:
    """역할이 없는 ADMIN을 슈퍼관리자로 지정한다 (마이그레이션과 같은 규칙, 테스트·복구용)."""
    result = await session.execute(
        text(
            "insert into core.admin_user_roles (user_id, role_id) "
            "select u.id, r.id from core.users u cross join core.admin_roles r "
            "where u.role = 'ADMIN' and r.code = 'super_admin' "
            "on conflict (user_id) do nothing"
        )
    )
    return result.rowcount or 0
