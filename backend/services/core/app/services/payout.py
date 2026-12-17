"""펀디드 수익 출금(Payout) — 회원 신청 (2단계).

흐름 (기존 서버와 같음, 2026-11-29 사용자 결정)
  1) 웹 Funded 화면 'Request Payout' → GET /payouts/check-positions/{계좌}: MT4에서 열린 포지션을 바로 조회.
  2) 신청 화면 → POST /payouts/calculate: 서버가 MT4 잔고로 수익(잔고 − 자본금)을 계산해 트레이더 몫을 보여 준다.
     웹이 보낸 금액은 쓰지 않는다 (기존 서버는 웹 금액을 그대로 믿었음).
  3) POST /payouts/request: 조건 검사 → 계좌 PENDING_PAYOUT + ReadOnly 작업 → 신청 REQUESTED.
     같은 트랜잭션에서 뉴스 거래 점검(payout_news_check)·양방 거래 점검(payout_hedge_check) 대기 행을 만든다.
     두 점검은 Worker가 하고 결과는 기록만 한다 (승인을 막지 않음).
  4) 관리자 승인 → APPROVED + Worker 지급 작업(payout.execute):
     a) MT4 거래 잠금 확인 → 잔고가 신청 때와 같고 열린 포지션이 없으면 수익 전액 차감(티켓 기록 후 커밋)
        - 잔고가 이미 '신청 잔고 − 수익'이면 지난 시도가 응답 없이 차감된 것으로 보고 넘어간다
        - 잔고가 둘 다 아니면 지급하지 않고 FAILED (관리자 확인)
     b) 한 트랜잭션: 통합 지갑 적립·분개(차 EXPENSE:FUNDED_PAYOUT / 대 LIABILITY:USER_WALLET) → EXECUTED
        → 계좌 ACTIVE·잠금 해제 작업 → MDD·Daily Loss 기준선 재설정 → 트레이딩 보너스(비율 0이면 없음) → 완료 메일
     재시도를 다 쓰면 FAILED. 관리자가 다시 승인하면 차감 기록을 보고 남은 단계부터 이어서 한다.
  5) 관리자 거절(REQUESTED·FAILED, MT4 차감 전만) → REJECTED, 계좌 INACTIVE(잠금 유지), 거절 메일.

신청 조건
  - 본인 소유 FUNDED 계좌, 발급 완료, 상태 ACTIVE
  - 진행 중(REQUESTED·APPROVED·FAILED) 신청 없음
  - 출금 주기: 펀디드 상품 payout_period_days(0이면 없음). 기준 = 마지막 지급 완료 시각, 없으면 계좌 시작 시각
  - 최소 거래일: 펀디드 상품 룰셋 min_trading_days. 기준 시각 이후 진입·청산 체결이 있는 거래일(MT4 서버 날짜) 수
  - 열린 포지션 없음 (MT4 실시간)
  - 수익 > 0, 수익 ≥ 최소 출금 금액(PAYOUT.min_payout_amount, 0이면 없음)

MT4 호출: 열린 포지션·잔고 읽기만 요청 안에서 한다. ReadOnly 잠금은 기존 규칙대로 Worker 작업(mt4.set_read_only)이 한다.
잠금이 걸리기 전 몇 초 사이에 잔고가 바뀔 수 있으므로, 지급 실행(3단계) 때 잔고가 신청 때와 같은지 다시 확인한다.
"""

import math
import uuid
from datetime import UTC, date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.errors import AppError
from app.models import (
    PayoutRequest,
    PayoutRequestHistory,
    Product,
    Ruleset,
    TradingAccount,
    TradingAccountStatusHistory,
    TradingAccountTrade,
    User,
)
from app.services import challenge_order as orders
from app.services import jobs, mt4, payout_hedge_check, payout_news_check, payout_settings

CENT = Decimal("0.01")
CURRENCY = "USDT"
OPEN_STATUSES = ("REQUESTED", "APPROVED", "FAILED")
POSITION_TYPES = {"BUY", "SELL", "0", "1"}
EXECUTE_JOB = "payout.execute"
RESULT_MAIL_JOB = "notify.payout_result"
EXPENSE = "EXPENSE:FUNDED_PAYOUT"
# 웹 Funded 상단 카드: 진행 중 계좌
ACTIVE_ACCOUNT_STATUSES = ("ACTIVE", "IN_PROGRESS", "PENDING_PAYOUT")


def _now() -> datetime:
    return datetime.now(UTC)


def _cents(value: Decimal) -> Decimal:
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def _f(value: Decimal | None) -> float | None:
    return float(value) if value is not None else None


# ── 계좌 ─────────────────────────────────────────────────────


async def _my_funded_account(
    session: AsyncSession, user: User, account_id: uuid.UUID, *, lock: bool = False
) -> TradingAccount:
    account = await session.get(TradingAccount, account_id, with_for_update=lock, populate_existing=lock)
    if account is None or account.user_id != user.id:
        raise AppError(404, "account_not_found", "계좌를 찾을 수 없습니다.")
    if account.tier != "FUNDED":
        raise AppError(400, "invalid_account_tier", "펀디드 계좌만 수익 출금을 신청할 수 있습니다.")
    if account.provision_status != orders.DONE or account.mt4_login is None:
        raise AppError(400, "account_not_issued", "아직 발급이 끝나지 않은 계좌입니다.")
    return account


