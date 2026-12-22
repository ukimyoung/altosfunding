"""할인 쿠폰 (백오피스 쿠폰 관리, 웹 챌린지 결제 창의 할인 코드).

규칙·분개는 supabase/migrations/20261222150000_core_coupons.sql 머리말 참고.

결제(challenge_order.purchase)와 같은 트랜잭션에서 쓴다. 커밋은 부른 쪽이 한다.

    quote = await coupon.reserve(session, user, product, quantity, code, now)  # 쿠폰 행을 잠그고 검사·할인 계산
    ... 주문 생성·지갑 차감 ...
    await coupon.apply(session, quote, order)                                  # 사용 기록·횟수·파트너 커미션 적립

환불(challenge_order.refund_account)
    usage = await coupon.lock_for_refund(session, order)     # 쿠폰 → 지갑 순서로 잠근다 (결제와 같은 순서라 교착되지 않음)
    await coupon.refund(session, usage, order, account)      # 커미션 회수, 전액 환불이면 사용 횟수 되돌림
"""

import logging
import math
import re
import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from sqlalchemy import and_, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.errors import AppError
from app.models import (
    Challenge,
    ChallengeOrder,
    Coupon,
    CouponUsage,
    IbCommissionBatch,
    IbCommissionLine,
    Product,
    TradingAccount,
    User,
)
from app.services import ib_commission
from app.services.affiliate import _like
from app.services.wallet import (
    CENT,
    KST,
    USER_WALLET,
    Line,
    _change_balance,
    _post_journal,
    as_float,
    get_wallet,
)

logger = logging.getLogger(__name__)

COUPON_COMMISSION = "EXPENSE:COUPON_COMMISSION"
COMPANY, PARTNER = "COMPANY", "PARTNER"
TIERS = ("STARTER", "PROFESSIONAL", "ELITE", "PRIME")
USED, REFUNDED = "USED", "REFUNDED"
# 화면 표시 상태
ACTIVE, INACTIVE, EXPIRED, EXHAUSTED = "ACTIVE", "INACTIVE", "EXPIRED", "EXHAUSTED"
STATUSES = (ACTIVE, INACTIVE, EXPIRED, EXHAUSTED)

_CODE = re.compile(r"[A-Z0-9_-]{3,30}")
_RATE_STEP = Decimal("0.0001")


def today_kst(now: datetime | None = None) -> date:
    return (now or datetime.now(UTC)).astimezone(KST).date()


def normalize_code(code: str | None) -> str:
    return (code or "").strip().upper()


def tier_of(product_name: str | None) -> str | None:
    """상품명에서 쿠폰 적용 대상 등급을 찾는다 (Challenge Starter → STARTER). 상품명은 백오피스에서 자유롭게 적는다."""
    for word in re.findall(r"[a-z]+", (product_name or "").lower()):
        if word == "pro":
            return "PROFESSIONAL"
        if word.upper() in TIERS:
            return word.upper()
    return None


def status_of(coupon: Coupon, today: date | None = None) -> str:
    if not coupon.is_active:
        return INACTIVE
    if coupon.valid_until < (today or today_kst()):
        return EXPIRED
    if coupon.used_count >= coupon.max_uses:
        return EXHAUSTED
    return ACTIVE


def _status_cond(status: str, today: date):
    """status_of와 같은 기준의 SQL 조건."""
    expired = Coupon.valid_until < today
    exhausted = Coupon.used_count >= Coupon.max_uses
    return {
        INACTIVE: Coupon.is_active.is_(False),
        EXPIRED: and_(Coupon.is_active, expired),
        EXHAUSTED: and_(Coupon.is_active, ~expired, exhausted),
        ACTIVE: and_(Coupon.is_active, ~expired, ~exhausted),
    }[status]


# ── 결제: 검사·할인 계산 ────────────────────────────────────


@dataclass
class Quote:
    coupon: Coupon
    original: Decimal  # 쿠폰 적용 전 금액 (상품 할인가 × 수량)
    discount: Decimal
    # 결제 순간의 담당 파트너. 회사 발행이거나 파트너가 정상 회원이 아니면 None (할인만 적용).
    partner_id: uuid.UUID | None = None
    commission: Decimal = Decimal(0)

    @property
    def final(self) -> Decimal:
        return self.original - self.discount


