"""계좌 간 양방향(반대 방향) 거래 점검 (2026-12-04 사용자 결정). Worker가 주기마다(기본 60초) run()을 부른다.

막으려는 것: 거의 같은 시각에 한 계좌는 매도, 다른 계좌는 매수로 진입해 한쪽이 수익을 내 챌린지를 통과하는 것.
같은 회원 계좌끼리든 다른 회원 계좌끼리든 모두 규정 위반이다 (이용약관에 명시됨).

흐름
1. 대상 = 대회가 끝나 기존 룰 최종 판정이 PASSED인 챌린지 계좌 중 아직 점검하지 않은 계좌.
2. 상대 후보 데이터 준비: 대회 기간이 겹치는 다른 챌린지 계좌 중 종료 시각 이후로 거래 내역을 받지 않은 계좌는
   MT4에서 새로 받는다 (다른 대회 계좌는 거래일 마감 때만 받으므로 마지막 날 거래가 아직 없을 수 있다).
   final_synced_at은 건드리지 않는다 (mt4_ingest.KEEP).
3. 짝 찾기: 그 계좌가 대회 기간에 진입한 거래(Buy/Sell 체결)마다, 다른 챌린지 계좌의 거래 중
   - 같은 심볼 ('.' 뒤 접미사(.ce·.ao·.cm 등)와 대소문자 무시, 2026-12-04 사용자 결정)
   - 반대 방향 (Buy ↔ Sell)
   - 진입 시각 차이 HEDGE_OPEN_WINDOW_SECONDS(기본 5초) 이내
   - 같은 수량
   가산점(기록만): 청산 시각 차이도 5초 이내(close_match), 한쪽 수익·다른 쪽 손실이 비슷한 크기(pnl_match,
   작은 쪽 ÷ 큰 쪽 ≥ HEDGE_PNL_MATCH_RATIO, 기본 0.8).
4. 연관 근거 (상대 회원마다): 같은 회원, 같은 로그인 IP(core.login_history), 추천 관계(member_relations.sponsor_id,
   서로 직접 추천인·피추천인). 출금·입금 지갑 주소는 쓰지 않는다 (사용자 결정).
5. 기록: core.hedge_checks에 계좌당 한 줄. 짝이 1건 이상이면 core.hedge_reviews(검토 건)와 hedge_review_pairs(짝)를 만든다.

6. 합격 보류 (2단계, 2026-12-04 사용자 승인): 최종 판정 PASSED는 점검이 끝나야 계좌에 반영된다
   (challenge_evaluation.apply_result가 gate()를 본다). 점검 때 계좌가 아직 CLOSED이면
   - 짝 없음 → 바로 PASSED 반영 (결과 메일·펀디드 발급은 지금과 같음)
   - 짝 있음 → 검토 건 mode = HOLD. 계좌는 CLOSED, 결과 메일·펀디드 발급 없음. 처리 목표 기한 = 3영업일(주말 제외, KST).
   이미 PASSED였던 계좌(2단계 배포 전 판정)는 mode = SHADOW로 기록만 한다.
   검토 건이 열려 있거나(OPEN·INFO_REQUESTED) 위반 확정(CONFIRMED)이면 관리자 '확인하기'로도 PASSED가 되지 않는다.

양방향 규칙만으로 시스템이 통과·탈락을 정하지 않는다. 결정은 관리자가 한다 (app.services.hedge_review).
HEDGE_CHECK_SECONDS = 0이면 점검도 보류도 하지 않는다 (지금까지처럼 바로 PASSED).
"""

import logging
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from sqlalchemy import and_, func, or_, select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.config import settings
from app.models import (
    Challenge,
    ChallengeEvaluation,
    HedgeCheck,
    HedgeReview,
    HedgeReviewHistory,
    HedgeReviewPair,
    MemberRelation,
    TradingAccount,
)
from app.services import mt4_ingest