def _broker_error(exc: mt4.Mt4Error) -> AppError:
    return AppError(
        503, "broker_unavailable",
        "실시간 계좌 정보를 조회하지 못했습니다. 잠시 후 다시 시도해 주세요.", {"detail": str(exc)},
    )


def _is_position(order: dict) -> bool:
    kind = order.get("type")
    if kind is None:
        kind = order.get("cmd")
    return str(kind).strip().upper() in POSITION_TYPES


async def _assert_no_positions(account: TradingAccount) -> None:
    try:
        orders_open = await mt4.client_for(account.mt4_server).open_orders(account.mt4_login)
    except mt4.Mt4Error as exc:
        raise _broker_error(exc) from exc
    positions = [o for o in orders_open if isinstance(o, dict) and _is_position(o)]
    if positions:
        raise AppError(
            400, "active_positions_detected",
            "열린 포지션이 있어 출금을 신청할 수 없습니다. 모든 포지션을 청산한 뒤 다시 시도해 주세요.",
            {"positions": len(positions)},
        )


async def _mt4_balance(account: TradingAccount) -> Decimal:
    try:
        data = await mt4.client_for(account.mt4_server).balance(account.mt4_login)
    except mt4.Mt4Error as exc:
        raise _broker_error(exc) from exc
    if not data or data.get("balance") is None:
        raise AppError(503, "broker_unavailable", "실시간 잔고를 조회하지 못했습니다. 잠시 후 다시 시도해 주세요.")
    return _cents(Decimal(str(data["balance"])))


# ── 금액 ─────────────────────────────────────────────────────


async def quote(session: AsyncSession, gross_profit: Decimal) -> dict:
    """수익 → 트레이더 몫·수수료·실지급액. 수익 출금에는 수수료가 없다 (지갑에서 외부 출금할 때만)."""
    split = Decimal(str((await payout_settings.get_profit_split(session))["trader_pct"]))
    gross = _cents(gross_profit)
    trader = _cents(gross * split / 100)
    fee = Decimal("0.00")
    amount = trader - fee
    return {
        "gross_profit": gross, "profit_split_pct": split, "trader_share": trader,
        "fee": fee, "amount": amount, "total_fee": gross - amount,
    }


def _quote_out(q: dict) -> dict:
    return {
        "gross_profit": float(q["gross_profit"]), "trader_share": float(q["trader_share"]),
        "amount": float(q["amount"]), "fee": float(q["fee"]), "total_fee": float(q["total_fee"]),
        "profit_split_pct": float(q["profit_split_pct"]), "currency": CURRENCY, "network": None,
    }


# ── 조건 ─────────────────────────────────────────────────────


async def last_executed_at(session: AsyncSession, account_id: uuid.UUID) -> datetime | None:
    return await session.scalar(
        select(func.max(PayoutRequest.executed_at)).where(
            PayoutRequest.account_id == account_id, PayoutRequest.status == "EXECUTED"
        )
    )


def _period_start(account: TradingAccount, last_paid: datetime | None) -> datetime:
    return last_paid or account.start_at or account.issued_at or account.created_at


async def trading_days_since(session: AsyncSession, account_id: uuid.UUID, since: datetime) -> int:
    """기준 시각 이후 진입 또는 청산 체결이 1건이라도 있는 거래일(MT4 서버 날짜) 수 (챌린지 최소 거래일과 같은 규칙)."""
    from app.services import mt4_ingest
    from app.services import trading_rules as tr

    t = TradingAccountTrade
    rows = await session.execute(
        select(t.open_time, t.close_time, t.is_open).where(
            t.account_id == account_id,
            t.action.in_(mt4_ingest.TRADE_ACTIONS),
            or_(t.open_time >= since, and_(t.is_open.is_(False), t.close_time >= since)),
        )
    )
    days: set[date] = set()
    for open_time, close_time, is_open in rows.tuples():
        for at in (open_time, None if is_open else close_time):
            if at is not None and at >= since:
                days.add(tr.trading_date(at))
    return len(days)


async def _check_rules(session: AsyncSession, account: TradingAccount, now: datetime) -> None:
    if account.status == "PENDING_PAYOUT":
        raise AppError(409, "payout_in_progress", "이미 처리 중인 출금 신청이 있습니다.")
    if account.status not in orders.TRADABLE_STATUSES:
        raise AppError(400, "invalid_account_status", f"출금을 신청할 수 없는 계좌 상태입니다 ({account.status}).")
    open_request = await session.scalar(
        select(PayoutRequest.id).where(
            PayoutRequest.account_id == account.id, PayoutRequest.status.in_(OPEN_STATUSES)
        )
    )
    if open_request is not None:
        raise AppError(409, "payout_in_progress", "이미 처리 중인 출금 신청이 있습니다.")

    product = await session.get(Product, account.product_id)
    since = _period_start(account, await last_executed_at(session, account.id))
    period_days = int(product.payout_period_days or 0) if product else 0
    if period_days > 0:
        available_at = since + timedelta(days=period_days)
        if now < available_at:
            raise AppError(
                400, "payout_period_not_reached",
                f"출금 주기({period_days}일)가 지나지 않았습니다. {available_at:%Y-%m-%d %H:%M} UTC 이후에 신청할 수 있습니다.",
                {"available_at": available_at.isoformat(), "payout_period_days": period_days},
            )
    ruleset = await session.get(Ruleset, product.ruleset_id) if product and product.ruleset_id else None
    need = int(ruleset.min_trading_days or 0) if ruleset else 0
    if need > 0:
        days = await trading_days_since(session, account.id, since)
        if days < need:
            raise AppError(
                400, "not_enough_trading_days",
                f"거래일이 부족합니다 ({days}일 / 최소 {need}일).",
                {"trading_days": days, "min_trading_days": need},
            )