async def _check_usable(session: AsyncSession, coupon: Coupon | None, user: User, product: Product, today: date) -> Coupon:
    if coupon is None:
        raise AppError(404, "coupon_not_found", "유효하지 않은 할인코드입니다.")
    if not coupon.is_active:
        raise AppError(400, "coupon_inactive", "사용할 수 없는 할인코드입니다.")
    if today < coupon.valid_from:
        raise AppError(400, "coupon_not_started", "아직 사용 기간이 아닌 할인코드입니다.")
    if today > coupon.valid_until:
        raise AppError(400, "coupon_expired", "사용 기간이 지난 할인코드입니다.")
    if coupon.used_count >= coupon.max_uses:
        raise AppError(400, "coupon_exhausted", "사용 가능 횟수를 모두 채운 할인코드입니다.")
    if coupon.applicable_tiers and tier_of(product.name) not in coupon.applicable_tiers:
        raise AppError(400, "coupon_not_applicable", "이 상품에는 사용할 수 없는 할인코드입니다.")
    used = await session.scalar(
        select(CouponUsage.id).where(
            CouponUsage.coupon_id == coupon.id, CouponUsage.user_id == user.id, CouponUsage.status == USED
        )
    )
    if used:
        raise AppError(400, "coupon_already_used", "이미 사용한 할인코드입니다. (1인당 1회)")
    return coupon


def _discount(coupon: Coupon, original: Decimal) -> Decimal:
    discount = (original * coupon.discount_rate).quantize(CENT, ROUND_HALF_UP)
    if discount <= 0:
        raise AppError(400, "coupon_not_applicable", "이 상품에는 사용할 수 없는 할인코드입니다.")
    return discount


async def reserve(
    session: AsyncSession, user: User, product: Product, original: Decimal, code: str, now: datetime
) -> Quote:
    """쿠폰 행을 잠그고 검사한 뒤 할인·커미션을 계산한다. 동시에 결제해도 총 사용 횟수를 넘지 않는다."""
    row = await session.scalar(
        select(Coupon).where(Coupon.code == normalize_code(code)).with_for_update().execution_options(populate_existing=True)
    )
    coupon = await _check_usable(session, row, user, product, today_kst(now))
    quote = Quote(coupon=coupon, original=original, discount=_discount(coupon, original))
    if coupon.partner_id is not None:
        partner = await session.get(User, coupon.partner_id)
        if partner is not None and partner.status == "ACTIVE":
            quote.partner_id = partner.id
            quote.commission = (quote.final * coupon.commission_rate).quantize(CENT, ROUND_HALF_UP)
    return quote


async def preview(session: AsyncSession, user: User, challenge_id: str, quantity: int, code: str) -> dict:
    """결제 창의 할인코드 확인. 저장하지 않는다 (결제할 때 다시 검사한다)."""
    from app.services.challenge_order import unit_price_of  # 순환 import 방지

    challenge = await session.get(Challenge, challenge_id)
    product = await session.get(Product, challenge.product_id) if challenge else None
    if product is None:
        raise AppError(404, "challenge_not_found", "challenge not found")
    row = await session.scalar(select(Coupon).where(Coupon.code == normalize_code(code)))
    coupon = await _check_usable(session, row, user, product, today_kst())
    unit = unit_price_of(product)
    original = unit * quantity
    discount = _discount(coupon, original)
    return {
        "valid": True,
        "coupon_code": coupon.code,
        "discount_rate": float(coupon.discount_rate),
        "unit_price": as_float(unit),
        "quantity": quantity,
        "total_price": as_float(original),
        "discount_amount": as_float(discount),
        "final_amount": as_float(original - discount),
    }


def split_amount(total: Decimal, quantity: int) -> list[Decimal]:
    """결제 금액을 계좌 수만큼 나눈다. 센트 나머지는 앞 계좌부터 0.01씩 더해 합계가 정확히 total이 된다."""
    cents = int(total / CENT)
    base, extra = divmod(cents, quantity)
    return [(base + (1 if i < extra else 0)) * CENT for i in range(quantity)]


