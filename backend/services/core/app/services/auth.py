"""로그인, 토큰 재발급, 로그아웃."""

from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.errors import AppError
from app.models import LoginHistory, User
from app.security import verify_password
from app.services import partner_account, rbac, tokens

# 백오피스가 모든 요청에 붙이는 헤더 값 (X-Client-App). 관리자 로그인·토큰 갱신은 이 값이 있어야 한다.
BACKOFFICE = "backoffice"


@dataclass
class LoginResult:
    user: User
    access_token: str | None = None
    refresh_token: str | None = None
    # 2FA를 켠 회원은 정식 토큰 대신 임시 토큰만 받는다.
    two_factor_temp_token: str | None = None
    refresh_expires_at: datetime | None = None


def _now() -> datetime:
    return datetime.now(UTC)


def ensure_can_sign_in(user: User) -> None:
    if user.status != "ACTIVE":
        # 기존 서버와 같이 409로 응답한다 (프론트는 409를 로그인 실패로 보여 준다).
        raise AppError(409, "account_deactivated", "Account is deactivated")


def ensure_client_allowed(user: User, client: str | None, ip_address: str | None) -> None:
    """RBAC 4단계: 관리자는 백오피스에서만, 백오피스는 관리자만 로그인한다. 허용 IP 목록이 있으면 그 IP만.

    - 웹(회원 사이트)에서 관리자 계정: 403 admin_web_login_blocked (ADMIN_WEB_LOGIN_BLOCKED=false면 허용)
    - 백오피스에서 일반 회원 계정: 403 not_admin
    - 백오피스 IP 허용 목록 밖: 403 admin_ip_not_allowed
    """
    if client == BACKOFFICE:
        if user.role != "ADMIN":
            raise AppError(403, "not_admin", "관리자 계정이 아닙니다.")
        if not rbac.ip_allowed(ip_address):
            raise AppError(403, "admin_ip_not_allowed", "허용되지 않은 IP에서는 백오피스에 접속할 수 없습니다.")
    elif user.role == "ADMIN" and settings.admin_web_login_blocked:
        raise AppError(403, "admin_web_login_blocked", "관리자 계정은 백오피스에서만 로그인할 수 있습니다.")


async def login(
    session: AsyncSession,
    email: str,
    password: str,
    ip_address: str | None,
    user_agent: str | None,
    locale: str | None = None,
    client: str | None = None,
) -> LoginResult:
    """email에는 이메일 또는 제휴사 Member ID가 온다 (`@`가 없으면 Member ID)."""
    identifier = email.strip()
    # 프론트는 404를 "가입되지 않은 이메일", 409를 "비밀번호 오류"로 보여 준다 (기존 서버와 동일).
    if partner_account.is_member_id(identifier):
        partner = await partner_account.find_partner(session, identifier)
        if partner is None:
            raise AppError(404, "not_found", "user not found")
        user = await partner_account.account_of(session, partner)
        if user is None or user.status == "WITHDRAWN":
            # 아직 Altos 계정이 없다: 비밀번호는 보지 않고 활성화 단계로 안내한다.
            partner_account.ensure_activatable(partner)
            raise partner_account.activation_required_error(partner)
        if user.is_partner_pending:
            # 사전 가입 계정(활성화 전, 비밀번호 없음): 계정이 없을 때와 같이 활성화 단계로 안내한다.
            partner_account.ensure_pending_can_activate(user)
            partner_account.ensure_activatable(partner)
            raise partner_account.activation_required_error(partner)
    else:
        user = await partner_account.find_standard_user(session, identifier)
        if user is None:
            if await partner_account.has_partner_account_with_email(session, identifier):
                raise AppError(404, "partner_use_member_id", "제휴사 회원은 Member ID로 로그인해 주세요.")
            raise AppError(404, "not_found", "user not found")

    if not user.password_hash or not verify_password(password, user.password_hash):
        raise AppError(409, "invalid_credentials", "Invalid password")

    ensure_can_sign_in(user)
    ensure_client_allowed(user, client, ip_address)

    if user.email_verified_at is None and user.role != "ADMIN":
        raise AppError(409, "email_not_verified", "Email not verified. Please verify your email first.")

    if user.is_2fa_enabled:
        return LoginResult(user=user, two_factor_temp_token=tokens.create_2fa_temp_token(user))

    return await complete_login(session, user, ip_address, user_agent, locale)