# ── API ──────────────────────────────────────────────────────


async def check_positions(session: AsyncSession, user: User, account_id: uuid.UUID) -> dict:
    account = await _my_funded_account(session, user, account_id)
    await _assert_no_positions(account)
    return {"ok": True, "message": "No active positions. Payout can be requested."}


async def calculate(session: AsyncSession, user: User, account_id: uuid.UUID) -> dict:
    account = await _my_funded_account(session, user, account_id)
    gross = await _mt4_balance(account) - _cents(account.capital)
    if gross <= 0:
        raise AppError(400, "no_profit", "출금할 수익이 없습니다.")
    return _quote_out(await quote(session, gross))


async def request(session: AsyncSession, user: User, account_id: uuid.UUID) -> PayoutRequest:
    from app.services import mt4_ingest

    now = _now()
    # 1분 수집은 잔고가 바뀐 계좌만 거래 내역을 받으므로(2026-12-17), 거래일 수·뉴스·양방 점검 전에 이 계좌를 바로 받는다.
    # 실패해도 신청은 계속한다 (점검이 거래 수집을 기다린다). 따로 커밋하므로 별도 세션에서, 잠금보다 먼저 한다.
    account = await _my_funded_account(session, user, account_id)
    if account.status in orders.TRADABLE_STATUSES:
        async with AsyncSession(session.bind, expire_on_commit=False) as fresh:
            target = await fresh.get(TradingAccount, account.id)
            if target is not None:
                await mt4_ingest.refresh_account(fresh, target, now, 0)
    account = await _my_funded_account(session, user, account_id, lock=True)
    await _check_rules(session, account, now)
    await _assert_no_positions(account)
    balance = await _mt4_balance(account)
    capital = _cents(account.capital)
    gross = balance - capital
    if gross <= 0:
        raise AppError(400, "no_profit", "출금할 수익이 없습니다.")
    minimum = Decimal(str(await payout_settings.get_min_payout_amount(session)))
    if minimum > 0 and gross < minimum:
        raise AppError(
            400, "below_min_payout", f"최소 출금 금액은 {minimum:,.2f} USDT입니다 (현재 수익 {gross:,.2f} USDT).",
            {"min_payout_amount": float(minimum), "gross_profit": float(gross)},
        )
    q = await quote(session, gross)

    req = PayoutRequest(
        account_id=account.id, user_id=user.id, mt4_login=account.mt4_login, capital=capital,
        balance_at_request=balance, gross_profit=q["gross_profit"], profit_split_pct=q["profit_split_pct"],
        trader_share=q["trader_share"], fee=q["fee"], amount=q["amount"], currency=CURRENCY, status="REQUESTED",
        created_at=now,
    )
    session.add(req)
    await session.flush()
    # 뉴스 거래 점검·양방(헤지) 거래 점검 대기 (Worker가 거래 수집이 신청 시각을 넘긴 뒤 점검, 결과는 기록만)
    await payout_news_check.create_waiting(session, req, account)
    await payout_hedge_check.create_waiting(session, req, account)
    session.add(PayoutRequestHistory(payout_request_id=req.id, from_status=None, to_status="REQUESTED"))
    session.add(
        TradingAccountStatusHistory(
            account_id=account.id, action="PAYOUT_REQUEST", from_status=account.status, to_status="PENDING_PAYOUT",
            reason=f"수익 출금 신청 #{req.id}",
        )
    )
    account.status = "PENDING_PAYOUT"
    # 거래 잠금은 Worker가 MT4에 건다 (실행 시점의 계좌 상태를 다시 본다).
    await orders.enqueue_read_only(session, account, True)
    await session.commit()
    await session.refresh(req)
    return req


def payout_out(req: PayoutRequest, user: User | None = None) -> dict:
    return {
        "id": req.id,
        "mt4_login": req.mt4_login,
        "account_id": str(req.account_id),
        "user_id": str(req.user_id),
        "gross_profit": float(req.gross_profit),
        "trader_share": float(req.trader_share),
        "amount": float(req.amount),
        "currency": req.currency,
        "fee": float(req.fee),
        "total_fee": float(req.gross_profit - req.amount),
        "network": req.network or "",
        "wallet_address": req.wallet_address or "",
        "profit_split_pct": float(req.profit_split_pct),
        "status": req.status,
        "approved_at": req.approved_at,
        "executed_at": req.executed_at,
        "rejected_reason": req.rejected_reason,
        "created_at": req.created_at,
        "user_nickname": (" ".join(p for p in (user.first_name, user.last_name) if p and p.strip()) or None) if user else None,
        "user_email": user.email if user else None,
    }