logger = logging.getLogger(__name__)

CHALLENGE = "CHALLENGE"
# 이 기간 안에 끝난 대회 계좌만 점검한다 (배포 전 오래된 대회는 다시 보지 않는다)
LOOKBACK = timedelta(days=7)
# 한 번에 점검할 계좌 수
BATCH = 200
# 관리자 결정을 기다리는 검토 상태
OPEN_STATUSES = ("OPEN", "INFO_REQUESTED")
SHADOW, HOLD = "SHADOW", "HOLD"
# 처리 목표 기한 (영업일, 주말 제외 KST)
DEADLINE_BUSINESS_DAYS = 3
KST = ZoneInfo("Asia/Seoul")


def enabled() -> bool:
    return settings.hedge_check_seconds > 0


def deadline(start: datetime, days: int = DEADLINE_BUSINESS_DAYS) -> datetime:
    """start부터 영업일(월~금, KST) days일 뒤 같은 시각."""
    at, added = start, 0
    while added < days:
        at += timedelta(days=1)
        if at.astimezone(KST).weekday() < 5:
            added += 1
    return at


async def held_accounts(session: AsyncSession, account_ids: list[uuid.UUID]) -> set[uuid.UUID]:
    """양방향 검토로 합격이 보류 중인 계좌 (검토 대기·소명 요청 + HOLD + 계좌 CLOSED). 회원 화면 '결과 확인 중'."""
    if not account_ids:
        return set()
    rows = await session.scalars(
        select(HedgeReview.account_id)
        .join(TradingAccount, TradingAccount.id == HedgeReview.account_id)
        .where(
            HedgeReview.account_id.in_(account_ids),
            HedgeReview.mode == HOLD,
            HedgeReview.status.in_(OPEN_STATUSES),
            TradingAccount.status == "CLOSED",
        )
    )
    return set(rows.all())


async def gate(session: AsyncSession, account_id: uuid.UUID) -> str:
    """PASSED를 계좌에 반영해도 되는가. OK · WAIT(아직 점검 전) · HOLD(검토 중이거나 위반 확정)."""
    if not enabled():
        return "OK"
    checked = await session.get(HedgeCheck, account_id)
    if checked is None:
        return "WAIT"
    review = await session.scalar(select(HedgeReview).where(HedgeReview.account_id == account_id))
    if review is not None and (review.status in OPEN_STATUSES or review.status == "CONFIRMED"):
        return "HOLD"
    return "OK"


@dataclass
class Item:
    account_id: uuid.UUID
    user_id: uuid.UUID
    challenge_id: str | None
    period_start: datetime
    period_end: datetime


@dataclass
class Pair:
    mt4_order: int
    symbol: str | None
    volume: Decimal | None
    action: str
    open_time: datetime | None
    close_time: datetime | None
    profit: Decimal | None
    counter_account_id: uuid.UUID
    counter_mt4_order: int
    counter_action: str
    counter_open_time: datetime | None
    counter_close_time: datetime | None
    counter_profit: Decimal | None
    counter_user_id: uuid.UUID | None
    counter_challenge_id: str | None


def _end():
    """대회 종료 시각 (관리자가 먼저 종료했으면 그 시각)."""
    return func.least(Challenge.end_at, func.coalesce(Challenge.closed_at, Challenge.end_at))


async def pending(session: AsyncSession, now: datetime) -> list[Item]:
    """기존 룰 최종 판정이 PASSED이고 아직 점검하지 않은 챌린지 계좌."""
    a, c, ev = TradingAccount, Challenge, ChallengeEvaluation
    end = _end()
    passed = (
        select(ev.id)
        .where(ev.account_id == a.id, ev.result == "PASSED", ev.period_end >= end)
        .exists()
    )
    done = select(HedgeCheck.account_id).where(HedgeCheck.account_id == a.id).exists()
    rows = await session.execute(
        select(a.id, a.user_id, a.challenge_id, func.coalesce(c.started_at, c.start_at), end)
        .join(c, c.challenge_id == a.challenge_id)
        .where(a.tier == CHALLENGE, c.status == "CLOSED", end >= now - LOOKBACK, end <= now, passed, ~done)
        .order_by(end, a.id)
        .limit(BATCH)
    )
    return [Item(r[0], r[1], r[2], r[3], r[4]) for r in rows.all()]


