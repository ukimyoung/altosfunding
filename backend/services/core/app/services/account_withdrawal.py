"""회원 탈퇴 조건 확인 (2026-12-16 사용자 결정).

탈퇴를 막는 조건 (하나라도 있으면 탈퇴 불가):
1. CHALLENGE_IN_PROGRESS   진행 중이거나 발급 대기 중인 챌린지 계좌
2. CHALLENGE_RESULT_PENDING 양방향 거래 검토로 결과가 보류된 챌린지 계좌 ('결과 확인 중')
3. FUNDED_ISSUE_PENDING    합격했지만 펀디드 계좌가 아직 발급되지 않은 챌린지 계좌
4. FUNDED_ACTIVE           활성 펀디드 계좌 (발급 대기·진행 중·수익 출금 처리 중 포함)
5. PAYOUT_PENDING          처리 대기 중인 펀디드 수익 출금 신청
6. DEPOSIT_PENDING / WITHDRAWAL_PENDING  처리 대기 중인 입금·출금 신청 (USDT·원화)
7. BALANCE_OVER_LIMIT      지갑 잔액이 포기 가능 한도($50)보다 큼
   잔액이 0보다 크고 $50 이하면 막지 않고 '잔액 포기 동의'를 받는다 (forfeit_required).
8. NEGATIVE_BALANCE        지갑 잔액이 마이너스 (환수된 IB 커미션 등)
9. REWARD_PENDING          승인 대기 중인 리워드 (본인이 받을 추천인 리워드·트레이딩 보너스)

막지 않고 안내만 하는 것 (warnings): 하위 회원이 있는 추천인(HAS_REFERRALS)·수당 조직(HAS_DOWNLINE), IB 파트너(IS_IB).
"""

import uuid
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.errors import AppError
from app.models import (
    DepositRequest,
    IbProfile,
    MemberRelation,
    PayoutRequest,
    RewardRecord,
    TradingAccount,
    TradingBonusRecord,
    User,
    WithdrawalRequest,
)
from app.schemas.auth import VerificationPurpose
from app.security import verify_password
from app.services import hedge_check, member_relations, signup, two_factor
from app.services.wallet import (
    USER_WALLET,
    Line,
    _change_balance,
    _post_journal,
    get_wallet,
)

# 이 금액 이하의 잔액은 '잔액 포기'에 동의하면 탈퇴할 수 있다 (USDT).
FORFEIT_LIMIT = Decimal(50)
FORFEIT_REVENUE = "REVENUE:FORFEITED_BALANCE"

_IN_PROGRESS = ("PENDING", "ACTIVE", "IN_PROGRESS")
_FUNDED_OPEN = ("PENDING", "ACTIVE", "IN_PROGRESS", "PENDING_PAYOUT")
_PAYOUT_OPEN = ("REQUESTED", "APPROVED", "FAILED")

# 본인 확인 방법: 2FA를 켰으면 OTP, 아니면 비밀번호, 비밀번호가 없으면(Google 가입) 이메일 인증코드
VERIFY_2FA, VERIFY_PASSWORD, VERIFY_EMAIL_CODE = "2FA", "PASSWORD", "EMAIL_CODE"


def _live_accounts():
    """발급 실패·취소로 없어진 계좌는 뺀다."""
    return (TradingAccount.provision_status != "FAILED", TradingAccount.status != "CANCELLED")


async def _count(session: AsyncSession, stmt) -> int:
    return int(await session.scalar(stmt) or 0)


async def check(session: AsyncSession, user: User) -> dict:
    """탈퇴할 수 있는지와 막는 이유·안내를 돌려준다."""
    uid = user.id
    blockers: list[dict] = []

    def add(code: str, count: int, **extra) -> None:
        if count:
            blockers.append({"code": code, "count": count, **extra})

    count_accounts = select(func.count()).select_from(TradingAccount)
    add(
        "CHALLENGE_IN_PROGRESS",
        await _count(
            session,
            count_accounts.where(
                TradingAccount.user_id == uid, TradingAccount.tier == "CHALLENGE",
                TradingAccount.status.in_(_IN_PROGRESS), *_live_accounts(),
            ),
        ),
    )

    closed_ids = list(
        (
            await session.scalars(
                select(TradingAccount.id).where(
                    TradingAccount.user_id == uid, TradingAccount.tier == "CHALLENGE", TradingAccount.status == "CLOSED"
                )
            )
        ).all()
    )
    add("CHALLENGE_RESULT_PENDING", len(await hedge_check.held_accounts(session, closed_ids)))

    funded = TradingAccount.__table__.alias("funded")
    add(
        "FUNDED_ISSUE_PENDING",
        await _count(
            session,
            count_accounts.where(
                TradingAccount.user_id == uid,
                TradingAccount.tier == "CHALLENGE",
                TradingAccount.status == "PASSED",
                ~select(funded.c.id)
                .where(funded.c.source_account_id == TradingAccount.id, funded.c.provision_status != "FAILED")
                .exists(),
            ),
        ),
    )
    add(
        "FUNDED_ACTIVE",
        await _count(
            session,
            count_accounts.where(
                TradingAccount.user_id == uid, TradingAccount.tier == "FUNDED",
                TradingAccount.status.in_(_FUNDED_OPEN), *_live_accounts(),
            ),
        ),
    )
    add(
        "PAYOUT_PENDING",
        await _count(
            session,
            select(func.count()).select_from(PayoutRequest).where(
                PayoutRequest.user_id == uid, PayoutRequest.status.in_(_PAYOUT_OPEN)
            ),
        ),
    )
    add(
        "DEPOSIT_PENDING",
        await _count(
            session,
            select(func.count()).select_from(DepositRequest).where(
                DepositRequest.user_id == uid, DepositRequest.status == "PENDING"
            ),
        ),
    )
    add(
        "WITHDRAWAL_PENDING",
        await _count(
            session,
            select(func.count()).select_from(WithdrawalRequest).where(
                WithdrawalRequest.user_id == uid, WithdrawalRequest.status == "REQUESTED"
            ),
        ),
    )

    wallet = await get_wallet(session, uid)
    balance = Decimal(wallet.balance_usdt or 0)
    if balance < 0:
        add("NEGATIVE_BALANCE", 1, amount=float(balance))
    elif balance > FORFEIT_LIMIT:
        add("BALANCE_OVER_LIMIT", 1, amount=float(balance), limit=float(FORFEIT_LIMIT))

    rewards = await _count(
        session,
        select(func.count()).select_from(RewardRecord).where(RewardRecord.user_id == uid, RewardRecord.status == "PENDING"),
    ) + await _count(
        session,
        select(func.count()).select_from(TradingBonusRecord).where(
            TradingBonusRecord.user_id == uid, TradingBonusRecord.status == "PENDING"
        ),
    )
    add("REWARD_PENDING", rewards)

    warnings: list[dict] = []
    referrals = await member_relations.count_sponsored(session, uid) or 0
    if referrals:
        warnings.append({"code": "HAS_REFERRALS", "count": referrals})
    downline = await _count(
        session, select(func.count()).select_from(MemberRelation).where(MemberRelation.placement_parent_id == uid)
    )
    if downline:
        warnings.append({"code": "HAS_DOWNLINE", "count": downline})
    if await session.scalar(select(IbProfile.user_id).where(IbProfile.user_id == uid)):
        warnings.append({"code": "IS_IB", "count": 1})

    return {
        "can_withdraw": not blockers,
        "blockers": blockers,
        "warnings": warnings,
        "balance": float(balance),
        "forfeit_limit": float(FORFEIT_LIMIT),
        # 잔액이 0보다 크고 한도 이하면 '잔액 포기 동의'가 있어야 탈퇴할 수 있다.
        "forfeit_required": Decimal(0) < balance <= FORFEIT_LIMIT,
        "verify_method": verify_method(user),
    }