def _parse_day(value: str | None, label: str) -> date | None:
    if not value:
        return None
    for fmt in ("%Y%m%d", "%Y-%m-%d"):
        try:
            return datetime.strptime(value, fmt).date()
        except ValueError:
            continue
    raise AppError(422, "invalid_date", f"{label} 형식이 올바르지 않습니다 (YYYYMMDD 또는 YYYY-MM-DD).")


async def mine(
    session: AsyncSession, user: User, *, account_id: uuid.UUID | None, start_date: str | None,
    end_date: str | None, page: int, size: int,
) -> dict:
    cond = [PayoutRequest.user_id == user.id]
    if account_id is not None:
        cond.append(PayoutRequest.account_id == account_id)
    start, end = _parse_day(start_date, "시작일"), _parse_day(end_date, "종료일")
    if start:
        cond.append(PayoutRequest.created_at >= datetime.combine(start, datetime.min.time(), UTC))
    if end:
        cond.append(PayoutRequest.created_at < datetime.combine(end + timedelta(days=1), datetime.min.time(), UTC))
    total = await session.scalar(select(func.count()).select_from(PayoutRequest).where(*cond)) or 0
    rows = (
        await session.scalars(
            select(PayoutRequest).where(*cond)
            .order_by(PayoutRequest.created_at.desc(), PayoutRequest.id.desc())
            .offset((page - 1) * size).limit(size)
        )
    ).all()
    return {
        "items": [payout_out(r, user) for r in rows], "total": total, "page": page, "size": size,
        "pages": math.ceil(total / size) if size else 0,
    }


async def completed_amounts(session: AsyncSession, account_ids: list[uuid.UUID]) -> dict[uuid.UUID, Decimal]:
    """계좌별 지급 완료 금액 합계 (회원이 지갑으로 받은 금액)."""
    if not account_ids:
        return {}
    rows = await session.execute(
        select(PayoutRequest.account_id, func.sum(PayoutRequest.amount))
        .where(PayoutRequest.account_id.in_(account_ids), PayoutRequest.status == "EXECUTED")
        .group_by(PayoutRequest.account_id)
    )
    return dict(rows.tuples().all())


async def funding_summary(session: AsyncSession, user: User) -> dict:
    base = (
        TradingAccount.user_id == user.id,
        TradingAccount.tier == "FUNDED",
        TradingAccount.provision_status.notin_(("FAILED", "CANCELLED")),
    )
    total, active = (
        await session.execute(
            select(func.count(), func.count().filter(TradingAccount.status.in_(ACTIVE_ACCOUNT_STATUSES))).where(*base)
        )
    ).one()
    by_product = await session.execute(
        select(TradingAccount.product_id, Product.name, func.count())
        .join(Product, Product.product_id == TradingAccount.product_id)
        .where(*base)
        .group_by(TradingAccount.product_id, Product.name)
        .order_by(TradingAccount.product_id)
    )
    paid, pending_amount, pending_count = (
        await session.execute(
            select(
                func.coalesce(func.sum(PayoutRequest.amount).filter(PayoutRequest.status == "EXECUTED"), 0),
                func.coalesce(func.sum(PayoutRequest.amount).filter(PayoutRequest.status.in_(OPEN_STATUSES)), 0),
                func.count().filter(PayoutRequest.status.in_(OPEN_STATUSES)),
            ).where(PayoutRequest.user_id == user.id)
        )
    ).one()
    return {
        "total_fundings": total,
        "active_fundings": active,
        "closed_fundings": total - active,
        "total_payout": float(paid),
        "pending_payout_amount": float(pending_amount),
        "pending_payout_count": pending_count,
        "by_product": [{"product_id": pid, "product_name": name, "count": n} for pid, name, n in by_product.tuples()],
    }


# ── 관리자: 승인·거절 (3단계) ─────────────────────────────────


async def _lock_request(session: AsyncSession, payout_id: int) -> PayoutRequest:
    req = await session.scalar(
        select(PayoutRequest).where(PayoutRequest.id == payout_id).with_for_update().execution_options(populate_existing=True)
    )
    if req is None:
        raise AppError(404, "payout_not_found", "출금 신청을 찾을 수 없습니다.")
    return req


def _history(session: AsyncSession, req: PayoutRequest, to_status: str, actor: User | None = None, note: str | None = None) -> None:
    session.add(
        PayoutRequestHistory(
            payout_request_id=req.id, from_status=req.status, to_status=to_status,
            actor_id=actor.id if actor else None, note=note,
        )
    )


# EXCLUDE_NEWS = 뉴스 거래 점검·양방 거래 점검에 걸린 거래의 이익을 빼고 지급 (이름은 뉴스 점검 때 정한 값 그대로)
PAYOUT_MODES = {"FULL": "승인(전액)", "EXCLUDE_NEWS": "걸린 거래 수익 빼고 지급"}


