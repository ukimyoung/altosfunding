"""펀디드 뉴스 거래 점검 3단계: 출금 신청 때 뉴스 발표 전후 거래 점검 (2026-12-14 사용자 결정).

- 신청 순간 `payout_news_checks`에 WAITING 행을 만든다 (payout.request와 같은 트랜잭션).
- Worker 루프(NEWS_CHECK_SECONDS)가 그 계좌의 거래 수집이 신청 시각을 넘긴 뒤 점검한다.
  수집이 NEWS_CHECK_MAX_WAIT_SECONDS 안에 따라오지 않으면 그대로 점검하고 '불완전'으로 남긴다.
- 점검 기간 = 지난 지급 완료 시각(첫 출금이면 펀디드 계좌 발급 시각) ~ 신청 시각.
- 걸리는 조건: 관련 종목 거래의 진입 체결(open_time) 또는 청산 체결(close_time)이
  '발표 시각 − 발표 전 제한 ~ 발표 시각 + 발표 후 제한' 안 (경계 포함). 손절·익절·대기 주문 체결도 같은 열로 잡힌다.
- 종목 범위는 news_scope_symbols(심볼 '.' 앞부분)로 찾는다. 매핑이 없으면 점검하지 못하고 '불완전'.
- 결과는 기록만 한다. 승인·거절을 막지 않고 관리자가 판단한다.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import and_, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.config import settings as app_settings
from app.errors import AppError
from app.models import (
    NewsCalendarWeek,
    NewsEvent,
    NewsEventType,
    NewsScopeSymbol,
    PayoutNewsCheck,
    PayoutNewsHit,
    PayoutRequest,
    TradingAccount,
    TradingAccountSync,
    TradingAccountTrade,
    User,
)
from app.services import news_calendar as cal

logger = logging.getLogger(__name__)

REASON_MAX = 500
_ZERO = Decimal("0")


def _now() -> datetime:
    return datetime.now(UTC)


# ── 점검 기간 ────────────────────────────────────────────────


async def period_from(session: AsyncSession, req: PayoutRequest, account: TradingAccount) -> datetime:
    """이 신청 전에 끝난 마지막 지급 완료 시각. 없으면 펀디드 계좌 발급 시각."""
    last_paid = await session.scalar(
        select(func.max(PayoutRequest.executed_at)).where(
            PayoutRequest.account_id == req.account_id,
            PayoutRequest.status == "EXECUTED",
            PayoutRequest.id != req.id,
            PayoutRequest.executed_at < req.created_at,
        )
    )
    return last_paid or account.issued_at or account.start_at or account.created_at


async def create_waiting(
    session: AsyncSession, req: PayoutRequest, account: TradingAccount, *,
    admin: User | None = None, reason: str | None = None,
) -> PayoutNewsCheck:
    """점검 대기 행을 만든다. 같은 신청의 이전 결과는 이력(is_current=false)으로 남긴다. 커밋은 호출한 쪽."""
    window = await cal.get_settings(session)
    await session.execute(
        update(PayoutNewsCheck)
        .where(PayoutNewsCheck.payout_request_id == req.id, PayoutNewsCheck.is_current.is_(True))
        .values(is_current=False, updated_at=func.now())
    )
    check = PayoutNewsCheck(
        payout_request_id=req.id,
        account_id=account.id,
        period_from=await period_from(session, req, account),
        period_to=req.created_at,
        before_seconds=int(window["before_seconds"]),
        after_seconds=int(window["after_seconds"]),
        status="WAITING",
        requested_by=admin.id if admin else None,
        request_reason=reason,
    )
    session.add(check)
    await session.flush()
    return check


# ── 점검 ─────────────────────────────────────────────────────


@dataclass
class _Leg:
    trade: TradingAccountTrade
    leg: str  # OPEN | CLOSE
    at: datetime
    base: str


def _net(trade: TradingAccountTrade) -> Decimal:
    return (trade.profit or _ZERO) + (trade.commission or _ZERO) + (trade.swap or _ZERO)


def _weeks_between(start: datetime, end: datetime) -> list[date]:
    first, last = cal.week_start_of(start), cal.week_start_of(end)
    out, week = [], first
    while week <= last:
        out.append(week)
        week += timedelta(days=7)
    return out


async def _week_status(session: AsyncSession, weeks: list[date]) -> tuple[list[date], list[date]]:
    """(일정이 하나도 없는 주, 관리자 확인을 안 한 주)."""
    if not weeks:
        return [], []
    stored = {
        w.week_start: w
        for w in (await session.scalars(select(NewsCalendarWeek).where(NewsCalendarWeek.week_start.in_(weeks)))).all()
    }
    with_events = set(
        (
            await session.scalars(
                select(NewsEvent.week_start).where(NewsEvent.week_start.in_(weeks)).group_by(NewsEvent.week_start)
            )
        ).all()
    )
    empty = [w for w in weeks if w not in with_events and (stored.get(w) is None or stored[w].last_import_id is None)]
    unconfirmed = [w for w in weeks if w not in empty and (stored.get(w) is None or stored[w].confirmed_at is None)]
    return empty, unconfirmed


async def run_check(session: AsyncSession, check: PayoutNewsCheck, now: datetime | None = None, *, force: bool = False) -> bool:
    """점검 한 건. 거래 수집이 아직이면 False(그대로 WAITING). 커밋은 호출한 쪽."""
    from app.services import mt4_ingest

    now = now or _now()
    synced_at = await session.scalar(
        select(TradingAccountSync.last_synced_at).where(TradingAccountSync.account_id == check.account_id)
    )
    synced = synced_at is not None and synced_at >= check.period_to
    waited = (now - check.created_at).total_seconds() >= app_settings.news_check_max_wait_seconds
    if not synced and not waited and not force:
        return False

    start, end = check.period_from, check.period_to
    before, after = timedelta(seconds=check.before_seconds), timedelta(seconds=check.after_seconds)
    reasons: list[dict] = []
    if not synced:
        reasons.append({
            "code": "TRADES_NOT_SYNCED",
            "message": "신청 시각까지의 거래 수집이 끝나기 전에 점검했습니다. 신청 직전 체결이 빠졌을 수 있습니다.",
            "synced_at": synced_at.isoformat() if synced_at else None,
        })

    # 기간 안 체결 (진입·청산)
    t = TradingAccountTrade
    trades = (
        await session.scalars(
            select(t).where(
                t.account_id == check.account_id,
                t.action.in_(mt4_ingest.TRADE_ACTIONS),
                or_(
                    and_(t.open_time >= start, t.open_time <= end),
                    and_(t.is_open.is_(False), t.close_time >= start, t.close_time <= end),
                ),
            )
        )
    ).all()
    legs: list[_Leg] = []
    for trade in trades:
        base = cal.symbol_base(trade.symbol)
        if trade.open_time is not None and start <= trade.open_time <= end:
            legs.append(_Leg(trade, "OPEN", trade.open_time, base))
        if not trade.is_open and trade.close_time is not None and start <= trade.close_time <= end:
            legs.append(_Leg(trade, "CLOSE", trade.close_time, base))

    bases = sorted({leg.base for leg in legs if leg.base})
    scopes = {
        s.symbol_base: set(s.scope_codes or [])
        for s in (await session.scalars(select(NewsScopeSymbol).where(NewsScopeSymbol.symbol_base.in_(bases)))).all()
    } if bases else {}
    unmapped = [b for b in bases if b not in scopes]
    if unmapped:
        reasons.append({
            "code": "UNMAPPED_SYMBOLS",
            "message": "종목 매핑이 없는 종목은 점검하지 못했습니다. 뉴스 발표 일정 > 종목 매핑에 추가한 뒤 다시 점검하세요.",
            "symbols": unmapped,
        })

    # 기간에 걸친 제한 대상 발표 (시각 미정은 점검 불가)
    rows = (
        await session.execute(
            select(NewsEvent, NewsEventType)
            .join(NewsEventType, NewsEventType.id == NewsEvent.event_type_id)
            .where(
                NewsEventType.is_active.is_(True),
                NewsEvent.status == "SCHEDULED",
                NewsEvent.scheduled_at >= start - after,
                NewsEvent.scheduled_at <= end + before,
            )
            .order_by(NewsEvent.scheduled_at, NewsEvent.id)
        )
    ).tuples().all()
    events = [(e, ty) for e, ty in rows if not e.time_unknown]
    unknown = [(e, ty) for e, ty in rows if e.time_unknown and start <= e.scheduled_at <= end]
    if unknown:
        reasons.append({
            "code": "TIME_UNKNOWN_EVENTS",
            "message": "발표 시각이 정해지지 않은 일정이 있어 그 발표는 점검하지 못했습니다. 시각을 고친 뒤 다시 점검하세요.",
            "events": [{"id": e.id, "name": ty.name_ko, "date": e.scheduled_at.isoformat()} for e, ty in unknown],
        })

    empty, unconfirmed = await _week_status(session, _weeks_between(start, end))
    if empty:
        reasons.append({
            "code": "EMPTY_WEEKS",
            "message": "발표 일정을 올리지 않은 주가 있어 그 기간은 점검하지 못했습니다.",
            "weeks": [w.isoformat() for w in empty],
        })

    # 대조
    await session.execute(PayoutNewsHit.__table__.delete().where(PayoutNewsHit.__table__.c.check_id == check.id))
    hit_orders: dict[int, TradingAccountTrade] = {}
    hits = 0
    for leg in legs:
        leg_scopes = scopes.get(leg.base)
        if not leg_scopes:
            continue
        for e, ty in events:
            if ty.scope_code not in leg_scopes:
                continue
            if e.scheduled_at - before <= leg.at <= e.scheduled_at + after:
                session.add(
                    PayoutNewsHit(
                        check_id=check.id, mt4_order=leg.trade.mt4_order, symbol=leg.trade.symbol, symbol_base=leg.base,
                        trade_type=leg.trade.type, volume=leg.trade.volume, leg=leg.leg, exec_time=leg.at,
                        close_reason=leg.trade.reason if leg.leg == "CLOSE" else None, trade_profit=_net(leg.trade),
                        event_id=e.id, event_type_code=ty.code, event_name=ty.name_ko, scope_code=ty.scope_code,
                        scheduled_at=e.scheduled_at, offset_seconds=int((leg.at - e.scheduled_at).total_seconds()),
                    )
                )
                hits += 1
                hit_orders[leg.trade.mt4_order] = leg.trade

    check.status = "HITS" if hits else "CLEAN"
    check.complete = not reasons
    check.incomplete_reasons = reasons
    check.events_count = sum(1 for e, _ in events if start <= e.scheduled_at <= end)
    check.trades_count = len(trades)
    check.hit_trades_count = len(hit_orders)
    check.hits_count = hits
    check.hit_profit = sum((_net(tr) for tr in hit_orders.values()), _ZERO)
    check.unmapped_symbols = unmapped
    check.empty_weeks = empty
    check.unconfirmed_weeks = unconfirmed
    check.trades_synced_at = synced_at
    check.last_error = None
    check.checked_at = now
    check.updated_at = now
    await session.flush()
    return True


async def run(sessionmaker: async_sessionmaker[AsyncSession], now: datetime | None = None) -> dict[str, int]:
    """Worker 주기 작업 한 번: WAITING 점검을 처리한다."""
    now = now or _now()
    counts = {"checked": 0, "hits": 0, "waiting": 0, "failed": 0}
    async with sessionmaker() as session:
        ids = list(
            await session.scalars(
                select(PayoutNewsCheck.id).where(PayoutNewsCheck.status == "WAITING").order_by(PayoutNewsCheck.id).limit(100)
            )
        )
    for check_id in ids:
        try:
            async with sessionmaker() as session:
                check = await session.get(PayoutNewsCheck, check_id, with_for_update={"skip_locked": True})
                if check is None or check.status != "WAITING":
                    continue
                done = await run_check(session, check, now)
                has_hits = bool(check.hits_count) if done else False
                await session.commit()
            if done:
                counts["checked"] += 1
                if has_hits:
                    counts["hits"] += 1
            else:
                counts["waiting"] += 1
        except Exception as exc:  # noqa: BLE001 — 한 건 실패가 다른 점검을 막지 않게
            logger.exception("뉴스 거래 점검 실패: 점검 %s — 다음 주기에 다시 시도", check_id)
            counts["failed"] += 1
            async with sessionmaker() as session:
                await session.execute(
                    update(PayoutNewsCheck).where(PayoutNewsCheck.id == check_id)
                    .values(last_error=str(exc)[:500], updated_at=func.now())
                )
                await session.commit()
    return counts


# ── 관리자 ───────────────────────────────────────────────────


def summary_out(check: PayoutNewsCheck | None) -> dict | None:
    """출금 목록·상세에 붙이는 짧은 요약."""
    if check is None:
        return None
    return {
        "id": check.id,
        "status": check.status,
        "complete": check.complete,
        "hit_trades_count": check.hit_trades_count,
        "hit_profit": float(check.hit_profit or 0),
        "checked_at": check.checked_at,
    }


async def current_summaries(session: AsyncSession, payout_ids: list[int]) -> dict[int, dict]:
    if not payout_ids:
        return {}
    rows = (
        await session.scalars(
            select(PayoutNewsCheck).where(
                PayoutNewsCheck.payout_request_id.in_(payout_ids), PayoutNewsCheck.is_current.is_(True)
            )
        )
    ).all()
    return {c.payout_request_id: summary_out(c) for c in rows}


def _check_out(check: PayoutNewsCheck, hits: list[PayoutNewsHit], requested_by_email: str | None) -> dict:
    return {
        **summary_out(check),
        "payout_request_id": check.payout_request_id,
        "period_from": check.period_from,
        "period_to": check.period_to,
        "before_seconds": check.before_seconds,
        "after_seconds": check.after_seconds,
        "incomplete_reasons": check.incomplete_reasons or [],
        "events_count": check.events_count,
        "trades_count": check.trades_count,
        "hits_count": check.hits_count,
        "unmapped_symbols": check.unmapped_symbols or [],
        "empty_weeks": check.empty_weeks or [],
        "unconfirmed_weeks": check.unconfirmed_weeks or [],
        "trades_synced_at": check.trades_synced_at,
        "is_current": check.is_current,
        "requested_by_email": requested_by_email,
        "request_reason": check.request_reason,
        "last_error": check.last_error,
        "created_at": check.created_at,
        "hits": [
            {
                "mt4_order": h.mt4_order, "symbol": h.symbol, "symbol_base": h.symbol_base, "trade_type": h.trade_type,
                "volume": float(h.volume) if h.volume is not None else None, "leg": h.leg, "exec_time": h.exec_time,
                "close_reason": h.close_reason, "trade_profit": float(h.trade_profit), "event_id": h.event_id,
                "event_type_code": h.event_type_code, "event_name": h.event_name, "scope_code": h.scope_code,
                "scheduled_at": h.scheduled_at, "offset_seconds": h.offset_seconds,
            }
            for h in hits
        ],
    }


async def current_check(session: AsyncSession, payout_id: int) -> PayoutNewsCheck | None:
    return await session.scalar(
        select(PayoutNewsCheck)
        .where(PayoutNewsCheck.payout_request_id == payout_id, PayoutNewsCheck.is_current.is_(True))
        .execution_options(populate_existing=True)
    )


async def excluded_profit(session: AsyncSession, check_id: int) -> Decimal:
    """'걸린 거래 수익 빼고 지급'에서 뺄 금액: 걸린 거래(중복 없이) 중 이익 난 거래의 순손익 합계 (손실 거래로 상계하지 않음)."""
    rows = (
        await session.execute(
            select(PayoutNewsHit.mt4_order, func.max(PayoutNewsHit.trade_profit))
            .where(PayoutNewsHit.check_id == check_id)
            .group_by(PayoutNewsHit.mt4_order)
        )
    ).tuples().all()
    return sum((p for _, p in rows if p is not None and p > 0), _ZERO)


def split_amounts(req: PayoutRequest, excluded: Decimal) -> dict:
    """뺄 수익을 반영한 지급 기준 수익·트레이더 몫·실지급액 (분배율은 신청 때 값)."""
    excluded = min(max(excluded, _ZERO), req.gross_profit)
    base = req.gross_profit - excluded
    trader = (base * req.profit_split_pct / 100).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return {"excluded_profit": excluded, "payable_profit": base, "trader_share": trader, "amount": trader - req.fee}


async def exclude_preview(session: AsyncSession, req: PayoutRequest, check: PayoutNewsCheck | None) -> dict | None:
    if check is None or check.status != "HITS":
        return None
    q = split_amounts(req, await excluded_profit(session, check.id))
    full = split_amounts(req, _ZERO)
    return {
        "gross_profit": float(req.gross_profit),
        "excluded_profit": float(q["excluded_profit"]),
        "payable_profit": float(q["payable_profit"]),
        "profit_split_pct": float(req.profit_split_pct),
        "trader_share": float(q["trader_share"]),
        "amount": float(q["amount"]),
        "full_amount": float(full["amount"]),
        "available": q["amount"] > 0,
    }


async def detail(session: AsyncSession, payout_id: int) -> dict:
    """지금 결과(hits 포함)와 이전 결과(요약만) 목록, '걸린 거래 수익 빼고 지급' 미리 계산."""
    req = await session.get(PayoutRequest, payout_id)
    if req is None:
        raise AppError(404, "payout_not_found", "출금 신청을 찾을 수 없습니다.")
    checks = (
        await session.scalars(
            select(PayoutNewsCheck)
            .where(PayoutNewsCheck.payout_request_id == payout_id)
            .order_by(PayoutNewsCheck.id.desc())
            .execution_options(populate_existing=True)
        )
    ).all()
    emails = dict(
        (
            await session.execute(
                select(User.id, User.email).where(User.id.in_([c.requested_by for c in checks if c.requested_by]))
            )
        ).tuples().all()
    ) if any(c.requested_by for c in checks) else {}
    current = next((c for c in checks if c.is_current), None)
    hits = (
        await session.scalars(
            select(PayoutNewsHit)
            .where(PayoutNewsHit.check_id == current.id)
            .order_by(PayoutNewsHit.exec_time, PayoutNewsHit.mt4_order, PayoutNewsHit.id)
        )
    ).all() if current else []
    return {
        "exclude_preview": await exclude_preview(session, req, current),
        "payout_mode": req.payout_mode,
        "excluded_profit": float(req.excluded_profit or 0),
        "approve_note": req.approve_note,
        "current": _check_out(current, list(hits), emails.get(current.requested_by)) if current else None,
        "previous": [
            {**_check_out(c, [], emails.get(c.requested_by)), "hits": []} for c in checks if not c.is_current
        ],
    }


async def recheck(session: AsyncSession, admin: User, payout_id: int, reason: str | None) -> dict:
    """관리자 '다시 점검': 새 결과를 만들고 이전 결과는 이력으로 남긴다. 거래 수집이 끝났으면 바로 점검한다."""
    text = (reason or "").strip()
    if len(text) > REASON_MAX:
        raise AppError(422, "reason_too_long", f"사유는 {REASON_MAX}자 이하로 입력해 주세요.")
    req = await session.get(PayoutRequest, payout_id, with_for_update=True)
    if req is None:
        raise AppError(404, "payout_not_found", "출금 신청을 찾을 수 없습니다.")
    account = await session.get(TradingAccount, req.account_id)
    check = await create_waiting(session, req, account, admin=admin, reason=text or None)
    await run_check(session, check)
    await session.commit()
    return await detail(session, payout_id)