async def apply(session: AsyncSession, quote: Quote, order: ChallengeOrder) -> CouponUsage:
    """사용 기록을 남기고 담당 파트너에게 커미션을 적립한다. 지갑은 부른 쪽이 정해진 순서로 먼저 잠근다."""
    coupon = quote.coupon
    usage = CouponUsage(
        coupon_id=coupon.id,
        user_id=order.user_id,
        order_id=order.id,
        original_amount=quote.original,
        discount_rate=coupon.discount_rate,
        discount_amount=quote.discount,
        final_amount=quote.final,
        partner_id=quote.partner_id,
        commission_rate=coupon.commission_rate if quote.partner_id else Decimal(0),
        commission_amount=quote.commission,
        status=USED,
    )
    coupon.used_count += 1
    if quote.commission > 0:
        journal = await _post_journal(
            session,
            entry_type="COUPON_COMMISSION",
            description=f"쿠폰 파트너 커미션 적립 — {coupon.code}, 주문 {order.id} ({quote.commission} USDT)",
            lines=[
                Line(COUPON_COMMISSION, debit=quote.commission),
                Line(USER_WALLET, credit=quote.commission, user_id=quote.partner_id),
            ],
            reference_type="challenge_order",
            reference_id=order.id,
        )
        wallet = await get_wallet(session, quote.partner_id, lock=True)
        tx = await _change_balance(
            session, wallet, tx_type="COUPON_COMMISSION", direction="IN", amount=quote.commission,
            description=f"쿠폰 파트너 커미션 ({coupon.code}, 주문 {order.id})", journal=journal,
            reference_type="challenge_order", reference_id=order.id,
        )
        usage.wallet_tx_id, usage.journal_entry_id = tx.id, journal.id
    session.add(usage)
    await session.flush()
    logger.info(
        "쿠폰 사용: coupon=%s order=%s discount=%s final=%s commission=%s",
        coupon.code, order.id, quote.discount, quote.final, quote.commission,
    )
    return usage


# ── 환불 ────────────────────────────────────────────────────


async def lock_for_refund(session: AsyncSession, order: ChallengeOrder) -> CouponUsage | None:
    """쿠폰을 쓴 주문이면 결제와 같은 순서(쿠폰 → 지갑 user_id 순)로 미리 잠근다. 주문 행은 이미 잠근 상태여야 한다."""
    if not order.coupon_code:
        return None
    usage = await session.scalar(select(CouponUsage).where(CouponUsage.order_id == order.id).with_for_update())
    if usage is None:
        return None
    await session.get(Coupon, usage.coupon_id, with_for_update=True)
    ib_payees = await session.scalars(
        select(IbCommissionLine.member_id)
        .join(IbCommissionBatch, IbCommissionBatch.id == IbCommissionLine.batch_id)
        .where(IbCommissionBatch.order_id == order.id, IbCommissionLine.amount > 0)
    )
    partner = [usage.partner_id] if usage.commission_amount > 0 else []
    await ib_commission.lock_wallets(session, [order.user_id, *ib_payees, *partner])
    return usage


async def refund(session: AsyncSession, usage: CouponUsage, order: ChallengeOrder, account: TradingAccount) -> None:
    """계좌 1개 환불분만큼 파트너 커미션을 회수한다. order.refunded_quantity를 올린 뒤 부른다.

    누적 환불 비율로 목표 회수액을 정해 그 차이만 빼므로, 나눠서 환불돼도 전액 환불이면 정확히 전액 회수된다.
    계좌 하나가 두 번 환불되지 않는 것은 refund_account가 provision_status로 막는다.
    """
    full = order.refunded_quantity >= order.quantity
    usage.refunded_amount += account.unit_price
    usage.refunded_discount_amount += order.unit_price - account.unit_price
    target = (
        usage.commission_amount
        if full or usage.final_amount <= 0
        else (usage.commission_amount * usage.refunded_amount / usage.final_amount).quantize(CENT, ROUND_HALF_UP)
    )
    take = min(target, usage.commission_amount) - usage.clawed_back_amount
    if take > 0:
        journal = await _post_journal(
            session,
            entry_type="COUPON_COMMISSION_CLAWBACK",
            description=f"쿠폰 파트너 커미션 회수 — 주문 {order.id} 환불 {account.unit_price} USDT ({take} USDT)",
            lines=[
                Line(USER_WALLET, debit=take, user_id=usage.partner_id),
                Line(COUPON_COMMISSION, credit=take),
            ],
            reference_type="challenge_order",
            reference_id=order.id,
            reversed_entry_id=usage.journal_entry_id,
        )
        wallet = await get_wallet(session, usage.partner_id, lock=True)
        await _change_balance(
            session, wallet, tx_type="COUPON_COMMISSION_CLAWBACK", direction="OUT", amount=take,
            description=f"쿠폰 파트너 커미션 회수 (주문 {order.id} 환불)", journal=journal,
            reference_type="challenge_order", reference_id=order.id, allow_negative=True,
        )
        usage.clawed_back_amount += take
    if full:
        usage.status, usage.refunded_at = REFUNDED, datetime.now(UTC)
        coupon = await session.get(Coupon, usage.coupon_id, with_for_update=True)
        coupon.used_count = max(coupon.used_count - 1, 0)
    await session.flush()


