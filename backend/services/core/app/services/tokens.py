"""JWT access token과 DB에 저장하는 refresh token."""

import hashlib
import secrets
import uuid
from datetime import UTC, datetime, timedelta

import jwt
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models import RefreshToken, User

ALGORITHM = "HS256"
ACCESS = "access"
TWO_FACTOR_PENDING = "2fa_pending"
ADMIN_REAUTH = "admin_reauth"


class InvalidTokenError(Exception):
    pass


def _now() -> datetime:
    return datetime.now(UTC)


def create_access_token(user: User) -> str:
    now = _now()
    payload = {
        "sub": str(user.id),
        "role": user.role,
        "type": ACCESS,
        "iat": now,
        "exp": now + timedelta(minutes=settings.jwt_access_expire_minutes),
    }
    return jwt.encode(payload, settings.secret_key, algorithm=ALGORITHM)


def create_2fa_temp_token(user: User) -> str:
    now = _now()
    payload = {
        "sub": str(user.id),
        "type": TWO_FACTOR_PENDING,
        "iat": now,
        "exp": now + timedelta(minutes=settings.jwt_2fa_temp_expire_minutes),
    }
    return jwt.encode(payload, settings.secret_key, algorithm=ALGORITHM)


def create_reauth_token(user: User) -> tuple[str, datetime]:
    """관리자 재인증(OTP 다시 입력) 확인 토큰. X-Reauth-Token 헤더로 보내며 settings.admin_reauth_minutes 동안 유효."""
    now = _now()
    exp = now + timedelta(minutes=settings.admin_reauth_minutes)
    payload = {"sub": str(user.id), "type": ADMIN_REAUTH, "iat": now, "exp": exp}
    return jwt.encode(payload, settings.secret_key, algorithm=ALGORITHM), exp


def decode_token(token: str, expected_type: str) -> uuid.UUID:
    """서명·만료·종류를 확인하고 회원 id를 돌려준다."""
    try:
        payload = jwt.decode(token, settings.secret_key, algorithms=[ALGORITHM])
        if payload.get("type") != expected_type:
            raise InvalidTokenError("wrong token type")
        return uuid.UUID(payload["sub"])
    except (jwt.PyJWTError, KeyError, ValueError) as exc:
        raise InvalidTokenError(str(exc)) from exc


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def refresh_expires_at(user: User) -> datetime:
    """새 로그인의 refresh token 만료 시각. 관리자는 12시간(설정), 회원은 7일."""
    if user.role == "ADMIN":
        return _now() + timedelta(hours=settings.admin_refresh_expire_hours)
    return _now() + timedelta(days=settings.jwt_refresh_expire_days)


def issue_refresh_token(
    session: AsyncSession, user: User, ip_address: str | None, user_agent: str | None,
    expires_at: datetime | None = None,
) -> str:
    """새 refresh token을 만들어 세션에 추가한다. 커밋은 호출한 쪽에서 한다.

    expires_at을 주면 그 시각에 끝난다 (관리자 토큰 갱신 때 처음 로그인 시각 기준 만료를 이어 간다).
    """
    token = secrets.token_urlsafe(48)
    session.add(
        RefreshToken(
            user_id=user.id,
            token_hash=_hash(token),
            expires_at=expires_at or refresh_expires_at(user),
            ip_address=ip_address,
            user_agent=user_agent[:500] if user_agent else None,
        )
    )
    return token


async def find_refresh_token(session: AsyncSession, token: str) -> RefreshToken | None:
    from sqlalchemy import select

    return await session.scalar(
        select(RefreshToken).where(RefreshToken.token_hash == _hash(token)).with_for_update()
    )


async def revoke_all_for_user(
    session: AsyncSession, user_id: uuid.UUID, keep_token: str | None = None
) -> None:
    """회원의 refresh token을 모두 폐기한다. keep_token이 있으면 그 세션만 남긴다."""
    stmt = update(RefreshToken).where(
        RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None)
    )
    if keep_token:
        stmt = stmt.where(RefreshToken.token_hash != _hash(keep_token))
    await session.execute(stmt.values(revoked_at=_now()))


def refresh_cookie_max_age(expires_at: datetime | None = None) -> int:
    if expires_at is not None:
        return max(int((expires_at - _now()).total_seconds()), 0)
    return settings.jwt_refresh_expire_days * 24 * 60 * 60
