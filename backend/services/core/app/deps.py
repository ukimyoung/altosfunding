"""인증 의존성. 라우터에서 Depends(get_current_user) / RequirePerm(P.XXX)으로 쓴다.

관리자 API는 모두 권한 키 하나를 가진다 (RBAC, app/permissions.py):

    admin: Annotated[User, RequirePerm(P.MEMBER_VIEW)]
"""

from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.db import get_session
from app.errors import AppError
from app.models import User
from app.permissions import PARTNER_IB_PERMS, PARTNER_NETWORK_PERMS, P
from app.services import rbac, tokens
from app.services.email import EmailSender, get_email_sender

_bearer = HTTPBearer(auto_error=False)

Session = Annotated[AsyncSession, Depends(get_session)]


async def get_current_user(
    session: Session,
    creds: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> User:
    if creds is None:
        raise AppError(401, "not_authenticated", "로그인이 필요합니다.")
    try:
        user_id = tokens.decode_token(creds.credentials, tokens.ACCESS)
    except tokens.InvalidTokenError as exc:
        raise AppError(401, "invalid_token", "로그인 정보가 만료되었습니다. 다시 로그인해 주세요.") from exc

    user = await session.get(User, user_id)
    if user is None or user.status == "WITHDRAWN":
        raise AppError(401, "user_not_found", "로그인 정보가 올바르지 않습니다.")
    if user.status != "ACTIVE":
        raise AppError(403, "account_deactivated", "Account is deactivated")
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


async def get_optional_user(
    session: Session,
    creds: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> User | None:
    """로그인하지 않아도 되는 API용. 토큰이 없거나 맞지 않으면 None (기존 서버와 같음)."""
    if creds is None:
        return None
    try:
        user_id = tokens.decode_token(creds.credentials, tokens.ACCESS)
    except tokens.InvalidTokenError:
        return None
    user = await session.get(User, user_id)
    if user is None or user.status != "ACTIVE":
        return None
    return user


OptionalUser = Annotated[User | None, Depends(get_optional_user)]


REAUTH_HEADER = "x-reauth-token"


def _ensure_ip(request: Request) -> None:
    if not rbac.ip_allowed(rbac.client_ip(request)):
        raise AppError(403, "admin_ip_not_allowed", "허용되지 않은 IP에서는 백오피스에 접속할 수 없습니다.")


def _ensure_2fa(user: User) -> None:
    """ADMIN_2FA_REQUIRED가 켜져 있으면 2FA를 켠 관리자만 관리자 API를 쓸 수 있다 (2FA 설정 API는 /auth/2fa/*)."""
    if settings.admin_2fa_required and not user.is_2fa_enabled:
        raise AppError(403, "admin_2fa_required", "관리자 계정은 2단계 인증(2FA)을 먼저 설정해야 합니다.")


def _ensure_reauth(request: Request, user: User) -> None:
    """재인증(OTP 다시 입력) 확인. POST /admin/me/reauth로 받은 토큰을 X-Reauth-Token 헤더로 보낸다."""
    if not settings.admin_reauth_required:
        return
    raw = request.headers.get(REAUTH_HEADER)
    try:
        if raw and tokens.decode_token(raw, tokens.ADMIN_REAUTH) == user.id:
            return
    except tokens.InvalidTokenError:
        pass
    raise AppError(403, "reauth_required", "이 작업은 OTP(또는 비밀번호)를 한 번 더 확인해야 합니다.")


async def require_admin(request: Request, user: CurrentUser) -> User:
    """관리자(ADMIN)인지만 본다. 권한 키가 필요 없는 관리자 공통 API(/admin/me/*)에만 쓴다.

    2FA 필수 여부는 여기서 막지 않는다 (백오피스가 이 응답을 보고 2FA 설정 화면으로 보낸다).
    """
    if user.role != "ADMIN":
        raise AppError(403, "forbidden", "Permission denied")
    _ensure_ip(request)
    return user


AdminUser = Annotated[User, Depends(require_admin)]


async def _check(
    request: Request, session: AsyncSession, user: User, key: str, read_audit: bool, always_enforce: bool = False,
    reauth: bool = False,
) -> User:
    if user.role != "ADMIN":
        rbac.remember(request, rbac.AuditContext(user.id, None, key, rbac.DENIED))
        raise AppError(403, "forbidden", "Permission denied")
    grant = await rbac.load_grant(session, user.id)
    role_id = grant.role.id if grant.role else None
    # 4단계 보안: IP 허용 목록·2FA 필수·재인증은 RBAC_MODE와 상관없이 막는다.
    try:
        _ensure_ip(request)
        _ensure_2fa(user)
        if reauth:
            _ensure_reauth(request, user)
    except AppError:
        rbac.remember(request, rbac.AuditContext(user.id, role_id, key, rbac.DENIED))
        raise
    if key in grant.permissions:
        rbac.remember(request, rbac.AuditContext(user.id, role_id, key, rbac.ALLOWED, read_audit))
        return user
    if always_enforce or rbac.enforcing():
        rbac.remember(request, rbac.AuditContext(user.id, role_id, key, rbac.DENIED))
        raise AppError(403, "permission_denied", "이 기능을 사용할 권한이 없습니다.", {"permission": key})
    rbac.remember(request, rbac.AuditContext(user.id, role_id, key, rbac.WOULD_DENY))
    return user


def require_perm(key: P, *, read_audit: bool = False, always_enforce: bool = False, reauth: bool = False):
    """권한 키 하나를 검사하는 의존성. read_audit=True면 조회(GET)도 감사 로그에 남긴다 (회원 상세 등).

    always_enforce=True면 RBAC_MODE가 shadow여도 막는다 (역할·관리자 계정·감사 로그 관리 API).
    reauth=True면 재인증 토큰(X-Reauth-Token)이 있어야 한다 (역할·권한 변경, 관리자 지정·해제, 돈 승인).
    """

    async def dependency(request: Request, session: Session, user: CurrentUser) -> User:
        return await _check(request, session, user, key.value, read_audit, always_enforce, reauth)

    dependency.__name__ = f"require_perm[{key.value}]"
    dependency.permission = key  # type: ignore[attr-defined]  # 누락 검사 테스트가 읽는다
    dependency.reauth = reauth  # type: ignore[attr-defined]
    return dependency


def RequirePerm(key: P, *, read_audit: bool = False, always_enforce: bool = False, reauth: bool = False):
    return Depends(require_perm(key, read_audit=read_audit, always_enforce=always_enforce, reauth=reauth))


def require_platform_config_perm(write: bool):
    """/admin/platform-config/{scope}: scope마다 메뉴가 다르다. DEMO=데모 계정 관리, 그 밖=시스템 설정."""

    async def dependency(request: Request, session: Session, user: CurrentUser) -> User:
        demo = request.path_params.get("scope") == "DEMO"
        if demo:
            key = P.DEMO_OPTION_UPDATE if write else P.DEMO_OPTION_VIEW
        else:
            key = P.SYSTEM_UPDATE if write else P.SYSTEM_VIEW
        return await _check(request, session, user, key.value, False)

    dependency.__name__ = "require_perm[platform_config]"
    dependency.reauth = False  # type: ignore[attr-defined]
    dependency.permission = (  # type: ignore[attr-defined]
        (P.DEMO_OPTION_UPDATE, P.SYSTEM_UPDATE) if write else (P.DEMO_OPTION_VIEW, P.SYSTEM_VIEW)
    )
    return dependency


def require_partner_network_perm(write: bool):
    """/admin/partner-network/{site}: 제휴사마다 메뉴·권한이 다르다 (파트너(10power)·파트너(xnsoft))."""

    async def dependency(request: Request, session: Session, user: CurrentUser) -> User:
        perms = PARTNER_NETWORK_PERMS.get(request.path_params.get("site", ""))
        if perms is None:
            raise AppError(404, "partner_site_not_found", "알 수 없는 제휴사입니다.")
        return await _check(request, session, user, perms[1 if write else 0].value, False)

    dependency.__name__ = "require_perm[partner_network]"
    dependency.reauth = False  # type: ignore[attr-defined]
    dependency.permission = tuple(p[1 if write else 0] for p in PARTNER_NETWORK_PERMS.values())  # type: ignore[attr-defined]
    return dependency


def require_partner_ib_perm(action: str):
    """/admin/partner-ib/{site}: 제휴사마다 'IB 파트너 관리' 메뉴 권한이 다르다 (action = view·create·update)."""

    async def dependency(request: Request, session: Session, user: CurrentUser) -> User:
        perms = PARTNER_IB_PERMS.get(request.path_params.get("site", ""))
        if perms is None:
            raise AppError(404, "partner_site_not_found", "알 수 없는 제휴사입니다.")
        return await _check(request, session, user, perms[action].value, False)

    dependency.__name__ = f"require_perm[partner_ib.{action}]"
    dependency.reauth = False  # type: ignore[attr-defined]
    dependency.permission = tuple(p[action] for p in PARTNER_IB_PERMS.values())  # type: ignore[attr-defined]
    return dependency


# 메일 발송기 (테스트에서는 dependency_overrides로 바꾼다)
Sender = Annotated[EmailSender, Depends(get_email_sender)]