# ── 관리자: 발행·수정·삭제 ──────────────────────────────────


def _rate(value: object, label: str) -> Decimal:
    try:
        rate = Decimal(str(value))
    except (InvalidOperation, ValueError) as exc:
        raise AppError(422, "invalid_rate", f"{label}이 올바르지 않습니다.") from exc
    if not rate.is_finite() or not 0 < rate <= 1:
        raise AppError(422, "invalid_rate", f"{label}은 0%보다 크고 100% 이하여야 합니다.")
    if rate != rate.quantize(_RATE_STEP):
        raise AppError(422, "invalid_rate", f"{label}은 소수점 둘째 자리(%)까지 입력할 수 있습니다.")
    return rate


def _tiers(values: list[str]) -> list[str]:
    wanted = {str(v).strip().upper() for v in values}
    if wanted - set(TIERS):
        raise AppError(422, "invalid_tier", "적용 대상은 Starter·Professional·Elite·Prime 중에서 골라 주세요.")
    # 네 등급을 모두 고르면 전체 상품과 같다
    return [] if len(wanted) == len(TIERS) else [t for t in TIERS if t in wanted]


async def _partner(session: AsyncSession, partner_id: uuid.UUID | None) -> User:
    if partner_id is None:
        raise AppError(422, "partner_required", "담당 파트너를 지정해 주세요.")
    partner = await session.get(User, partner_id)
    if partner is None or partner.status == "WITHDRAWN":
        raise AppError(404, "partner_not_found", "담당 파트너로 지정할 회원을 찾을 수 없습니다.")
    return partner


async def _fill(session: AsyncSession, coupon: Coupon, data: dict) -> None:
    """data에 있는 값만 바꾸고 전체 규칙을 다시 검사한다."""
    if "name" in data:
        name = (data["name"] or "").strip()
        if not 1 <= len(name) <= 100:
            raise AppError(422, "invalid_name", "쿠폰명은 1~100자로 입력해 주세요.")
        coupon.name = name
    if "note" in data:
        note = (data["note"] or "").strip() or None
        if note and len(note) > 500:
            raise AppError(422, "invalid_note", "메모는 500자 이하로 입력해 주세요.")
        coupon.note = note
    if "discount_rate" in data:
        coupon.discount_rate = _rate(data["discount_rate"], "할인율")
    if "applicable_tiers" in data:
        coupon.applicable_tiers = _tiers(data["applicable_tiers"] or [])
    if data.get("is_active") is not None:
        coupon.is_active = data["is_active"]
    if "max_uses" in data:
        if not data["max_uses"] or data["max_uses"] < 1:
            raise AppError(422, "invalid_max_uses", "총 사용 가능 횟수는 1 이상이어야 합니다.")
        if data["max_uses"] < (coupon.used_count or 0):
            raise AppError(
                409, "max_uses_below_used", f"이미 {coupon.used_count}회 사용되어 그보다 적게 줄일 수 없습니다."
            )
        coupon.max_uses = data["max_uses"]
    for key in ("valid_from", "valid_until"):
        if key in data:
            if data[key] is None:
                raise AppError(422, "invalid_period", "유효 기간 시작일과 종료일을 모두 입력해 주세요.")
            setattr(coupon, key, data[key])
    if coupon.valid_from > coupon.valid_until:
        raise AppError(422, "invalid_period", "시작일이 종료일보다 늦을 수 없습니다.")

    if {"issuer_type", "partner_id", "commission_rate"} & data.keys():
        issuer = data.get("issuer_type") or coupon.issuer_type
        if issuer == COMPANY:
            # 회사 발행: 담당 파트너·커미션 없이 할인만
            coupon.partner_id, coupon.commission_rate = None, Decimal(0)
        else:
            partner_id = data.get("partner_id", coupon.partner_id)
            if partner_id != coupon.partner_id or partner_id is None:
                partner_id = (await _partner(session, partner_id)).id
            coupon.partner_id = partner_id
            coupon.commission_rate = _rate(data.get("commission_rate", coupon.commission_rate), "담당 파트너 커미션율")
        coupon.issuer_type = issuer