async def complete_login(
    session: AsyncSession,
    user: User,
    ip_address: str | None,
    user_agent: str | None,
    locale: str | None = None,
) -> LoginResult:
    """비밀번호(와 2FA) 확인을 마친 회원에게 토큰을 발급하고 로그인 이력을 남긴다.

    locale을 주면 회원 언어로 저장한다 (로그인한 웹 화면의 언어).
    """
    if locale in ("en", "ko"):
        user.locale = locale
    user.last_login_at = _now()
    user.last_login_ip = ip_address
    session.add(
        LoginHistory(
            user_id=user.id,
            ip_address=ip_address,
            user_agent=user_agent[:500] if user_agent else None,
        )
    )
    started_at = _now()
    expires_at = tokens.refresh_expires_at(user, started_at)
    refresh_token = tokens.issue_refresh_token(
        session, user, ip_address, user_agent, expires_at, session_started_at=started_at
    )
    await session.commit()
    return LoginResult(
        user=user,
        access_token=tokens.create_access_token(user),
        refresh_token=refresh_token,
        refresh_expires_at=expires_at,
    )


async def refresh(
    session: AsyncSession, raw_token: str, ip_address: str | None, user_agent: str | None,
    client: str | None = None,
) -> LoginResult:
    stored = await tokens.find_refresh_token(session, raw_token)
    if stored is None or stored.expires_at <= _now():
        raise AppError(401, "invalid_refresh_token", "Invalid or expired refresh token")

    if stored.revoked_at is not None:
        # 이미 바꾼 토큰이 다시 들어왔다 = 토큰이 새어 나갔을 수 있다. 모든 세션을 끊는다.
        await tokens.revoke_all_for_user(session, stored.user_id)
        await session.commit()
        raise AppError(401, "invalid_refresh_token", "Invalid or expired refresh token")

    user = await session.get(User, stored.user_id)
    if user is None:
        raise AppError(401, "invalid_refresh_token", "Invalid or expired refresh token")
    if user.status != "ACTIVE":
        stored.revoked_at = _now()
        await session.commit()
        raise AppError(401, "account_deactivated", "Account is deactivated")

    try:
        ensure_client_allowed(user, client, ip_address)
    except AppError as exc:
        stored.revoked_at = _now()
        await session.commit()
        raise AppError(401, exc.error_code, exc.message) from exc

    stored.revoked_at = _now()
    # 관리자는 처음 로그인한 때부터 12시간이 지나면 다시 로그인해야 한다 (갱신해도 만료가 늘지 않음).
    # 회원은 갱신할 때마다 유휴 만료(90분)가 다시 시작되지만, 처음 로그인 후 24시간을 넘지 않는다.
    if user.role == "ADMIN":
        expires_at = stored.expires_at
    else:
        expires_at = tokens.refresh_expires_at(user, stored.session_started_at)
    new_refresh = tokens.issue_refresh_token(
        session, user, ip_address, user_agent, expires_at, session_started_at=stored.session_started_at
    )
    await session.commit()
    return LoginResult(
        user=user, access_token=tokens.create_access_token(user), refresh_token=new_refresh,
        refresh_expires_at=expires_at,
    )


async def logout(session: AsyncSession, raw_token: str | None) -> None:
    if not raw_token:
        return
    stored = await tokens.find_refresh_token(session, raw_token)
    if stored is not None and stored.revoked_at is None:
        stored.revoked_at = _now()
        await session.commit()