# ── 상대 후보 계좌 거래 내역 새로 받기 ─────────────────────────────


async def refresh_counterparts(
    sessionmaker: async_sessionmaker[AsyncSession], items: list[Item], now: datetime
) -> tuple[int, int]:
    """대회 기간이 겹치는 다른 챌린지 계좌 중 마지막 종료 시각 이후로 받지 않은 계좌를 MT4에서 받는다. (성공, 실패)."""
    if not items:
        return 0, 0
    start = min(i.period_start for i in items)
    end = max(i.period_end for i in items)
    mine = {i.account_id for i in items}
    async with sessionmaker() as session:
        candidates = await mt4_ingest._challenge_candidates(session, now)
    due = [
        ct.target
        for ct in candidates
        if ct.target.account_id not in mine
        and (ct.period_start is None or ct.period_start <= end)
        and (ct.period_end is None or ct.period_end >= start)
        and (ct.last_synced_at is None or ct.last_synced_at < end)
    ]
    if not due:
        return 0, 0
    counts = mt4_ingest.Counts(accounts=len(due))
    await mt4_ingest._collect(sessionmaker, due, now, counts, {t.account_id: mt4_ingest.KEEP for t in due})
    return counts.ok, counts.failed + counts.unconfigured


# ── 짝 찾기 ────────────────────────────────────────────────────────

_PAIRS_SQL = text(
    """
    select t.mt4_order, t.symbol, t.volume, t.action, t.open_time, t.close_time, t.profit,
           o.account_id, o.mt4_order, o.action, o.open_time, o.close_time, o.profit,
           oa.user_id, oa.challenge_id
      from core.trading_account_trades t
      join core.trading_account_trades o
        on o.open_time between t.open_time - make_interval(secs => :window) and t.open_time + make_interval(secs => :window)
       and o.action in ('BUY', 'SELL')
       and o.action <> t.action
       and o.account_id <> t.account_id
       and o.volume = t.volume
       and lower(o.type) in ('buy', 'sell')
       and lower(split_part(o.symbol, '.', 1)) = lower(split_part(t.symbol, '.', 1))
      join core.trading_accounts oa on oa.id = o.account_id and oa.tier = 'CHALLENGE'
     where t.account_id = :account_id
       and t.action in ('BUY', 'SELL')
       and lower(t.type) in ('buy', 'sell')
       and t.open_time >= :period_start and t.open_time < :period_end
     order by t.open_time, t.mt4_order, o.account_id, o.mt4_order
    """
)


async def find_pairs(session: AsyncSession, item: Item) -> list[Pair]:
    rows = await session.execute(
        _PAIRS_SQL,
        {
            "account_id": item.account_id,
            "period_start": item.period_start,
            "period_end": item.period_end,
            "window": float(settings.hedge_open_window_seconds),
        },
    )
    return [Pair(*r) for r in rows.all()]


def _seconds(a: datetime | None, b: datetime | None) -> Decimal | None:
    if a is None or b is None:
        return None
    return Decimal(str(round(abs((a - b).total_seconds()), 3)))


def close_match(p: Pair) -> bool:
    diff = _seconds(p.close_time, p.counter_close_time)
    return diff is not None and diff <= Decimal(str(settings.hedge_close_window_seconds))