def verify_method(user: User) -> str:
    if user.is_2fa_enabled:
        return VERIFY_2FA
    if user.password_hash:
        return VERIFY_PASSWORD
    return VERIFY_EMAIL_CODE


async def send_code(session: AsyncSession, sender, user: User, locale: str) -> int:
    """비밀번호가 없는 계정(Google 가입·2FA 꺼짐)의 탈퇴 확인 코드를 본인 이메일로 보낸다."""
    if verify_method(user) != VERIFY_EMAIL_CODE:
        raise AppError(400, "withdraw_code_not_needed", "이메일 인증코드가 필요하지 않은 계정입니다.")
    return await signup._issue_code(
        session, sender, user.email, VerificationPurpose.ACCOUNT_WITHDRAW, locale, subject_key=signup.user_subject(user)
    )


async def verify_identity(session: AsyncSession, user: User, *, password: str | None, code: str | None) -> None:
    """탈퇴 전 본인 확인. 2FA를 켰으면 OTP(또는 백업 코드), 아니면 비밀번호, 비밀번호가 없으면 이메일 코드."""
    method = verify_method(user)
    if method == VERIFY_2FA:
        if not (code or "").strip():
            raise AppError(400, "totp_required", "2FA(OTP) 코드가 필요합니다.")
        await two_factor.verify_code(session, user, code.strip())
    elif method == VERIFY_PASSWORD:
        if not password or not verify_password(password, user.password_hash or ""):
            raise AppError(400, "invalid_password", "비밀번호가 올바르지 않습니다.")
    else:
        if not (code or "").strip():
            raise AppError(400, "verification_code_required", "이메일 인증코드가 필요합니다.")
        verification = await signup._latest_verification(
            session, user.email, VerificationPurpose.ACCOUNT_WITHDRAW, signup.user_subject(user)
        )
        await signup.consume_code(session, verification, code.strip())


def ensure_allowed(result: dict, *, forfeit_balance: bool) -> None:
    if result["blockers"]:
        raise AppError(
            409, "withdraw_blocked", "탈퇴할 수 없는 사유가 있습니다.", data={"blockers": result["blockers"]}
        )
    if result["forfeit_required"] and not forfeit_balance:
        raise AppError(
            400, "balance_forfeit_required", "남은 잔액 포기에 동의해야 탈퇴할 수 있습니다.",
            data={"balance": result["balance"], "forfeit_limit": result["forfeit_limit"]},
        )


async def forfeit_balance(session: AsyncSession, user: User, actor_id: uuid.UUID | None) -> Decimal:
    """남은 잔액(양수)을 회사 수익(REVENUE:FORFEITED_BALANCE)으로 옮긴다. 옮긴 금액을 돌려준다."""
    wallet = await get_wallet(session, user.id, lock=True)
    amount = Decimal(wallet.balance_usdt or 0)
    if amount <= 0:
        return Decimal(0)
    description = "회원 탈퇴 잔액 포기"
    journal = await _post_journal(
        session,
        entry_type="BALANCE_FORFEIT",
        description=f"{description} — {amount} USDT",
        lines=[Line(USER_WALLET, debit=amount, user_id=user.id), Line(FORFEIT_REVENUE, credit=amount)],
        reference_type="user_withdrawal",
        reference_id=str(user.id),
        created_by=actor_id,
    )
    await _change_balance(
        session, wallet, tx_type="BALANCE_FORFEIT", direction="OUT", amount=amount, description=description,
        journal=journal, reference_type="user_withdrawal", reference_id=str(user.id),
    )
    return amount