async def create(session: AsyncSession, admin: User, code: str, data: dict) -> Coupon:
    code = normalize_code(code)
    if not _CODE.fullmatch(code):
        raise AppError(422, "invalid_coupon_code", "쿠폰 코드는 영문·숫자·-·_ 3~30자로 입력해 주세요.")
    duplicate = AppError(409, "duplicate_coupon_code", "이미 사용 중인 쿠폰 코드입니다.")
    if await session.scalar(select(Coupon.id).where(Coupon.code == code)):
        raise duplicate
    coupon = Coupon(code=code, used_count=0, is_active=True, created_by=admin.id, updated_by=admin.id)
    await _fill(session, coupon, data)
    session.add(coupon)
    try:
        await session.flush()
    except IntegrityError as exc:
        await session.rollback()
        if "coupons_code_key" in str(exc.orig):
            raise duplicate from None
        raise
    return coupon


async def _get(session: AsyncSession, coupon_id: int, *, lock: bool = False) -> Coupon:
    coupon = await session.get(Coupon, coupon_id, with_for_update=lock)
    if coupon is None:
        raise AppError(404, "coupon_not_found", "쿠폰을 찾을 수 없습니다.")
    return coupon


async def update(session: AsyncSession, admin: User, coupon_id: int, data: dict) -> Coupon:
    """비율·담당 파트너를 바꿔도 이미 결제된 사용 내역은 결제 시점 값 그대로다."""
    coupon = await _get(session, coupon_id, lock=True)
    await _fill(session, coupon, data)
    coupon.updated_by = admin.id
    await session.flush()
    return coupon


async def delete(session: AsyncSession, coupon_id: int) -> None:
    coupon = await _get(session, coupon_id, lock=True)
    count = await session.scalar(select(func.count()).where(CouponUsage.coupon_id == coupon_id)) or 0
    if count:
        raise AppError(
            409, "coupon_in_use", f"사용 이력이 {count}건 있어 삭제할 수 없습니다. 비활성화하면 더 이상 쓸 수 없습니다."
        )
    await session.delete(coupon)
    await session.flush()


# ── 관리자: 조회 ────────────────────────────────────────────


def _name(user: User | None) -> str | None:
    if user is None:
        return None
    return f"{user.first_name or ''} {user.last_name or ''}".strip() or None


def _pages(total: int, size: int) -> int:
    return math.ceil(total / size) if total else 0


def _out(coupon: Coupon, partner: User | None) -> dict:
    return {
        "id": coupon.id,
        "code": coupon.code,
        "name": coupon.name,
        "issuer_type": coupon.issuer_type,
        "partner_id": str(coupon.partner_id) if coupon.partner_id else None,
        "partner_email": partner.email if partner else None,
        "partner_name": _name(partner),
        "discount_rate": float(coupon.discount_rate),
        "commission_rate": float(coupon.commission_rate),
        "applicable_tiers": coupon.applicable_tiers,
        "max_uses": coupon.max_uses,
        "used_count": coupon.used_count,
        "per_user_limit": 1,
        "valid_from": coupon.valid_from,
        "valid_until": coupon.valid_until,
        "is_active": coupon.is_active,
        "note": coupon.note,
        "status": status_of(coupon),
        "created_at": coupon.created_at,
        "updated_at": coupon.updated_at,
    }