def pnl_match(p: Pair) -> bool:
    """한쪽 수익과 다른 쪽 손실이 비슷한 크기 (작은 쪽 ÷ 큰 쪽 ≥ 기준). 열린 포지션은 판단하지 않는다."""
    if p.close_time is None or p.counter_close_time is None or p.profit is None or p.counter_profit is None:
        return False
    a, b = Decimal(p.profit), Decimal(p.counter_profit)
    if a == 0 or b == 0 or (a > 0) == (b > 0):
        return False
    small, big = sorted((abs(a), abs(b)))
    return small / big >= Decimal(str(settings.hedge_pnl_match_ratio))


# ── 연관 근거 ──────────────────────────────────────────────────────


async def evidence(session: AsyncSession, user_id: uuid.UUID, others: set[uuid.UUID]) -> dict[uuid.UUID, dict]:
    """상대 회원마다 {same_user, same_ips, referral}. referral: SPONSOR(상대가 내 추천인) · SPONSORED(내가 상대의 추천인)."""
    out = {o: {"same_user": o == user_id, "same_ips": [], "referral": None} for o in others}
    rest = [o for o in others if o != user_id]
    if not rest:
        return out
    ips = await session.execute(
        text(
            """
            select o.user_id, array_agg(distinct o.ip_address order by o.ip_address)
              from core.login_history o
              join core.login_history m on m.ip_address = o.ip_address and m.user_id = :user_id
             where o.user_id = any(:others) and o.ip_address is not null and o.ip_address <> ''
             group by o.user_id
            """
        ),
        {"user_id": user_id, "others": rest},
    )
    for other, shared in ips.all():
        out[other]["same_ips"] = list(shared)[:10]
    r = MemberRelation
    rel = await session.execute(
        select(r.member_id, r.sponsor_id).where(
            or_(
                and_(r.member_id == user_id, r.sponsor_id.in_(rest)),
                and_(r.member_id.in_(rest), r.sponsor_id == user_id),
            )
        )
    )
    for member_id, sponsor_id in rel.all():
        if member_id == user_id:
            out[sponsor_id]["referral"] = "SPONSOR"
        else:
            out[member_id]["referral"] = "SPONSORED"
    return out


# ── 기록 ────────────────────────────────────────────────────────────


async def check(session: AsyncSession, item: Item, now: datetime, refreshed: tuple[int, int] = (0, 0)) -> HedgeCheck:
    """계좌 하나를 점검하고 기록한다. 계좌가 아직 CLOSED이면 짝이 있을 때 보류, 없을 때 PASSED 반영. 커밋은 부르는 쪽이 한다."""
    account = await session.get(TradingAccount, item.account_id)
    hold = account is not None and account.status == "CLOSED"
    pairs = await find_pairs(session, item)
    counter_accounts = {p.counter_account_id for p in pairs}
    record = HedgeCheck(
        account_id=item.account_id, challenge_id=item.challenge_id, user_id=item.user_id,
        period_start=item.period_start, period_end=item.period_end,
        pairs_count=len(pairs), counterpart_accounts=len(counter_accounts),
        refreshed_ok=refreshed[0], refreshed_failed=refreshed[1], checked_at=now,
    )
    if pairs:
        users = {p.counter_user_id for p in pairs if p.counter_user_id is not None}
        found = await evidence(session, item.user_id, users)
        empty = {"same_user": False, "same_ips": [], "referral": None}
        review = HedgeReview(
            account_id=item.account_id, challenge_id=item.challenge_id, user_id=item.user_id,
            status="OPEN", mode=HOLD if hold else SHADOW,
            deadline_at=deadline(now) if hold else None,
            pairs_count=len(pairs), counterpart_accounts=len(counter_accounts),
            same_user=any(e["same_user"] for e in found.values()),
            same_ip=any(e["same_ips"] for e in found.values()),
            referral=any(e["referral"] for e in found.values()),
            created_at=now, updated_at=now,
        )
        session.add(review)
        await session.flush()
        for p in pairs:
            session.add(
                HedgeReviewPair(
                    review_id=review.id, account_id=item.account_id, mt4_order=p.mt4_order,
                    counter_account_id=p.counter_account_id, counter_mt4_order=p.counter_mt4_order,
                    counter_user_id=p.counter_user_id, counter_challenge_id=p.counter_challenge_id,
                    symbol=p.symbol, volume=p.volume, action=p.action, counter_action=p.counter_action,
                    open_time=p.open_time, counter_open_time=p.counter_open_time,
                    close_time=p.close_time, counter_close_time=p.counter_close_time,
                    profit=p.profit, counter_profit=p.counter_profit,
                    open_diff_seconds=_seconds(p.open_time, p.counter_open_time) or Decimal("0"),
                    close_diff_seconds=_seconds(p.close_time, p.counter_close_time),
                    close_match=close_match(p), pnl_match=pnl_match(p),
                    evidence=found.get(p.counter_user_id, empty) if p.counter_user_id else empty,
                )
            )
        record.review_id = review.id
        session.add(
            HedgeReviewHistory(
                review_id=review.id, action="HOLD" if hold else "RECORD", to_status="OPEN",
                reason=f"짝 {len(pairs)}건 (상대 계좌 {len(counter_accounts)}개)" + ("" if hold else ", 이미 합격한 계좌라 기록만"),
                created_at=now,
            )
        )
        logger.warning(
            "양방향 거래 의심(%s): 계좌 %s 짝 %d건 (상대 계좌 %d개, 같은 회원 %s, 같은 IP %s, 추천 관계 %s)",
            review.mode, item.account_id, len(pairs), len(counter_accounts), review.same_user, review.same_ip,
            review.referral,
        )
    session.add(record)
    await session.flush()
    if hold and not pairs:
        await apply_passed(session, account)
    return record


