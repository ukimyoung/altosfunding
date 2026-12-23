"""대회 시작 전 챌린지 주문 취소 (백오피스 재무/정산 > 전체구매/결제이력, 2026-12-23 사용자 결정).

대회 시작 전이고 발급이 끝난 거래 전 계좌만, 계좌 단위로 골라 취소한다. 시작 전 계좌는 MT4에서 읽기 전용이라
거래가 있을 수 없으므로 MT4를 부르지 않는다 (취소 뒤에도 읽기 전용으로 남고, 대회가 시작돼도 풀리지 않는다).

한 트랜잭션에서 하는 일
- 계좌별 결제 몫을 회원 지갑으로 환불: 차) REVENUE:CHALLENGE_SALES / 대) LIABILITY:USER_WALLET
- IB 커미션·쿠폰 파트너 커미션 회수 (발급 실패 환불과 같은 규칙: 모자라면 마이너스 잔고)
- 추천인 리워드: 취소 뒤 발급 완료된 다른 주문이 없으면 지급 전은 반려, 지급됐으면 지갑에서 회수 후 반려.
  피추천인 연결을 풀어, 나중에 실제로 첫 구매를 하면 리워드가 다시 생긴다.
- 계좌 CANCELLED + 상태 이력(ORDER_CANCEL), 주문 수량·금액, 대회 참가 인원, 취소 메일 작업

잠금 순서: 대회 → 주문 → 계좌 → 추천인 리워드 → 쿠폰 → 지갑(user_id 순).
"""

import logging
import uuid
from collections.abc import Sequence
from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.errors import AppError
from app.models import (
    Challenge,
    ChallengeOrder,
    Coupon,
    CouponUsage,
    IbCommissionBatch,
    IbCommissionLine,
    JournalEntry,
    RewardRecord,
    TradingAccount,
    TradingAccountStatusHistory,
    User,
    Wallet,
    WalletTransaction,
)
from app.services import challenge_order as orders
from app.services import coupon as coupons
from app.services import ib_commission, jobs, reward_admin
from app.services.wallet import INTEGRATED, USER_WALLET, Line, _change_balance, _post_journal, as_float, get_wallet

logger = logging.getLogger(__name__)

ACTION = "ORDER_CANCEL"
CANCELLED = "CANCELLED"
REWARD_REJECTED, REWARD_CLAWED_BACK = "REJECTED", "CLAWED_BACK"
KIND_OF_TX = {
    "CHALLENGE_REFUND": "REFUND",
    "IB_COMMISSION_CLAWBACK": "IB_COMMISSION",
    "COUPON_COMMISSION_CLAWBACK": "COUPON_COMMISSION",
    "REFERRAL_REWARD_CLAWBACK": "REFERRAL_REWARD",
}


# ── 취소할 수 있는지 ────────────────────────────────────────


def order_block(order: ChallengeOrder, challenge: Challenge | None, now: datetime) -> AppError | None:
    """주문 전체를 취소할 수 없는 이유. 취소할 수 있으면 None."""
    if order.status == orders.PENDING:
        return AppError(409, "order_provisioning", "아직 계좌를 발급하는 중입니다. 발급이 끝난 뒤 다시 시도해 주세요.")
    if order.status != orders.COMPLETED:
        return AppError(409, "order_not_cancellable", "이미 취소·환불됐거나 결제가 끝나지 않은 주문입니다.")
    if challenge is None or challenge.status != "PENDING" or challenge.start_at <= now:
        return AppError(409, "challenge_already_started", "대회가 이미 시작됐거나 끝난 주문은 취소할 수 없습니다.")
    return None


def account_block(account: TradingAccount) -> AppError | None:
    """대회 시작 전 주문에서 이 계좌를 취소할 수 없는 이유."""
    if account.provision_status != orders.DONE or account.status == CANCELLED:
        return AppError(409, "account_already_refunded", "이미 취소·환불된 계좌가 있습니다. 새로고침 후 다시 확인해 주세요.")
    if account.status != "PENDING" or not account.is_read_only:
        return AppError(
            409, "account_not_cancellable",
            f"취소할 수 없는 상태의 계좌입니다 (MT4 {account.mt4_login}, {account.status}). 계좌 관리에서 상태를 먼저 확인해 주세요.",
        )
    return None


async def cancel_history(session: AsyncSession, account_ids: list[uuid.UUID]) -> dict[uuid.UUID, dict]:
    """계좌 id → 취소 시각·사유·처리자."""
    if not account_ids:
        return {}
    h = TradingAccountStatusHistory
    rows = await session.execute(
        select(h, User).outerjoin(User, User.id == h.changed_by).where(h.account_id.in_(account_ids), h.action == ACTION)
    )
    return {
        row.account_id: {"cancelled_at": row.created_at, "reason": row.reason, "admin_name": _name(admin)}
        for row, admin in rows.tuples()
    }


def _name(user: User | None) -> str | None:
    if user is None:
        return None
    return " ".join(p for p in (user.first_name, user.last_name) if p and p.strip()) or None


# ── 처리 ────────────────────────────────────────────────────


