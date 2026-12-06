"""회원 보안 상태 관리자 변경 (백오피스 회원 상세 '보안' > 정보수정).

- KYC: NONE·PENDING·APPROVED·REJECTED 중 아무 값으로 바꿀 수 있다. Sumsub가 나중에 심사 결과 웹훅을 보내면
  그 결과로 다시 덮어쓴다 (웹훅이 원본).
- 이메일 인증: 미인증 → 인증 완료만 (2026-12-06 사용자 결정). 미인증으로 되돌리면 로그인이 막히는데
  기존 회원이 스스로 다시 인증할 화면이 없어서다.
- 2단계 인증: 해제(초기화)만. 관리자가 켤 수는 없다 (회원 OTP 앱과 비밀 키를 맞춰야 함). 해제하면 백업 코드를
  지우고 그 회원의 모든 로그인을 끊는다.
- 바뀐 항목마다 core.user_security_history에 사유와 함께 남긴다.
"""

import uuid
from datetime import UTC, datetime

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.errors import AppError
from app.models import User, UserBackupCode, UserSecurityHistory
from app.services import tokens
from app.services.user_admin import _apply_kyc_status

KYC = "KYC"
EMAIL_VERIFIED = "EMAIL_VERIFIED"
TWO_FACTOR = "TWO_FACTOR"


def _now() -> datetime:
    return datetime.now(UTC)


def _record(session: AsyncSession, user: User, item: str, before: str, after: str, reason: str, actor: User) -> None:
    session.add(
        UserSecurityHistory(
            user_id=user.id, item=item, from_value=before, to_value=after, reason=reason, changed_by=actor.id
        )
    )


async def update_security(session: AsyncSession, user: User, data: dict, actor: User) -> list[str]:
    """바꾼 항목 이름 목록을 돌려준다. 바뀐 것이 없으면 400."""
    if user.status == "WITHDRAWN":
        raise AppError(409, "account_already_withdrawn", "탈퇴한 회원입니다.")
    reason = (data.get("reason") or "").strip()
    if not reason:
        raise AppError(400, "reason_required", "변경 사유를 입력해 주세요.")
    changed: list[str] = []

    kyc_status = data.get("kyc_status")
    if kyc_status:
        reject_reason = (data.get("kyc_reject_reason") or "").strip() or None
        if kyc_status == "REJECTED" and not reject_reason:
            raise AppError(400, "kyc_reject_reason_required", "KYC 반려 사유를 입력해 주세요.")
        before = user.kyc_status
        reason_changed = kyc_status == "REJECTED" and reject_reason != user.kyc_reject_reason
        if kyc_status != before or reason_changed:
            _apply_kyc_status(user, kyc_status)
            if kyc_status == "REJECTED":
                user.kyc_reject_reason = reject_reason
            elif kyc_status == "NONE":
                user.kyc_reject_reason = None
            _record(session, user, KYC, before, kyc_status, reason, actor)
            changed.append(KYC)

    email_verified = data.get("email_verified")
    if email_verified is not None:
        verified = user.email_verified_at is not None
        if email_verified and not verified:
            user.email_verified_at = _now()
            _record(session, user, EMAIL_VERIFIED, "UNVERIFIED", "VERIFIED", reason, actor)
            changed.append(EMAIL_VERIFIED)
        elif not email_verified and verified:
            raise AppError(400, "email_unverify_not_allowed", "인증된 이메일을 미인증으로 되돌릴 수 없습니다.")

    if data.get("disable_2fa"):
        if user.role == "ADMIN":
            raise AppError(400, "use_admin_2fa_reset", "관리자 계정의 2단계 인증은 시스템 > 관리자 계정에서 초기화합니다.")
        if user.is_2fa_enabled or user.totp_secret_encrypted:
            user.is_2fa_enabled = False
            user.totp_secret_encrypted = None
            user.totp_last_used_step = None
            user.two_factor_failed_count = 0
            user.two_factor_locked_until = None
            await session.execute(delete(UserBackupCode).where(UserBackupCode.user_id == user.id))
            await tokens.revoke_all_for_user(session, user.id)
            _record(session, user, TWO_FACTOR, "ENABLED", "DISABLED", reason, actor)
            changed.append(TWO_FACTOR)

    if not changed:
        raise AppError(400, "nothing_changed", "바뀐 항목이 없습니다.")
    user.updated_at = _now()
    return changed


async def history(session: AsyncSession, user_id: uuid.UUID, page: int, size: int) -> tuple[list[dict], int]:
    where = UserSecurityHistory.user_id == user_id
    total = await session.scalar(select(func.count()).select_from(UserSecurityHistory).where(where)) or 0
    actor = User.__table__.alias("actor")
    rows = (
        await session.execute(
            select(UserSecurityHistory, actor.c.email)
            .outerjoin(actor, actor.c.id == UserSecurityHistory.changed_by)
            .where(where)
            .order_by(UserSecurityHistory.created_at.desc(), UserSecurityHistory.id.desc())
            .offset((page - 1) * size)
            .limit(size)
        )
    ).all()
    items = [
        {
            "id": r.id,
            "item": r.item,
            "from_value": r.from_value,
            "to_value": r.to_value,
            "reason": r.reason,
            "changed_by": str(r.changed_by) if r.changed_by else None,
            "changed_by_email": email,
            "created_at": r.created_at,
        }
        for r, email in rows
    ]
    return items, total