async def approve(
    session: AsyncSession, admin: User, payout_id: int, mode: str | None = None, note: str | None = None
) -> PayoutRequest:
    """REQUESTED·FAILED → APPROVED, Worker 지급 작업을 넣는다.

    mode FULL = 수익 전액 기준 지급, EXCLUDE_NEWS = 뉴스·양방 거래 점검에 걸린 거래의 이익을 빼고 분배율 적용
    (MT4에서는 두 경우 모두 수익 전액을 차감한다, 2026-12-14 결정).
    """
    mode = (mode or "FULL").strip().upper()
    if mode not in PAYOUT_MODES:
        raise AppError(422, "invalid_payout_mode", "승인 방식이 올바르지 않습니다.")
    note = (note or "").strip()
    if len(note) > 500:
        raise AppError(422, "note_too_long", "메모는 500자 이하로 입력해 주세요.")
    req = await _lock_request(session, payout_id)
    if req.status not in ("REQUESTED", "FAILED"):
        raise AppError(409, "invalid_payout_status", f"승인할 수 없는 상태입니다 ({req.status}).")
    account = await session.get(TradingAccount, req.account_id, with_for_update=True, populate_existing=True)
    if account is None or account.status != "PENDING_PAYOUT":
        raise AppError(
            409, "invalid_account_status",
            f"계좌가 출금 대기(PENDING_PAYOUT) 상태가 아닙니다 ({account.status if account else '-'}).",
        )
    check = await payout_news_check.current_check(session, req.id)
    hedge = await payout_hedge_check.current_check(session, req.id)
    excluded = Decimal("0")
    if mode == "EXCLUDE_NEWS":
        if not ((check and check.status == "HITS") or (hedge and hedge.status == "HITS")):
            waiting = any(c is not None and c.status == "WAITING" for c in (check, hedge))
            raise AppError(
                409, "news_check_no_hits",
                "점검이 아직 끝나지 않았습니다." if waiting
                else "뉴스·양방 거래 점검에 걸린 거래가 없어 '걸린 거래 수익 빼고 지급'을 할 수 없습니다.",
            )
        excluded = await payout_hedge_check.flagged_profit(session, check, hedge)
    q = payout_news_check.split_amounts(req, excluded)
    if q["amount"] <= 0:
        raise AppError(409, "nothing_to_pay", "걸린 거래 수익을 빼면 지급할 금액이 없습니다. 거절을 검토해 주세요.")
    req.payout_mode, req.excluded_profit = mode, q["excluded_profit"]
    req.trader_share, req.amount = q["trader_share"], q["amount"]
    req.news_check_id = check.id if check else None
    req.hedge_check_id = hedge.id if hedge else None
    req.approve_note = note or None
    now = _now()
    detail = PAYOUT_MODES[mode]
    if mode == "EXCLUDE_NEWS":
        detail += f" (뺀 수익 {q['excluded_profit']:,.2f}, 지급 {q['amount']:,.2f} USDT)"
    _history(session, req, "APPROVED", admin, f"{detail}: {note}" if note else detail)
    req.status, req.approved_by, req.approved_at, req.last_error = "APPROVED", admin.id, now, None
    await jobs.enqueue(
        session, EXECUTE_JOB, {"payout_id": req.id},
        dedupe_key=f"payout:{req.id}:{int(now.timestamp() * 1000)}",
        ref_type="payout_request", ref_id=str(req.id), priority=6, max_attempts=8,
    )
    await session.commit()
    await session.refresh(req)
    return req


async def reject(
    session: AsyncSession, admin: User, payout_id: int, reason: str | None, reason_en: str | None = None
) -> PayoutRequest:
    """REQUESTED·FAILED → REJECTED. 계좌는 INACTIVE로 두고 거래 잠금을 유지한다 (관리자가 '거래 재개'로 푼다)."""
    reason = (reason or "").strip()
    if not reason:
        raise AppError(422, "rejection_reason_required", "거절 사유를 입력해 주세요.")
    req = await _lock_request(session, payout_id)
    if req.status not in ("REQUESTED", "FAILED"):
        raise AppError(409, "invalid_payout_status", f"거절할 수 없는 상태입니다 ({req.status}).")
    if req.mt4_deducted_at is not None:
        raise AppError(
            409, "payout_already_deducted",
            "MT4 잔고에서 이미 수익을 차감했습니다. 거절하지 말고 다시 승인해 지급을 마쳐 주세요.",
        )
    now = _now()
    _history(session, req, "REJECTED", admin, reason)
    req.status, req.rejected_by, req.rejected_at, req.rejected_reason = "REJECTED", admin.id, now, reason[:500]
    req.rejected_reason_en = (reason_en or "").strip()[:500] or None
    account = await session.get(TradingAccount, req.account_id, with_for_update=True, populate_existing=True)
    if account is not None and account.status == "PENDING_PAYOUT":
        session.add(
            TradingAccountStatusHistory(
                account_id=account.id, action="PAYOUT_REJECTED", from_status=account.status, to_status="INACTIVE",
                reason=f"수익 출금 거절 #{req.id}: {reason}"[:500], changed_by=admin.id,
            )
        )
        account.status = "INACTIVE"
        await orders.enqueue_read_only(session, account, True)
    await _enqueue_mail(session, req)
    await session.commit()
    await session.refresh(req)
    return req