# 환불분을 뺀 금액 (전액 환불된 주문은 0이 된다)
_NET_ORIGINAL = (
    CouponUsage.original_amount - CouponUsage.refunded_amount - CouponUsage.refunded_discount_amount
)
_NET_FINAL = CouponUsage.final_amount - CouponUsage.refunded_amount
_NET_DISCOUNT = CouponUsage.discount_amount - CouponUsage.refunded_discount_amount
_NET_COMMISSION = CouponUsage.commission_amount - CouponUsage.clawed_back_amount


def _sum(column):
    return func.coalesce(func.sum(column), 0)


async def out(session: AsyncSession, coupon: Coupon) -> dict:
    partner = await session.get(User, coupon.partner_id) if coupon.partner_id else None
    return _out(coupon, partner)


async def detail(session: AsyncSession, coupon_id: int) -> dict:
    coupon = await _get(session, coupon_id)
    row = (
        await session.execute(
            select(
                func.count(),
                func.count().filter(CouponUsage.status == REFUNDED),
                _sum(_NET_FINAL), _sum(_NET_DISCOUNT), _sum(_NET_COMMISSION),
            ).where(CouponUsage.coupon_id == coupon_id)
        )
    ).one()
    return {
        **await out(session, coupon),
        "summary": {
            "history_count": row[0],
            "refunded_count": row[1],
            "total_final_amount": as_float(row[2]),
            "total_discount_amount": as_float(row[3]),
            "total_commission_amount": as_float(row[4]),
        },
    }


async def list_coupons(
    session: AsyncSession, *, keyword: str | None, status: str | None, partner_id: uuid.UUID | None, page: int, size: int
) -> dict:
    """keyword: 쿠폰 코드·쿠폰명·담당 파트너 이름·이메일."""
    conds = []
    if status:
        conds.append(_status_cond(status, today_kst()))
    if partner_id:
        conds.append(Coupon.partner_id == partner_id)
    if keyword and keyword.strip():
        kw = _like(keyword.strip())
        conds.append(
            or_(
                Coupon.code.ilike(kw),
                Coupon.name.ilike(kw),
                User.email.ilike(kw),
                func.concat(User.first_name, " ", User.last_name).ilike(kw),
            )
        )
    query = select(Coupon, User).outerjoin(User, User.id == Coupon.partner_id).where(*conds)
    total = await session.scalar(
        select(func.count(Coupon.id)).select_from(Coupon).outerjoin(User, User.id == Coupon.partner_id).where(*conds)
    ) or 0
    rows = await session.execute(
        query.order_by(Coupon.created_at.desc(), Coupon.id.desc()).offset((page - 1) * size).limit(size)
    )
    return {
        "items": [_out(c, u) for c, u in rows.tuples().all()],
        "total": total, "page": page, "size": size, "pages": _pages(total, size),
    }


async def stats(session: AsyncSession) -> dict:
    total, active = (
        await session.execute(
            select(func.count(), func.count().filter(_status_cond(ACTIVE, today_kst()))).select_from(Coupon)
        )
    ).one()
    used, discount = (
        await session.execute(
            select(func.count().filter(CouponUsage.status == USED), _sum(_NET_DISCOUNT)).select_from(CouponUsage)
        )
    ).one()
    return {
        "total_coupons": total,
        "active_coupons": active,
        "total_usage_count": used,
        "total_discount_amount": as_float(discount),
    }


def _usage_out(usage: CouponUsage, user: User, order: ChallengeOrder) -> dict:
    status = usage.status
    if status == USED and order.refunded_quantity > 0:
        status = "PARTIAL_REFUND"
    return {
        "id": usage.id,
        "user_id": str(usage.user_id),
        "user_email": user.email,
        "user_name": _name(user) or user.email,
        "order_id": usage.order_id,
        "product_name": order.product_name,
        "quantity": order.quantity,
        "original_amount": as_float(usage.original_amount),
        "discount_rate": float(usage.discount_rate),
        "discount_amount": as_float(usage.discount_amount),
        "final_amount": as_float(usage.final_amount),
        "commission_amount": as_float(usage.commission_amount),
        "clawed_back_amount": as_float(usage.clawed_back_amount),
        "refunded_amount": as_float(usage.refunded_amount),
        "status": status,
        "used_at": usage.created_at,
    }


