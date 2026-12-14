"""펀디드 출금 양방(헤지) 거래 점검 1단계: 출금 신청 때 다른 펀디드 계좌와 반대 방향 거래 짝 찾기 (2026-12-14 사용자 결정).

- 신청 순간 `payout_hedge_checks`에 WAITING 행을 만든다 (payout.request와 같은 트랜잭션, 뉴스 거래 점검과 나란히).
- Worker 루프(PAYOUT_HEDGE_CHECK_SECONDS)가 신청 계좌와 거래 중인 다른 펀디드 계좌의 거래 수집이 신청 시각을 넘긴 뒤 점검한다.
  PAYOUT_HEDGE_CHECK_MAX_WAIT_SECONDS 안에 따라오지 않으면 그대로 점검하고 '불완전'으로 남긴다.
- 점검 기간 = 지난 지급 완료 시각(첫 출금이면 펀디드 계좌 발급 시각) ~ 신청 시각 (뉴스 거래 점검과 같음).
- 비교 상대 = 다른 펀디드 계좌만 (챌린지 계좌 제외, 같은 회원의 다른 펀디드 계좌 포함).
- 짝 기준 (챌린지 양방향 점검 app.services.hedge_check와 같음): 신청 계좌가 기간 안에 진입한 거래(Buy/Sell)마다
  같은 심볼('.' 뒤 접미사·대소문자 무시) · 반대 방향 · 진입 시각 차이 HEDGE_OPEN_WINDOW_SECONDS(5초) 이내 · 같은 수량.
  가산점(기록만): 청산 시각 차이 5초 이내(close_match), 한쪽 이익·다른 쪽 손실이 비슷한 크기(pnl_match).
- 연관 근거 (상대 회원마다): 같은 회원 · 같은 로그인 IP · 추천 관계 (hedge_check.evidence).
- 결과는 기록만 한다. 승인·거절을 막지 않고 관리자가 판단한다 (승인(전액) · 걸린 거래 수익 빼고 지급 · 거절(계좌 정지)).
  관리자는 회원에게 소명을 요청할 수 있다 (메일, 답은 1:1 문의).
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import func, or_, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.config import settings as app_settings
from app.errors import AppError
from app.models import (
    PayoutHedgeCheck,
    PayoutHedgePair,
    PayoutNewsCheck,
    PayoutNewsHit,
    PayoutRequest,
    PayoutRequestHistory,
    TradingAccount,
    TradingAccountSync,
    TradingAccountTrade,
    User,
)
from app.services import jobs

logger = logging.getLogger(__name__)

REASON_MAX = 500
MESSAGE_MAX = 2000
INFO_REQUEST_MAIL_JOB = "notify.payout_hedge_info_request"
FUNDED = "FUNDED"
# 불완전 이유에 보여 줄 상대 계좌 번호 수
LAGGING_SHOWN = 20
_ZERO = Decimal("0")


def _now() -> datetime:
    return datetime.now(UTC)


def _net(profit: Decimal | None, commission: Decimal | None, swap: Decimal | None) -> Decimal:
    return (profit or _ZERO) + (commission or _ZERO) + (swap or _ZERO)


# ── 대기 행 ──────────────────────────────────────────────────


async def create_waiting(
    session: AsyncSession, req: PayoutRequest, account: TradingAccount, *,
    admin: User | None = None, reason: str | None = None,
) -> PayoutHedgeCheck:
    """점검 대기 행을 만든다. 같은 신청의 이전 결과는 이력(is_current=false)으로 남긴다. 커밋은 호출한 쪽."""
    from app.services import payout_news_check

    await session.execute(
        update(PayoutHedgeCheck)
        .where(PayoutHedgeCheck.payout_request_id == req.id, PayoutHedgeCheck.is_current.is_(True))
        .values(is_current=False, updated_at=func.now())
    )
    check = PayoutHedgeCheck(
        payout_request_id=req.id,
        account_id=account.id,
        period_from=await payout_news_check.period_from(session, req, account),
        period_to=req.created_at,
        open_window_seconds=Decimal(str(app_settings.hedge_open_window_seconds)),
        close_window_seconds=Decimal(str(app_settings.hedge_close_window_seconds)),
        pnl_match_ratio=Decimal(str(app_settings.hedge_pnl_match_ratio)),
        status="WAITING",
        requested_by=admin.id if admin else None,
        request_reason=reason,
    )
    session.add(check)
    await session.flush()
    return check


# ── 점검 ─────────────────────────────────────────────────────


async def _lagging_counterparts(session: AsyncSession, check: PayoutHedgeCheck) -> list[int]:
    """거래 중인 다른 펀디드 계좌 중 거래 수집이 신청 시각을 아직 넘기지 않은 계좌의 MT4 번호."""
    a, s = TradingAccount, TradingAccountSync
    from app.services import challenge_order as orders

    rows = await session.scalars(
        select(a.mt4_login)
        .outerjoin(s, s.account_id == a.id)
        .where(
            a.tier == FUNDED,
            a.id != check.account_id,
            a.provision_status == orders.DONE,
            a.mt4_login.is_not(None),
            a.status.in_(orders.TRADABLE_STATUSES),
            func.coalesce(a.issued_at, a.start_at, a.created_at) <= check.period_to,
            or_(s.last_synced_at.is_(None), s.last_synced_at < check.period_to),
        )
        .order_by(a.mt4_login)
    )
    return [int(x) for x in rows.all()]


_PAIRS_SQL = text(
    """
    select t.mt4_order, t.symbol, t.volume, t.action, t.open_time, t.close_time, t.is_open,
           coalesce(t.profit, 0) + coalesce(t.commission, 0) + coalesce(t.swap, 0),
           o.account_id, oa.mt4_login, oa.status, oa.user_id, o.mt4_order, o.action, o.open_time, o.close_time,
           o.is_open, coalesce(o.profit, 0) + coalesce(o.commission, 0) + coalesce(o.swap, 0)
      from core.trading_account_trades t
      join core.trading_account_trades o
        on o.open_time between t.open_time - make_interval(secs => :window) and t.open_time + make_interval(secs => :window)
       and o.action in ('BUY', 'SELL')
       and o.action <> t.action
       and o.account_id <> t.account_id
       and o.volume = t.volume
       and lower(o.type) in ('buy', 'sell')
       and lower(split_part(o.symbol, '.', 1)) = lower(split_part(t.symbol, '.', 1))
      join core.trading_accounts oa on oa.id = o.account_id and oa.tier = 'FUNDED'
     where t.account_id = :account_id
       and t.action in ('BUY', 'SELL')
       and lower(t.type) in ('buy', 'sell')
       and t.open_time >= :period_from and t.open_time <= :period_to
     order by t.open_time, t.mt4_order, oa.mt4_login, o.mt4_order
    """
)


def _diff(a: datetime | None, b: datetime | None) -> Decimal | None:
    if a is None or b is None:
        return None
    return Decimal(str(round(abs((a - b).total_seconds()), 3)))


def _pnl_match(mine: Decimal, other: Decimal, closed: bool, ratio: Decimal) -> bool:
    """한쪽 이익과 다른 쪽 손실이 비슷한 크기 (작은 쪽 ÷ 큰 쪽 ≥ 기준). 열린 포지션은 판단하지 않는다."""
    if not closed or mine == 0 or other == 0 or (mine > 0) == (other > 0):
        return False
    small, big = sorted((abs(mine), abs(other)))
    return small / big >= ratio


async def run_check(session: AsyncSession, check: PayoutHedgeCheck, now: datetime | None = None, *, force: bool = False) -> bool:
    """점검 한 건. 거래 수집이 아직이면 False(그대로 WAITING). 커밋은 호출한 쪽."""
    from app.services import hedge_check, mt4_ingest

    now = now or _now()
    synced_at = await session.scalar(
        select(TradingAccountSync.last_synced_at).where(TradingAccountSync.account_id == check.account_id)
    )
    synced = synced_at is not None and synced_at >= check.period_to
    lagging = await _lagging_counterparts(session, check)
    waited = (now - check.created_at).total_seconds() >= app_settings.payout_hedge_check_max_wait_seconds
    if (not synced or lagging) and not waited and not force:
        return False

    reasons: list[dict] = []
    if not synced:
        reasons.append({
            "code": "TRADES_NOT_SYNCED",
            "message": "신청 시각까지의 거래 수집이 끝나기 전에 점검했습니다. 신청 직전 체결이 빠졌을 수 있습니다.",
            "synced_at": synced_at.isoformat() if synced_at else None,
        })
    if lagging:
        reasons.append({
            "code": "COUNTERPARTS_NOT_SYNCED",
            "message": "거래 수집이 신청 시각까지 따라오지 않은 다른 펀디드 계좌가 있어, 그 계좌의 최근 거래는 비교하지 못했을 수 있습니다.",
            "count": len(lagging),
            "mt4_logins": lagging[:LAGGING_SHOWN],
        })

    start, end = check.period_from, check.period_to
    t = TradingAccountTrade
    trades_count = await session.scalar(
        select(func.count()).where(
            t.account_id == check.account_id,
            t.action.in_(mt4_ingest.TRADE_ACTIONS),
            func.lower(t.type).in_(("buy", "sell")),
            t.open_time >= start,
            t.open_time <= end,
        )
    ) or 0
    rows = (
        await session.execute(
            _PAIRS_SQL,
            {"account_id": check.account_id, "period_from": start, "period_to": end,
             "window": float(check.open_window_seconds)},
        )
    ).all()

    account = await session.get(TradingAccount, check.account_id)
    counter_users = {r[11] for r in rows if r[11] is not None}
    ev = await hedge_check.evidence(session, account.user_id, counter_users) if counter_users else {}

    await session.execute(PayoutHedgePair.__table__.delete().where(PayoutHedgePair.__table__.c.check_id == check.id))
    paired: dict[int, Decimal] = {}
    counters: set = set()
    for (
        order, symbol, volume, action, open_time, close_time, is_open, net,
        c_account, c_login, c_status, c_user, c_order, c_action, c_open, c_close, c_is_open, c_net,
    ) in rows:
        close_diff = _diff(close_time, c_close) if not is_open and not c_is_open else None
        e = ev.get(c_user, {"same_user": False, "same_ips": [], "referral": None})
        session.add(
            PayoutHedgePair(
                check_id=check.id, mt4_order=order, symbol=symbol, volume=volume, action=action,
                open_time=open_time, close_time=None if is_open else close_time, is_open=bool(is_open),
                trade_profit=Decimal(net),
                counter_account_id=c_account, counter_mt4_login=c_login, counter_account_status=c_status,
                counter_user_id=c_user, counter_mt4_order=c_order, counter_action=c_action,
                counter_open_time=c_open, counter_close_time=None if c_is_open else c_close,
                counter_profit=Decimal(c_net),
                open_diff_seconds=_diff(open_time, c_open), close_diff_seconds=close_diff,
                close_match=close_diff is not None and close_diff <= check.close_window_seconds,
                pnl_match=_pnl_match(Decimal(net), Decimal(c_net), not is_open and not c_is_open, check.pnl_match_ratio),
                same_user=bool(e["same_user"]), same_ips=list(e["same_ips"]), referral=e["referral"],
            )
        )
        paired[order] = Decimal(net)
        counters.add(c_account)

    check.status = "HITS" if rows else "CLEAN"
    check.complete = not reasons
    check.incomplete_reasons = reasons
    check.trades_count = trades_count
    check.pairs_count = len(rows)
    check.paired_trades_count = len(paired)
    check.counter_accounts_count = len(counters)
    check.paired_profit = sum(paired.values(), _ZERO)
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
                select(PayoutHedgeCheck.id).where(PayoutHedgeCheck.status == "WAITING").order_by(PayoutHedgeCheck.id).limit(100)
            )
        )
    for check_id in ids:
        try:
            async with sessionmaker() as session:
                check = await session.get(PayoutHedgeCheck, check_id, with_for_update={"skip_locked": True})
                if check is None or check.status != "WAITING":
                    continue
                done = await run_check(session, check, now)
                has_hits = bool(check.pairs_count) if done else False
                await session.commit()
            if done:
                counts["checked"] += 1
                if has_hits:
                    counts["hits"] += 1
            else:
                counts["waiting"] += 1
        except Exception as exc:  # noqa: BLE001 — 한 건 실패가 다른 점검을 막지 않게
            logger.exception("양방 거래 점검 실패: 점검 %s — 다음 주기에 다시 시도", check_id)
            counts["failed"] += 1
            async with sessionmaker() as session:
                await session.execute(
                    update(PayoutHedgeCheck).where(PayoutHedgeCheck.id == check_id)
                    .values(last_error=str(exc)[:500], updated_at=func.now())
                )
                await session.commit()
    return counts


# ── '걸린 거래 수익 빼고 지급': 뉴스·양방 점검에 걸린 거래 ─────


async def current_check(session: AsyncSession, payout_id: int) -> PayoutHedgeCheck | None:
    return await session.scalar(
        select(PayoutHedgeCheck)
        .where(PayoutHedgeCheck.payout_request_id == payout_id, PayoutHedgeCheck.is_current.is_(True))
        .execution_options(populate_existing=True)
    )


async def flagged_profit(
    session: AsyncSession, news: PayoutNewsCheck | None, hedge: PayoutHedgeCheck | None
) -> Decimal:
    """뺄 금액: 뉴스 점검에 걸린 거래 + 양방 짝이 있는 거래(같은 거래는 한 번) 중 이익 난 거래의 순손익 합계.
    손실 거래로 상계하지 않는다 (2026-12-14 사용자 결정)."""
    orders: dict[int, Decimal] = {}
    if news is not None and news.status == "HITS":
        for order, profit in (
            await session.execute(
                select(PayoutNewsHit.mt4_order, func.max(PayoutNewsHit.trade_profit))
                .where(PayoutNewsHit.check_id == news.id)
                .group_by(PayoutNewsHit.mt4_order)
            )
        ).tuples().all():
            orders[order] = profit or _ZERO
    if hedge is not None and hedge.status == "HITS":
        for order, profit in (
            await session.execute(
                select(PayoutHedgePair.mt4_order, func.max(PayoutHedgePair.trade_profit))
                .where(PayoutHedgePair.check_id == hedge.id)
                .group_by(PayoutHedgePair.mt4_order)
            )
        ).tuples().all():
            orders[order] = profit or _ZERO
    return sum((p for p in orders.values() if p > 0), _ZERO)


async def exclude_preview(session: AsyncSession, req: PayoutRequest) -> dict | None:
    """'걸린 거래 수익 빼고 지급' 미리 계산. 뉴스·양방 어느 쪽도 걸린 거래가 없으면 None."""
    from app.services import payout_news_check

    news = await payout_news_check.current_check(session, req.id)
    hedge = await current_check(session, req.id)
    if not ((news and news.status == "HITS") or (hedge and hedge.status == "HITS")):
        return None
    q = payout_news_check.split_amounts(req, await flagged_profit(session, news, hedge))
    full = payout_news_check.split_amounts(req, _ZERO)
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


# ── 관리자 ───────────────────────────────────────────────────


def summary_out(check: PayoutHedgeCheck | None) -> dict | None:
    """출금 목록·상세에 붙이는 짧은 요약."""
    if check is None:
        return None
    return {
        "id": check.id,
        "status": check.status,
        "complete": check.complete,
        "paired_trades_count": check.paired_trades_count,
        "pairs_count": check.pairs_count,
        "counter_accounts_count": check.counter_accounts_count,
        "paired_profit": float(check.paired_profit or 0),
        "checked_at": check.checked_at,
    }


async def current_summaries(session: AsyncSession, payout_ids: list[int]) -> dict[int, dict]:
    if not payout_ids:
        return {}
    rows = (
        await session.scalars(
            select(PayoutHedgeCheck).where(
                PayoutHedgeCheck.payout_request_id.in_(payout_ids), PayoutHedgeCheck.is_current.is_(True)
            )
        )
    ).all()
    return {c.payout_request_id: summary_out(c) for c in rows}


def _f(value: Decimal | None) -> float | None:
    return float(value) if value is not None else None


def _check_out(
    check: PayoutHedgeCheck, pairs: list[PayoutHedgePair], emails: dict, uids: dict
) -> dict:
    return {
        **summary_out(check),
        "payout_request_id": check.payout_request_id,
        "period_from": check.period_from,
        "period_to": check.period_to,
        "open_window_seconds": float(check.open_window_seconds),
        "close_window_seconds": float(check.close_window_seconds),
        "pnl_match_ratio": float(check.pnl_match_ratio),
        "incomplete_reasons": check.incomplete_reasons or [],
        "trades_count": check.trades_count,
        "trades_synced_at": check.trades_synced_at,
        "is_current": check.is_current,
        "requested_by_email": emails.get(check.requested_by),
        "request_reason": check.request_reason,
        "last_error": check.last_error,
        "created_at": check.created_at,
        "pairs": [
            {
                "mt4_order": p.mt4_order, "symbol": p.symbol, "volume": _f(p.volume), "action": p.action,
                "open_time": p.open_time, "close_time": p.close_time, "is_open": p.is_open,
                "trade_profit": float(p.trade_profit),
                "counter_account_id": p.counter_account_id, "counter_mt4_login": p.counter_mt4_login,
                "counter_account_status": p.counter_account_status,
                "counter_user_uid": uids.get(p.counter_user_id), "counter_user_email": emails.get(p.counter_user_id),
                "counter_mt4_order": p.counter_mt4_order, "counter_action": p.counter_action,
                "counter_open_time": p.counter_open_time, "counter_close_time": p.counter_close_time,
                "counter_profit": _f(p.counter_profit),
                "open_diff_seconds": _f(p.open_diff_seconds), "close_diff_seconds": _f(p.close_diff_seconds),
                "close_match": p.close_match, "pnl_match": p.pnl_match,
                "same_user": p.same_user, "same_ips": list(p.same_ips or []), "referral": p.referral,
            }
            for p in pairs
        ],
    }


async def detail(session: AsyncSession, payout_id: int) -> dict:
    """지금 결과(짝 포함)와 이전 결과(요약만), '걸린 거래 수익 빼고 지급' 미리 계산, 소명 요청."""
    req = await session.get(PayoutRequest, payout_id, populate_existing=True)
    if req is None:
        raise AppError(404, "payout_not_found", "출금 신청을 찾을 수 없습니다.")
    checks = (
        await session.scalars(
            select(PayoutHedgeCheck)
            .where(PayoutHedgeCheck.payout_request_id == payout_id)
            .order_by(PayoutHedgeCheck.id.desc())
            .execution_options(populate_existing=True)
        )
    ).all()
    current = next((c for c in checks if c.is_current), None)
    pairs = (
        await session.scalars(
            select(PayoutHedgePair)
            .where(PayoutHedgePair.check_id == current.id)
            .order_by(PayoutHedgePair.open_time, PayoutHedgePair.mt4_order, PayoutHedgePair.counter_mt4_login,
                      PayoutHedgePair.counter_mt4_order)
        )
    ).all() if current else []
    user_ids = {c.requested_by for c in checks if c.requested_by} | {p.counter_user_id for p in pairs if p.counter_user_id}
    if req.info_requested_by:
        user_ids.add(req.info_requested_by)
    people = (
        (await session.execute(select(User.id, User.email, User.uid).where(User.id.in_(user_ids)))).tuples().all()
        if user_ids else []
    )
    emails = {i: e for i, e, _ in people}
    uids = {i: u for i, _, u in people}
    return {
        "exclude_preview": await exclude_preview(session, req),
        "payout_mode": req.payout_mode,
        "excluded_profit": float(req.excluded_profit or 0),
        "approve_note": req.approve_note,
        "info_requested_at": req.info_requested_at,
        "info_requested_by_email": emails.get(req.info_requested_by),
        "info_request_message": req.info_request_message,
        "current": _check_out(current, list(pairs), emails, uids) if current else None,
        "previous": [{**_check_out(c, [], emails, uids), "pairs": []} for c in checks if not c.is_current],
    }


async def recheck(session: AsyncSession, admin: User, payout_id: int, reason: str | None) -> dict:
    """관리자 '다시 점검': 새 결과를 만들고 이전 결과는 이력으로 남긴다. 기다리지 않고 바로 점검한다."""
    text_ = (reason or "").strip()
    if len(text_) > REASON_MAX:
        raise AppError(422, "reason_too_long", f"사유는 {REASON_MAX}자 이하로 입력해 주세요.")
    req = await session.get(PayoutRequest, payout_id, with_for_update=True)
    if req is None:
        raise AppError(404, "payout_not_found", "출금 신청을 찾을 수 없습니다.")
    account = await session.get(TradingAccount, req.account_id)
    check = await create_waiting(session, req, account, admin=admin, reason=text_ or None)
    await run_check(session, check, force=True)
    await session.commit()
    return await detail(session, payout_id)


async def request_info(session: AsyncSession, admin: User, payout_id: int, message: str | None) -> dict:
    """소명 요청: 회원에게 요청 내용 메일(payout_hedge_info_request), 답은 1:1 문의. 처리 전(REQUESTED·FAILED) 신청만.
    다시 보내면 마지막 요청 내용으로 바뀐다. 신청 상태는 바꾸지 않는다."""
    body = (message or "").strip()
    if not body:
        raise AppError(422, "message_required", "요청 내용을 입력해 주세요.")
    if len(body) > MESSAGE_MAX:
        raise AppError(422, "message_too_long", f"요청 내용은 {MESSAGE_MAX}자 이하로 입력해 주세요.")
    req = await session.get(PayoutRequest, payout_id, with_for_update=True, populate_existing=True)
    if req is None:
        raise AppError(404, "payout_not_found", "출금 신청을 찾을 수 없습니다.")
    if req.status not in ("REQUESTED", "FAILED"):
        raise AppError(409, "invalid_payout_status", f"처리가 끝난 출금 신청에는 소명을 요청할 수 없습니다 ({req.status}).")
    now = _now()
    req.info_requested_at, req.info_requested_by, req.info_request_message = now, admin.id, body
    session.add(
        PayoutRequestHistory(
            payout_request_id=req.id, from_status=req.status, to_status=req.status, actor_id=admin.id,
            note=f"양방 거래 소명 요청: {body}"[:500],
        )
    )
    await jobs.enqueue(
        session, INFO_REQUEST_MAIL_JOB, {"payout_id": req.id},
        dedupe_key=f"mail:payout-hedge-info:{req.id}:{now.isoformat()}",
        ref_type="payout_request", ref_id=str(req.id),
    )
    await session.commit()
    return await detail(session, payout_id)