async def _enqueue_mail(session: AsyncSession, req: PayoutRequest) -> None:
    await jobs.enqueue(
        session, RESULT_MAIL_JOB, {"payout_id": req.id},
        dedupe_key=f"payout-mail:{req.id}:{req.status}", ref_type="payout_request", ref_id=str(req.id),
    )


# ── Worker: 지급 실행 ────────────────────────────────────────


class PayoutHalt(Exception):
    """지급을 멈추고 FAILED로 둘 상황 (재시도해도 같음). 관리자가 확인 후 다시 승인하거나 거절한다."""


async def deduct_from_mt4(session: AsyncSession, req: PayoutRequest, account: TradingAccount) -> None:
    """MT4 잔고에서 수익 전액을 뺀다. 이미 뺐으면(지난 시도) 기록만 남긴다. 끝나면 커밋한다."""
    if req.mt4_deducted_at is not None:
        return
    if not account.is_read_only:
        # 신청 때 넣은 잠금 작업이 아직 MT4에 반영되지 않았다 → 잠시 뒤 다시
        await orders.enqueue_read_only(session, account, True)
        await session.commit()
        raise RuntimeError("MT4 거래 잠금이 아직 반영되지 않아 잠시 뒤 다시 시도합니다.")
    client = mt4.client_for(account.mt4_server)
    data = await client.balance(account.mt4_login)
    if not data or data.get("balance") is None:
        raise RuntimeError("MT4 잔고를 조회하지 못했습니다.")
    balance = _cents(Decimal(str(data["balance"])))
    expected_after = req.balance_at_request - req.gross_profit
    if balance == expected_after:
        # 지난 시도에서 차감 요청이 응답 없이 끝났지만 MT4에는 반영됐다
        req.mt4_deducted_at = _now()
        await session.commit()
        return
    if balance != req.balance_at_request:
        raise PayoutHalt(
            f"MT4 잔고({balance:,.2f})가 신청 때({req.balance_at_request:,.2f})와 달라 지급하지 않았습니다."
        )
    positions = [o for o in await client.open_orders(account.mt4_login) if isinstance(o, dict) and _is_position(o)]
    if positions:
        raise PayoutHalt(f"열린 포지션 {len(positions)}개가 있어 지급하지 않았습니다.")
    ticket = await client.balance_operation(
        account.mt4_login, -float(req.gross_profit), f"Funded Payout #{req.id}"[:60]
    )
    req.mt4_ticket, req.mt4_deducted_at = ticket, _now()
    await session.commit()


async def _reset_risk_baseline(session: AsyncSession, account: TradingAccount, balance: Decimal) -> None:
    """지급 뒤 MDD·Daily Loss 기준선을 다시 잡는다 (잔고가 자본금 근처로 돌아오므로 위반으로 보지 않게).

    출금 대기(PENDING_PAYOUT) 중에는 감시가 계좌를 건너뛰어 그동안의 거래일 결산이 밀려 있다. 밀린 날을
    나중에 결산하면 출금 전 평가금액으로 기준선·시작 잔고를 다시 올려 잘못된 위반이 나므로, 밀린 날은
    건너뛰고 오늘(지급 시각의 거래일)부터 새 기준으로 감시한다.
    """
    from app.models import AccountRiskState
    from app.services import trading_rules

    state = await session.get(AccountRiskState, account.id, with_for_update=True)
    if state is None:
        return
    state.current_trading_date = max(state.current_trading_date, trading_rules.trading_date(_now()))
    state.close_checked_date = state.close_balance = state.close_equity = None
    if state.dd_amount is not None:
        state.dd_floor = balance - Decimal(state.dd_amount)
    state.peak_close_equity = None
    state.day_start_balance = balance
    state.day_start_equity = balance
    state.last_equity = balance
    account.balance = balance
    account.equity = balance
    account.equity_updated_at = _now()


async def _trading_bonus(session: AsyncSession, req: PayoutRequest) -> None:
    """트레이딩 보너스: 회사 몫 × 추가율(올림 정수), 대기(PENDING). 비율이 0이면 만들지 않는다."""
    from app.models import TradingBonusRecord
    from app.services import reward_policy

    rate = Decimal(str((await reward_policy.get_policy(session)).trading_bonus_rate))
    if rate <= 0:
        return
    company = req.gross_profit - req.trader_share
    bonus = Decimal(math.ceil(company * rate)) if company > 0 else Decimal(0)
    if bonus <= 0:
        return
    session.add(
        TradingBonusRecord(
            user_id=req.user_id, payout_request_id=req.id, mt4_login=req.mt4_login, trader_profit=req.trader_share,
            profit_split_pct=req.profit_split_pct, company_share=company, bonus_rate=rate, bonus_amount=bonus,
        )
    )