async def usages(
    session: AsyncSession, coupon_id: int, *, keyword: str | None, status: str | None, page: int, size: int
) -> dict:
    """사용 내역 (최근 순). status: USED(정상, 일부 환불 포함) · REFUNDED(전액 환불)."""
    coupon = await _get(session, coupon_id)
    conds = [CouponUsage.coupon_id == coupon_id]
    if status:
        conds.append(CouponUsage.status == status)
    if keyword and keyword.strip():
        kw = _like(keyword.strip())
        conds.append(
            or_(
                User.email.ilike(kw),
                func.concat(User.first_name, " ", User.last_name).ilike(kw),
                CouponUsage.order_id.ilike(kw),
            )
        )
    total = await session.scalar(
        select(func.count(CouponUsage.id)).join(User, User.id == CouponUsage.user_id).where(*conds)
    ) or 0
    rows = await session.execute(
        select(CouponUsage, User, ChallengeOrder)
        .join(User, User.id == CouponUsage.user_id)
        .join(ChallengeOrder, ChallengeOrder.id == CouponUsage.order_id)
        .where(*conds)
        .order_by(CouponUsage.created_at.desc(), CouponUsage.id.desc())
        .offset((page - 1) * size)
        .limit(size)
    )
    return {
        "coupon_id": coupon.id,
        "coupon_code": coupon.code,
        "items": [_usage_out(cu, u, o) for cu, u, o in rows.tuples().all()],
        "total": total, "page": page, "size": size, "pages": _pages(total, size),
    }


async def partner_stats(session: AsyncSession, user_id: uuid.UUID, page: int, size: int) -> dict:
    """회원 상세 '파트너 실적': 이 회원이 담당 파트너인 쿠폰별 실적 (환불분 제외).

    담당 파트너가 바뀐 쿠폰은 이 회원이 담당일 때 결제된 사용만 센다.
    """
    sums = (
        func.count().filter(CouponUsage.status == USED).label("usage_count"),
        _sum(_NET_ORIGINAL).label("original"),
        _sum(_NET_DISCOUNT).label("discount"),
        _sum(_NET_FINAL).label("final"),
        _sum(_NET_COMMISSION).label("commission"),
    )
    mine = or_(
        Coupon.partner_id == user_id,
        Coupon.id.in_(select(CouponUsage.coupon_id).where(CouponUsage.partner_id == user_id)),
    )
    total = await session.scalar(select(func.count(Coupon.id)).where(mine)) or 0
    summary = (await session.execute(select(*sums).where(CouponUsage.partner_id == user_id))).one()
    coupons = list(
        await session.scalars(
            select(Coupon).where(mine).order_by(Coupon.created_at.desc(), Coupon.id.desc())
            .offset((page - 1) * size).limit(size)
        )
    )
    rows = await session.execute(
        select(CouponUsage.coupon_id, *sums)
        .where(CouponUsage.partner_id == user_id, CouponUsage.coupon_id.in_([c.id for c in coupons]))
        .group_by(CouponUsage.coupon_id)
    )
    by_coupon = {r.coupon_id: r for r in rows}

    def amounts(row) -> dict:
        return {
            "total_original_amount": as_float(row.original) if row else 0.0,
            "total_discount_amount": as_float(row.discount) if row else 0.0,
            "total_final_amount": as_float(row.final) if row else 0.0,
            "total_commission_amount": as_float(row.commission) if row else 0.0,
        }

    return {
        "user_id": str(user_id),
        "total_coupons": total,
        "summary": {"total_usage_count": summary.usage_count, **amounts(summary)},
        "coupons": [
            {
                "coupon_id": c.id,
                "code": c.code,
                "name": c.name,
                "discount_rate": float(c.discount_rate),
                "commission_rate": float(c.commission_rate),
                "is_active": c.is_active,
                "max_uses": c.max_uses,
                "used_count": c.used_count,
                "usage_count": by_coupon[c.id].usage_count if c.id in by_coupon else 0,
                "created_at": c.created_at,
                **amounts(by_coupon.get(c.id)),
            }
            for c in coupons
        ],
        "page": page, "size": size, "total": total, "pages": _pages(total, size),
    }