async def preview(session: AsyncSession, admin: User, order_id: str, account_ids: Sequence[uuid.UUID]) -> dict:
    """실제 취소를 해 보고 되돌린다 (화면에 보인 금액과 실제 처리 금액이 달라지지 않게)."""
    try:
        return await _apply(session, admin, order_id, account_ids, "preview")
    finally:
        await session.rollback()


async def cancel(
    session: AsyncSession, admin: User, order_id: str, account_ids: Sequence[uuid.UUID], reason: str
) -> dict:
    reason = (reason or "").strip()
    if not reason:
        raise AppError(422, "reason_required", "취소 사유를 입력해 주세요.")
    result = await _apply(session, admin, order_id, account_ids, reason)
    await session.commit()
    logger.info("챌린지 주문 취소: order=%s quantity=%s refund=%s", order_id, result["quantity"], result["refund_amount"])
    return result


async def _apply(
    session: AsyncSession, admin: User, order_id: str, account_ids: Sequence[uuid.UUID], reason: str
) -> dict:
    now = datetime.now(UTC)
    admin_id = admin.id
    challenge_id = await session.scalar(select(ChallengeOrder.challenge_id).where(ChallengeOrder.id == order_id))
    if challenge_id is None:
        raise AppError(404, "order_not_found", "주문을 찾을 수 없습니다.")
    # 대회 시작 처리(대회 행 FOR UPDATE)와 겹치지 않게 대회를 먼저 잠근다.
    challenge = await session.get(Challenge, challenge_id, with_for_update=True, populate_existing=True)
    order = await session.get(ChallengeOrder, order_id, with_for_update=True, populate_existing=True)
    if blocked := order_block(order, challenge, now):
        raise blocked
    wanted = set(account_ids)
    accounts = list(
        await session.scalars(
            select(TradingAccount)
            .where(TradingAccount.order_id == order_id, TradingAccount.id.in_(wanted))
            .order_by(TradingAccount.id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
    )
    if not accounts or len(accounts) != len(wanted):
        raise AppError(404, "account_not_found", "이 주문에 없는 계좌가 있습니다.")
    for account in accounts:
        if blocked := account_block(account):
            raise blocked

    reward = await _lock_reward(session, order)
    usage = await _lock_coupon(session, order)
    wallet_ids = await _lock_wallets(session, order, usage, reward)
    last_tx = await session.scalar(
        select(func.coalesce(func.max(WalletTransaction.id), 0)).where(WalletTransaction.wallet_id.in_(wallet_ids))
    )

    refund = Decimal(0)
    for account in accounts:
        await _refund_account(session, order, account, usage, admin_id)
        refund += account.unit_price
        session.add(
            TradingAccountStatusHistory(
                account_id=account.id, action=ACTION, from_status=account.status, to_status=CANCELLED,
                reason=reason, changed_by=admin_id,
            )
        )
        account.status = CANCELLED
    if order.issued_quantity <= 0:
        order.status = orders.REFUNDED
    challenge.current_participants = max(challenge.current_participants - len(accounts), 0)
    await session.flush()

    reward_action = await _revert_reward(session, order, reward, admin_id, now)
    await jobs.enqueue(
        session, orders.ORDER_CANCELLED_MAIL_JOB,
        {
            "order_id": order.id, "quantity": len(accounts), "amount": str(refund),
            "mt4_logins": sorted(a.mt4_login for a in accounts if a.mt4_login is not None),
        },
        dedupe_key=f"mail:order_cancelled:{order.id}:{accounts[0].id}", ref_type="challenge_order", ref_id=order.id,
    )
    await session.flush()
    return {
        "order_id": order.id,
        "status": order.status,
        "quantity": len(accounts),
        "refund_amount": as_float(refund),
        "wallets": await _wallet_changes(session, wallet_ids, last_tx or 0),
        "referral_reward": reward_action,
    }


async def _lock_reward(session: AsyncSession, order: ChallengeOrder) -> RewardRecord | None:
    return await session.scalar(
        select(RewardRecord)
        .where(RewardRecord.type == reward_admin.REFERRAL_BONUS, RewardRecord.source_user_id == order.user_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )


async def _lock_coupon(session: AsyncSession, order: ChallengeOrder) -> CouponUsage | None:
    if not order.coupon_code:
        return None
    usage = await session.scalar(select(CouponUsage).where(CouponUsage.order_id == order.id).with_for_update())
    if usage is not None:
        await session.get(Coupon, usage.coupon_id, with_for_update=True)
    return usage


async def _lock_wallets(
    session: AsyncSession, order: ChallengeOrder, usage: CouponUsage | None, reward: RewardRecord | None
) -> list[int]:
    """잔고가 바뀔 수 있는 회원의 지갑을 결제와 같은 순서(user_id)로 한 번에 잠근다."""
    user_ids = {order.user_id}
    user_ids.update(
        await session.scalars(
            select(IbCommissionLine.member_id)
            .join(IbCommissionBatch, IbCommissionBatch.id == IbCommissionLine.batch_id)
            .where(IbCommissionBatch.order_id == order.id, IbCommissionLine.amount > 0)
        )
    )
    if usage is not None and usage.commission_amount > 0:
        user_ids.add(usage.partner_id)
    if reward is not None and reward.status == reward_admin.APPROVED:
        user_ids.add(reward.user_id)
    await ib_commission.lock_wallets(session, list(user_ids))
    return list(
        await session.scalars(select(Wallet.id).where(Wallet.user_id.in_(user_ids), Wallet.wallet_type == INTEGRATED))
    )


async def _refund_account(
    session: AsyncSession, order: ChallengeOrder, account: TradingAccount, usage: CouponUsage | None, admin_id: uuid.UUID
) -> None:
    if account.unit_price > 0:
        journal = await _post_journal(
            session,
            entry_type="CHALLENGE_REFUND",
            description=f"챌린지 주문 취소 환불 — MT4 {account.mt4_login} ({account.unit_price} USDT)",
            lines=[
                Line(orders.CHALLENGE_SALES, debit=account.unit_price),
                Line(USER_WALLET, credit=account.unit_price, user_id=order.user_id),
            ],
            reference_type="challenge_order",
            reference_id=order.id,
            created_by=admin_id,
            reversed_entry_id=order.journal_entry_id,
        )
        wallet = await get_wallet(session, order.user_id, lock=True)
        tx = await _change_balance(
            session, wallet, tx_type="CHALLENGE_REFUND", direction="IN", amount=account.unit_price,
            description=f"챌린지 주문 취소 환불 (주문 {order.id})", journal=journal,
            reference_type="challenge_order", reference_id=order.id,
        )
        account.refund_wallet_tx_id = tx.id
        await ib_commission.refund(session, order, account.unit_price, f"trading_account:{account.id}")
    order.issued_quantity -= 1
    order.refunded_quantity += 1
    order.refunded_amount += account.unit_price
    if usage is not None:
        await coupons.refund(session, usage, order, account)


async def _revert_reward(
    session: AsyncSession, order: ChallengeOrder, reward: RewardRecord | None, admin_id: uuid.UUID, now: datetime
) -> str | None:
    if reward is None or reward.status not in (reward_admin.PENDING, reward_admin.APPROVED):
        return None
    other = await session.scalar(
        select(ChallengeOrder.id)
        .where(ChallengeOrder.user_id == order.user_id, ChallengeOrder.status == orders.COMPLETED)
        .limit(1)
    )
    if other is not None:
        return None
    action = REWARD_REJECTED
    if reward.status == reward_admin.APPROVED:
        action = REWARD_CLAWED_BACK
        paid = await session.get(WalletTransaction, reward.wallet_tx_id) if reward.wallet_tx_id else None
        original: JournalEntry | None = await session.get(JournalEntry, paid.journal_entry_id) if paid else None
        journal = await _post_journal(
            session,
            entry_type="REFERRAL_REWARD_CLAWBACK",
            description=f"추천인 리워드 회수 (#{reward.id}) — 주문 {order.id} 취소 ({reward.amount} USDT)",
            lines=[
                Line(USER_WALLET, debit=reward.amount, user_id=reward.user_id),
                Line(reward_admin.REFERRAL_EXPENSE, credit=reward.amount),
            ],
            reference_type="reward_record",
            reference_id=reward.id,
            created_by=admin_id,
            reversed_entry_id=original.id if original else None,
        )
        wallet = await get_wallet(session, reward.user_id, lock=True)
        await _change_balance(
            session, wallet, tx_type="REFERRAL_REWARD_CLAWBACK", direction="OUT", amount=reward.amount,
            description=f"추천인 리워드 회수 (#{reward.id})", journal=journal,
            reference_type="reward_record", reference_id=reward.id, allow_negative=True,
        )
    reward.status = reward_admin.REJECTED
    reward.rejected_at, reward.rejected_by = now, admin_id
    reward.rejection_reason = "피추천인의 첫 구매 주문 취소"
    reward.source_user_id = None  # 피추천인 1명당 1건 제한을 풀어 다음 첫 구매 때 다시 만들 수 있게 한다
    await session.flush()
    return action


async def _wallet_changes(session: AsyncSession, wallet_ids: list[int], after_tx: int) -> list[dict]:
    """이번 처리로 생긴 지갑 이력을 회원·종류별로 합친다. 지갑을 잠근 상태라 다른 거래는 섞이지 않는다."""
    rows = await session.execute(
        select(User, WalletTransaction.tx_type, func.sum(WalletTransaction.amount), Wallet.balance_usdt)
        .join(Wallet, Wallet.id == WalletTransaction.wallet_id)
        .join(User, User.id == Wallet.user_id)
        .where(WalletTransaction.wallet_id.in_(wallet_ids), WalletTransaction.id > after_tx)
        .group_by(User.id, WalletTransaction.tx_type, Wallet.balance_usdt)
        .order_by(func.min(WalletTransaction.id))
    )
    return [
        {"uid": user.uid, "name": _name(user), "kind": KIND_OF_TX[tx_type], "amount": as_float(amount),
         "balance_after": as_float(balance)}
        for user, tx_type, amount, balance in rows.tuples()
    ]