async def complete(session: AsyncSession, req: PayoutRequest, account: TradingAccount) -> None:
    """MT4 차감 뒤: 지갑 적립·분개·EXECUTED·계좌 재개·기준선·보너스·메일 (한 트랜잭션, 호출한 쪽이 커밋)."""
    from app.services.wallet import USER_WALLET, Line, _change_balance, _post_journal, get_wallet

    now = _now()
    wallet = await get_wallet(session, req.user_id, lock=True)
    description = f"펀디드 수익 출금 #{req.id} (계좌 {req.mt4_login})"
    journal = await _post_journal(
        session, entry_type="FUNDED_PAYOUT", description=f"{description} — {req.amount} USDT",
        lines=[Line(EXPENSE, debit=req.trader_share), Line(USER_WALLET, credit=req.amount, user_id=req.user_id)],
        reference_type="payout_request", reference_id=req.id,
    )
    tx = await _change_balance(
        session, wallet, tx_type="FUNDED_PAYOUT", direction="IN", amount=req.amount, description=description,
        journal=journal, reference_type="payout_request", reference_id=req.id,
    )
    _history(session, req, "EXECUTED")
    req.status, req.executed_at, req.wallet_tx_id, req.journal_entry_id, req.last_error = (
        "EXECUTED", now, tx.id, journal.id, None
    )
    if account.status == "PENDING_PAYOUT":
        session.add(
            TradingAccountStatusHistory(
                account_id=account.id, action="PAYOUT_EXECUTED", from_status=account.status, to_status="ACTIVE",
                reason=f"수익 출금 지급 완료 #{req.id}",
            )
        )
        account.status = "ACTIVE"
        await orders.enqueue_read_only(session, account, False)
    await _reset_risk_baseline(session, account, req.balance_at_request - req.gross_profit)
    await _trading_bonus(session, req)
    await _enqueue_mail(session, req)


async def execute(session: AsyncSession, payout_id: int) -> dict:
    req = await session.scalar(
        select(PayoutRequest).where(PayoutRequest.id == payout_id).with_for_update().execution_options(populate_existing=True)
    )
    if req is None:
        raise jobs.PermanentJobError("출금 신청이 없습니다.")
    if req.status != "APPROVED":
        return {"skipped": req.status}
    account = await session.get(TradingAccount, req.account_id, with_for_update=True, populate_existing=True)
    if account is None or account.mt4_login is None:
        raise jobs.PermanentJobError("계좌가 없습니다.")
    try:
        await deduct_from_mt4(session, req, account)
    except PayoutHalt as exc:
        raise jobs.PermanentJobError(str(exc)) from exc
    # 커밋 뒤 다시 잠근다
    req = await session.scalar(
        select(PayoutRequest).where(PayoutRequest.id == payout_id).with_for_update().execution_options(populate_existing=True)
    )
    if req.status != "APPROVED":
        return {"skipped": req.status}
    account = await session.get(TradingAccount, req.account_id, with_for_update=True, populate_existing=True)
    await complete(session, req, account)
    return {"payout_id": req.id, "amount": float(req.amount), "mt4_ticket": req.mt4_ticket}


async def mark_failed(session: AsyncSession, payout_id: int, error: str) -> None:
    req = await session.scalar(
        select(PayoutRequest).where(PayoutRequest.id == payout_id).with_for_update().execution_options(populate_existing=True)
    )
    if req is None or req.status != "APPROVED":
        return
    first_line = (error.strip().splitlines() or ["지급 실패"])[0][:500]
    _history(session, req, "FAILED", note=first_line)
    req.status, req.last_error = "FAILED", first_line


# ── 관리자: 펀디드 출금이력 (4단계) ──────────────────────────

ADMIN_STATUSES = ("REQUESTED", "APPROVED", "EXECUTED", "REJECTED", "FAILED")
# 'PENDING' = 처리 대기 (승인 대기 REQUESTED + 지급 실패 FAILED). 대회 > 양방향 거래 검토 '펀디드 출금' 탭에서 쓴다.
PENDING_STATUSES = ("REQUESTED", "FAILED")
HEDGE_FILTERS = ("HITS", "WAITING", "CLEAN")


def _admin_conditions(
    keyword: str | None, start_date: str | None, end_date: str | None, hedge: str | None = None
) -> list:
    from app.services.wallet import day_range

    pr = PayoutRequest
    cond: list = []
    if hedge and hedge.upper() in HEDGE_FILTERS:
        # 지금 양방(헤지) 점검 결과 상태로 거른다 (HITS = 다른 펀디드 계좌와 짝 있음)
        hc = payout_hedge_check.PayoutHedgeCheck
        cond.append(
            select(hc.id)
            .where(hc.payout_request_id == pr.id, hc.is_current.is_(True), hc.status == hedge.upper())
            .exists()
        )
    if keyword and keyword.strip():
        kw = f"%{keyword.strip()}%"
        nickname = func.trim(func.concat(func.coalesce(User.first_name, ""), " ", func.coalesce(User.last_name, "")))
        match = [User.email.ilike(kw), nickname.ilike(kw), User.uid.ilike(kw)]
        digits = keyword.strip()
        if digits.isdigit():
            match += [pr.mt4_login == int(digits), pr.id == int(digits)]
        cond.append(or_(*match))
    start, end = day_range(start_date, end_date)
    if start:
        cond.append(pr.created_at >= start)
    if end:
        cond.append(pr.created_at < end)
    return cond


