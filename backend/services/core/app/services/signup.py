"""회원 가입: 이메일 인증코드 발송 → 코드 확인 → 가입."""

import secrets
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.errors import AppError
from app.models import EmailVerification, User
from app.schemas.auth import RegisterRequest, UserOut, VerificationPurpose
from app.security import (
    codes_match,
    generate_human_code,
    generate_numeric_code,
    hash_code,
    hash_password,
)
from app.services import email_template, email_templates, member_relations
from app.services.email import EmailSender, EmailSendError


def _now() -> datetime:
    return datetime.now(UTC)


REFERRAL_CODE_MAX_LENGTH = 32


def clean_referral_code(value: str | None) -> str | None:
    """추천 코드 형식만 정리한다 (대문자, 앞뒤 공백 제거). 비었거나 형식이 아니면 None."""
    code = (value or "").strip().upper()
    if not code or len(code) > REFERRAL_CODE_MAX_LENGTH or not code.isalnum():
        return None
    return code


async def find_referrer(session: AsyncSession, value: str | None) -> User | None:
    """추천 코드의 주인을 찾는다. 활성(ACTIVE) 회원의 코드만 유효하다 (정지·비활성·탈퇴 회원 코드는 무효)."""
    code = clean_referral_code(value)
    if not code:
        return None
    return await session.scalar(select(User).where(User.referral_code == code, User.status == "ACTIVE"))


async def require_referrer(session: AsyncSession, value: str | None) -> User | None:
    """가입용 추천 코드 검사. 비었으면 referral_code_required, 틀리면 invalid_referrer_code.

    설정(signup_referral_required)이 꺼져 있으면 비어 있어도 통과한다 (코드가 있으면 그래도 검사).
    """
    if not (value or "").strip():
        if settings.signup_referral_required:
            raise AppError(400, "referral_code_required", "추천 코드를 입력해 주세요.")
        return None
    referrer = await find_referrer(session, value)
    if referrer is None:
        raise AppError(400, "invalid_referrer_code", "존재하지 않는 추천 코드입니다.")
    return referrer


def normalize_email(email: str) -> str:
    return email.strip().lower()


def _clean(value: str | None) -> str | None:
    if value is None:
        return None
    value = value.strip()
    return value or None


async def _find_active_user_by_email(session: AsyncSession, email: str) -> User | None:
    """같은 이메일을 쓰는 탈퇴 안 한 계정 (제휴 계정 포함 — 일반 가입은 제휴 계정 이메일도 거부한다)."""
    return await session.scalar(
        select(User).where(User.email == email, User.status != "WITHDRAWN").limit(1)
    )


async def _latest_verification(
    session: AsyncSession, email: str, purpose: VerificationPurpose, subject_key: str | None = None
) -> EmailVerification | None:
    """가장 최근 코드. subject_key가 있으면 그 계정의 코드만 본다 (같은 이메일을 쓰는 다른 계정과 섞이지 않게)."""
    who = (
        EmailVerification.subject_key == subject_key
        if subject_key
        else (EmailVerification.email == email) & EmailVerification.subject_key.is_(None)
    )
    return await session.scalar(
        select(EmailVerification)
        .where(
            who,
            EmailVerification.purpose == purpose.value,
            EmailVerification.consumed_at.is_(None),
        )
        .order_by(EmailVerification.created_at.desc(), EmailVerification.id.desc())
        .limit(1)
        .with_for_update()
    )