async def apply_passed(session: AsyncSession, account: TradingAccount, admin_id: uuid.UUID | None = None) -> bool:
    """점검이 끝났거나 관리자가 '혐의 없음'을 고른 계좌: 마지막 최종 판정이 PASSED면 계좌에 반영한다 (메일·펀디드 발급)."""
    from app.services import challenge_evaluation

    if account.status != "CLOSED":
        return False
    challenge = await session.get(Challenge, account.challenge_id) if account.challenge_id else None
    if challenge is None:
        return False
    ev = ChallengeEvaluation
    last = await session.scalar(
        select(ev)
        .where(ev.account_id == account.id, ev.period_end >= _cutoff(challenge))
        .order_by(ev.created_at.desc(), ev.id.desc())
        .limit(1)
    )
    if last is None or last.result != "PASSED":
        return False
    return await challenge_evaluation.apply_result(session, account, "PASSED", admin_id)


def _cutoff(challenge: Challenge) -> datetime:
    if challenge.closed_at is not None and challenge.closed_at < challenge.end_at:
        return challenge.closed_at
    return challenge.end_at


async def run(sessionmaker: async_sessionmaker[AsyncSession], now: datetime | None = None) -> dict[str, int]:
    """Worker 주기 작업 한 번: 점검할 계좌가 있으면 상대 후보를 새로 받고 계좌마다 짝을 찾아 기록한다."""
    now = now or datetime.now(UTC)
    counts = {"checked": 0, "suspected": 0, "failed": 0}
    if not enabled():
        return counts
    async with sessionmaker() as session:
        items = await pending(session, now)
    if not items:
        return counts
    refreshed = await refresh_counterparts(sessionmaker, items, now)
    counts["refreshed"] = refreshed[0]
    for item in items:
        try:
            async with sessionmaker() as session:
                record = await check(session, item, now, refreshed)
                await session.commit()
            counts["checked"] += 1
            if record.pairs_count:
                counts["suspected"] += 1
        except Exception:
            logger.exception("양방향 거래 점검 실패: 계좌 %s — 다음 주기에 다시 시도", item.account_id)
            counts["failed"] += 1
    return counts