def admin_payout_out(req: PayoutRequest, user: User | None, product_name: str | None = None) -> dict:
    out = payout_out(req, user)
    out.update(
        {
            "user_uid": user.uid if user else None,
            "product_name": product_name,
            "capital": float(req.capital),
            "balance_at_request": float(req.balance_at_request),
            "company_share": float(req.gross_profit - req.trader_share),
            "rejected_at": req.rejected_at,
            "mt4_ticket": req.mt4_ticket,
            "mt4_deducted_at": req.mt4_deducted_at,
            "last_error": req.last_error,
            "updated_at": req.updated_at,
            "payout_mode": req.payout_mode,
            "excluded_profit": float(req.excluded_profit or 0),
            "approve_note": req.approve_note,
            "info_requested_at": req.info_requested_at,
            "info_request_message": req.info_request_message,
        }
    )
    return out


async def admin_list(
    session: AsyncSession, *, keyword: str | None, status: str | None, start_date: str | None,
    end_date: str | None, page: int, size: int, hedge: str | None = None,
) -> dict:
    pr = PayoutRequest
    cond = _admin_conditions(keyword, start_date, end_date, hedge)
    if status and status.upper() in ADMIN_STATUSES:
        cond.append(pr.status == status.upper())
    elif status and status.upper() == "PENDING":
        cond.append(pr.status.in_(PENDING_STATUSES))
    base = (
        select(pr, User, Product.name)
        .join(User, User.id == pr.user_id)
        .join(TradingAccount, TradingAccount.id == pr.account_id)
        .outerjoin(Product, Product.product_id == TradingAccount.product_id)
        .where(*cond)
    )
    total = await session.scalar(
        select(func.count()).select_from(pr).join(User, User.id == pr.user_id).where(*cond)
    ) or 0
    rows = (
        await session.execute(base.order_by(pr.created_at.desc(), pr.id.desc()).offset((page - 1) * size).limit(size))
    ).tuples().all()
    news = await payout_news_check.current_summaries(session, [r.id for r, _, _ in rows])
    hedge = await payout_hedge_check.current_summaries(session, [r.id for r, _, _ in rows])
    return {
        "items": [
            {**admin_payout_out(r, u, name), "news_check": news.get(r.id), "hedge_check": hedge.get(r.id)}
            for r, u, name in rows
        ],
        "total": total, "page": page, "size": size, "pages": math.ceil(total / size) if size else 0,
    }


async def admin_summary(
    session: AsyncSession, *, keyword: str | None, start_date: str | None, end_date: str | None,
    hedge: str | None = None,
) -> dict:
    """상단 카드 (검색어·기간·양방 점검 결과만 적용, 상태 필터는 적용하지 않는다)."""
    pr = PayoutRequest
    cond = _admin_conditions(keyword, start_date, end_date, hedge)
    executed = pr.status == "EXECUTED"
    row = (
        await session.execute(
            select(
                func.count(),
                func.count().filter(pr.status.in_(("REQUESTED", "FAILED"))),
                func.count().filter(pr.status == "APPROVED"),
                func.count().filter(executed),
                func.coalesce(func.sum(pr.amount).filter(executed), 0),
                func.coalesce(func.sum(pr.gross_profit - pr.trader_share).filter(executed), 0),
                func.count().filter(pr.status == "REJECTED"),
                func.count().filter(pr.status.in_(PENDING_STATUSES), pr.info_requested_at.is_not(None)),
            )
            .select_from(pr)
            .join(User, User.id == pr.user_id)
            .where(*cond)
        )
    ).one()
    return {
        "total_count": row[0], "pending_count": row[1], "processing_count": row[2], "executed_count": row[3],
        "executed_amount": float(row[4]), "company_amount": float(row[5]), "rejected_count": row[6],
        "info_requested_count": row[7],
    }


async def admin_detail(session: AsyncSession, payout_id: int) -> dict:
    req = await session.get(PayoutRequest, payout_id)
    if req is None:
        raise AppError(404, "payout_not_found", "출금 신청을 찾을 수 없습니다.")
    user = await session.get(User, req.user_id)
    account = await session.get(TradingAccount, req.account_id)
    product = await session.get(Product, account.product_id) if account else None
    out = admin_payout_out(req, user, product.name if product else None)
    actors = {
        uid: email
        for uid, email in (
            await session.execute(
                select(User.id, User.email).where(
                    User.id.in_([x for x in (req.approved_by, req.rejected_by) if x is not None]
                                + list(await session.scalars(
                                    select(PayoutRequestHistory.actor_id).where(
                                        PayoutRequestHistory.payout_request_id == req.id,
                                        PayoutRequestHistory.actor_id.is_not(None),
                                    )
                                )))
                )
            )
        ).tuples()
    }
    history = (
        await session.scalars(
            select(PayoutRequestHistory)
            .where(PayoutRequestHistory.payout_request_id == req.id)
            .order_by(PayoutRequestHistory.created_at, PayoutRequestHistory.id)
        )
    ).all()
    out.update(
        {
            "account_status": account.status if account else None,
            "news_check": (await payout_news_check.current_summaries(session, [req.id])).get(req.id),
            "hedge_check": (await payout_hedge_check.current_summaries(session, [req.id])).get(req.id),
            "approved_by_email": actors.get(req.approved_by),
            "rejected_by_email": actors.get(req.rejected_by),
            "history": [
                {
                    "from_status": h.from_status, "to_status": h.to_status, "note": h.note,
                    "actor_email": actors.get(h.actor_id), "created_at": h.created_at,
                }
                for h in history
            ],
        }
    )
    return out