async def _issue_code(
    session: AsyncSession,
    sender: EmailSender,
    email: str,
    purpose: VerificationPurpose,
    locale: str,
    subject_key: str | None = None,
    extra_variables: dict | None = None,
) -> int:
    """6자리 코드를 만들어 저장하고 메일로 보낸다. 메일 발송에 실패하면 코드를 지워 바로 다시 요청할 수 있게 한다.

    유효 시간(분)을 돌려준다.
    """
    now = _now()
    latest = await _latest_verification(session, email, purpose, subject_key)
    cooldown = timedelta(seconds=settings.email_code_resend_cooldown_seconds)
    if latest and latest.created_at > now - cooldown:
        raise AppError(429, "rate_limit_exceeded", "잠시 후 다시 요청해 주세요.")

    code = generate_numeric_code()
    if purpose is VerificationPurpose.WITHDRAW_REQUEST:
        ttl_seconds = settings.withdraw_code_ttl_seconds
    else:
        ttl_seconds = settings.email_code_ttl_minutes * 60
    verification = EmailVerification(
        email=email,
        purpose=purpose.value,
        subject_key=subject_key,
        code_hash=hash_code(code),
        expires_at=now + timedelta(seconds=ttl_seconds),
    )
    session.add(verification)
    await session.commit()
    template_id = email_templates.VERIFICATION_TEMPLATE_IDS[purpose.value]
    expiry_minutes = max(1, -(-ttl_seconds // 60))
    variables = {"verification_code": code, "expiry_minutes": expiry_minutes, **(extra_variables or {})}
    mail = await email_template.render(session, template_id, locale, variables)
    try:
        if mail is None:  # 인증 메일은 항상 만들어지지만, 만약을 위해 실패로 처리한다.
            raise EmailSendError(f"템플릿 없음: {template_id}")
        await sender.send(email, mail, template_id, {"code": code, "purpose": purpose.value, "locale": locale})
    except EmailSendError as exc:
        await session.delete(verification)
        await session.commit()
        raise AppError(502, "email_send_failed", "인증 메일을 보내지 못했습니다. 잠시 후 다시 시도해 주세요.") from exc
    return expiry_minutes


async def send_verification_code(
    session: AsyncSession,
    sender: EmailSender,
    email: str,
    purpose: VerificationPurpose,
    locale: str,
) -> None:
    email = normalize_email(email)

    if purpose is not VerificationPurpose.SIGNUP:
        # 출금·비밀번호 재설정용 코드는 해당 기능을 만들 때 연결한다.
        raise AppError(400, "unsupported_purpose", "지원하지 않는 인증 목적입니다.")

    if await _find_active_user_by_email(session, email):
        raise AppError(409, "email_already_exists", "이미 가입된 이메일입니다.")

    await _issue_code(session, sender, email, purpose, locale)


async def send_withdraw_code(
    session: AsyncSession, sender: EmailSender, user: User, email: str, locale: str
) -> None:
    """출금 신청용 이메일 인증코드. 로그인한 회원 본인 이메일로만 보낸다."""
    if normalize_email(email) != user.email:
        raise AppError(400, "email_mismatch", "본인 이메일로만 인증코드를 받을 수 있습니다.")

    await _issue_code(
        session, sender, user.email, VerificationPurpose.WITHDRAW_REQUEST, locale, subject_key=user_subject(user)
    )


def user_subject(user: User) -> str:
    return f"user:{user.id}"


async def consume_withdraw_code(session: AsyncSession, user: User, code: str) -> None:
    """출금 신청 시 받은 이메일 코드를 확인하고 바로 사용 처리한다 (한 번만 쓸 수 있음). 커밋은 호출한 쪽에서 한다."""
    verification = await _latest_verification(
        session, user.email, VerificationPurpose.WITHDRAW_REQUEST, user_subject(user)
    )
    await consume_code(session, verification, code)


async def consume_code(session: AsyncSession, verification: EmailVerification | None, code: str) -> None:
    """코드를 확인하고 사용 처리한다. 틀리면 시도 횟수를 올려 커밋하고 오류를 낸다. 맞으면 커밋은 호출한 쪽에서 한다."""
    if verification is None or verification.expires_at <= _now():
        raise AppError(400, "verification_code_expired", "인증코드가 없거나 만료되었습니다. 코드를 다시 받아 주세요.")
    if verification.attempts >= settings.email_code_max_attempts:
        raise AppError(429, "verification_too_many_attempts", "입력 횟수를 초과했습니다. 코드를 다시 받아 주세요.")
    if not codes_match(code, verification.code_hash):
        verification.attempts += 1
        await session.commit()
        raise AppError(400, "invalid_verification_code", "인증코드가 올바르지 않습니다.")
    verification.verified_at = verification.consumed_at = _now()


async def verify_code(
    session: AsyncSession, email: str, code: str, purpose: VerificationPurpose
) -> None:
    email = normalize_email(email)
    verification = await _latest_verification(session, email, purpose)

    if verification is None or verification.expires_at <= _now():
        raise AppError(400, "verification_code_expired", "인증코드가 없거나 만료되었습니다. 코드를 다시 받아 주세요.")

    if verification.verified_at is not None:
        return

    if verification.attempts >= settings.email_code_max_attempts:
        raise AppError(429, "verification_too_many_attempts", "입력 횟수를 초과했습니다. 코드를 다시 받아 주세요.")

    if not codes_match(code, verification.code_hash):
        verification.attempts += 1
        await session.commit()
        raise AppError(400, "invalid_verification_code", "인증코드가 올바르지 않습니다.")

    verification.verified_at = _now()
    await session.commit()


async def _generate_unique(session: AsyncSession, column, length: int, prefix: str = "") -> str:
    for _ in range(10):
        candidate = prefix + generate_human_code(length)
        exists = await session.scalar(select(func.count()).where(column == candidate))
        if not exists:
            return candidate
    raise AppError(500, "code_generation_failed", "잠시 후 다시 시도해 주세요.")


def _random_uid() -> str:
    # 첫 자리는 1~9로 해서 항상 10자리 숫자가 되게 한다.
    return str(secrets.randbelow(9) + 1) + "".join(str(secrets.randbelow(10)) for _ in range(9))


async def generate_uid(session: AsyncSession) -> str:
    """회원 Account ID: 임의의 10자리 숫자. 이미 쓰는 번호면 다시 뽑는다 (탈퇴 회원 번호 포함)."""
    for _ in range(20):
        candidate = _random_uid()
        if not await session.scalar(select(func.count()).where(User.uid == candidate)):
            return candidate
    raise AppError(500, "code_generation_failed", "잠시 후 다시 시도해 주세요.")


async def register(session: AsyncSession, body: RegisterRequest, locale: str = "en") -> UserOut:
    email = normalize_email(body.email)

    if body.auth_provider != "LOCAL":
        # Google 가입은 Google 로그인 기능과 함께 연결한다.
        raise AppError(400, "unsupported_auth_provider", "지원하지 않는 가입 방식입니다.")

    if not body.agree_to_terms:
        raise AppError(400, "tos_not_accepted", "이용약관에 동의해야 가입할 수 있습니다.")

    if await _find_active_user_by_email(session, email):
        raise AppError(409, "email_already_exists", "이미 가입된 이메일입니다.")

    verification = await _latest_verification(session, email, VerificationPurpose.SIGNUP)
    valid_since = _now() - timedelta(minutes=settings.signup_verification_valid_minutes)
    if (
        verification is None
        or verification.verified_at is None
        or verification.verified_at < valid_since
    ):
        raise AppError(400, "email_not_verified", "이메일 인증을 먼저 완료해 주세요.")

    referrer = await require_referrer(session, body.referral_code)

    now = _now()
    user = User(
        uid=await generate_uid(session),
        email=email,
        password_hash=hash_password(body.password),
        auth_provider="LOCAL",
        first_name=_clean(body.first_name),
        last_name=_clean(body.last_name),
        country=_clean(body.country),
        city=_clean(body.city),
        state_province=_clean(body.state_province),
        address_line1=_clean(body.address_line1),
        address_line2=_clean(body.address_line2),
        zip_code=_clean(body.zip_code),
        phone=_clean(body.phone),
        email_verified_at=verification.verified_at,
        referral_code=await _generate_unique(session, User.referral_code, 8),
        agreed_to_terms=True,
        subscribed_newsletter=body.subscribe_newsletter,
        locale=locale,
    )
    session.add(user)
    verification.consumed_at = now

    try:
        await session.flush()
        if referrer is not None:
            await member_relations.set_sponsor(
                session, user.id, referrer.id, change_type=member_relations.SIGNUP, reason="가입 초대 코드"
            )
        await session.commit()
    except IntegrityError as exc:
        # 같은 이메일로 동시에 가입 요청이 들어온 경우
        await session.rollback()
        raise AppError(409, "email_already_exists", "이미 가입된 이메일입니다.") from exc

    await session.refresh(user)
    return to_user_out(user, referrer_code=referrer.referral_code if referrer else None)


def to_user_out(
    user: User, referrer_code: str | None = None, total_referrals: int = 0, total_assets: float = 0.0
) -> UserOut:
    return UserOut(
        id=str(user.id),
        uid=user.uid,
        email=user.email,
        role=user.role,
        status=user.status,
        is_active=user.status == "ACTIVE",
        kyc_status=user.kyc_status,
        kyc_reject_reason=user.kyc_reject_reason,
        kyc_submitted_at=user.kyc_submitted_at,
        kyc_approved_at=user.kyc_approved_at,
        kyc_rejected_at=user.kyc_rejected_at,
        auth_provider=user.auth_provider,
        first_name=user.first_name,
        last_name=user.last_name,
        country=user.country,
        city=user.city,
        state_province=user.state_province,
        address_line1=user.address_line1,
        address_line2=user.address_line2,
        zip_code=user.zip_code,
        phone=user.phone,
        admin_note=user.admin_note,
        avatar_url=user.avatar_url,
        email_verified=user.email_verified_at is not None,
        email_verified_at=user.email_verified_at,
        is_2fa_enabled=user.is_2fa_enabled,
        is_email_enabled=user.is_email_enabled,
        created_at=user.created_at,
        last_login_at=user.last_login_at,
        withdrawn_at=user.withdrawn_at,
        referral_code=user.referral_code,
        referrer_code=referrer_code,
        agreed_to_terms=user.agreed_to_terms,
        subscribed_newsletter=user.subscribed_newsletter,
        locale=user.locale,
        grade=user.grade,
        total_referrals=total_referrals,
        total_assets=total_assets,
        can_change_password=user.auth_provider in ("LOCAL", "PARTNER"),
        is_partner_member=user.partner_member_id is not None,
        partner_member_id=user.partner_member_id,
        is_partner_pending=user.is_partner_pending,
    )
