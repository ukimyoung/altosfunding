"""트레이딩 룰 자동 검증. Worker가 주기마다(기본 60초) run()을 부른다.

설계: 트레이딩 룰 자동 검증 설계 제안 (2026-11-20 사용자 확정 사항).

거래일
- 거래일 = RISK_TRADING_TIMEZONE(기본 Europe/Athens = MT4 서버 시각) 날짜.
  마감 = 그 날짜 다음 날 0시 (KST 06:00 여름 / 07:00 겨울, 뉴욕 17:00과 같음).
- 마감 후 RISK_CLOSE_GRACE_SECONDS(기본 5분) 기다렸다가 결산한다 (마감 직전 청산 내역 수집 대기).

Max Drawdown
- 펀디드: 장중 실시간 판정 (2026-12-02 사용자 결정). 평가금액(미실현 포함) ≤ 기준선이면 1분·5초 감시가 바로 위반·조치.
- 챌린지: 거래일 마감 때만 판정 (2026-12-02 사용자 결정). 장중에는 기준선 아래로 내려가도 위반이 아니다. 마감 평가금액(미실현 포함, 잔고 아님) ≤ 기준선(floor)이면 위반(HARD).
- 마감 순간: 마감 직후 첫 5초 감시가 평가금액을 받아 마감 값으로 남기고(account_risk_state.close_*) 바로 판정·조치한다.
  5초 감시를 끄거나 그 사이 조회가 안 되면 일일 결산(마감 + 5분)이 스냅샷의 마감 값으로 판정한다.
- (챌린지·펀디드 공통) floor 시작 = 자본금 − DD금액. 마감 판정은 그날 올리기 전 기준선으로 하고, 판정 뒤 dd_calc_method가 EOD면
  floor = max(floor, 마감 평가금액 − DD금액), STATIC이면 고정 (INTRADAY는 장중 고점마다도 올림). 상한 없음.
- 대회 종료일은 종료 시각의 평가금액으로 같은 판정을 한다 (최종 판정 전 결산).

5초 평가금액 감시 (RISK_EQUITY_WATCH_SECONDS, 기본 5초. 0이면 끔)
- 1분 수집과 따로, 잔고 일괄 조회(POST /accounts/balances, 서버 캐시) 한 번으로 ACTIVE 계좌 평가금액을 받아
  메모리에서 펀디드 기준선·Daily Loss 한도와 비교한다. 넘은 계좌만 DB에 평가금액을 쓰고 아래 1분 감시와 같은 판정(check_account)을
  돌린다. 마감 직후 첫 조회는 모든 계좌의 마감 값을 기록하고 챌린지 Max Drawdown을 판정한다.
  감시 상태가 아직 없는 계좌는 1분 감시가 먼저 만든다.

1분 감시 (거래 가능한 ACTIVE 챌린지·펀디드 계좌, 최근 평가금액이 3분 이내인 계좌만)
- 펀디드 Max Drawdown: 평가금액 ≤ 기준선이면 위반(HARD) → FAILED + 청산·읽기 전용 + 메일.
- 펀디드 Daily Loss: 오늘 시작 잔고(전 거래일 마감 잔고) − 평가금액 ≥ 한도면 위반(HARD). 챌린지에는 적용 안 함. 장중 판정.
  마감 직후 결산 전(유예 5분)에는 마감 순간 잔고를 오늘 시작 잔고로 쓴다.

일일 마감 결산 (core.account_daily_stats)
- 마감 평가금액·잔고, 하루 손익(마감 평가금액 − 시작 평가금액), 최저·최고 평가금액,
  체결 수(그날 진입 + 청산된 매수·매도). 체결이 1건이라도 있으면 거래일로 인정.
- 챌린지 Consistency: 하루 최대 수익 ÷ 전체 순수익 > 기준이면 경고(WARN). 확정은 최종 판정에서.

대회 종료 최종 판정
- 대회 종료(관리자 조기 종료면 그 시각) 후 RISK_FINAL_DELAY_SECONDS(기본 10분)가 지나면
  남은 거래일을 종료 시각까지 결산하고 challenge_evaluation.evaluate(source=AUTO)로 판정을 한 줄 기록한다.

조치 (2단계, RISK_ENFORCE=true. false면 기록만: rule_violations.mode = SHADOW)
- Max Drawdown 위반 → 계좌 FAILED + MT4 읽기 전용 + 전량 청산 (mt4.close_all_and_lock) + 위반 안내 메일.
- 펀디드 Daily Loss 위반 → 그날만 정지: 전량 청산 + 읽기 전용, trading_halted_until = 다음 거래일 시작.
  상태는 ACTIVE 유지, 다음 거래일이 되면 감시가 읽기 전용을 푼다.
- 대회 종료 → 거래 중이던 계좌 전량 청산 + 잠금 (challenge_order.on_challenge_status_changed).
- 최종 판정(자동·관리자 확인 공통) → 계좌 상태 PASSED/FAILED + 결과 메일 (challenge_evaluation.apply_result).
- Consistency 경고(WARN)는 조치 없음. 확정은 최종 판정에서.
"""

import logging
import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy import String, and_, case, cast, func, or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.config import settings
from app.models import (
    AccountDailyStat,
    AccountRiskState,
    Challenge,
    ChallengeEvaluation,
    Product,
    Ruleset,
    RuleViolation,
    TradingAccount,
    TradingAccountEquitySnapshot,
    TradingAccountStatusHistory,
    TradingAccountSync,
    TradingAccountTrade,
    User,
)
from app.services import challenge_order as orders
from app.services import jobs
from app.services.mt4_ingest import TRADE_ACTIONS

logger = logging.getLogger(__name__)

CHALLENGE, FUNDED = "CHALLENGE", "FUNDED"
MAX_DRAWDOWN, DAILY_LOSS, CONSISTENCY = "MAX_DRAWDOWN", "DAILY_LOSS", "CONSISTENCY"
HARD, WARN = "HARD", "WARN"
VIP_GRADES = ("VIP", "VVIP")
# 자동 최종 판정 대상: 이 기간 안에 끝난 대회만 (오래된 대회를 계속 다시 보지 않도록)
FINAL_LOOKBACK = timedelta(days=7)
CENT = Decimal("0.01")


# ── 거래일 ─────────────────────────────────────────────────────────────


def zone() -> ZoneInfo:
    try:
        return ZoneInfo(settings.risk_trading_timezone or "UTC")
    except (ZoneInfoNotFoundError, ValueError):
        return ZoneInfo("UTC")


def trading_date(value: datetime) -> date:
    return value.astimezone(zone()).date()


def day_bounds(day: date) -> tuple[datetime, datetime]:
    """거래일의 시작·마감 시각 (UTC)."""
    start = datetime.combine(day, time(0, 0), tzinfo=zone())
    end = datetime.combine(day + timedelta(days=1), time(0, 0), tzinfo=zone())
    return start.astimezone(UTC), end.astimezone(UTC)


# ── 룰셋 금액 (_amt 우선, 없으면 % × 자본금) ─────────────────────────


def _amount(amt: Decimal | None, pct: Decimal | None, capital: Decimal) -> Decimal | None:
    if amt is not None and amt > 0:
        return Decimal(amt)
    if pct is not None and pct > 0:
        return (Decimal(capital) * Decimal(pct) / 100).quantize(CENT)
    return None


def dd_amount(ruleset: Ruleset | None, capital: Decimal, vip: bool) -> Decimal | None:
    if ruleset is None:
        return None
    if vip:
        return _amount(ruleset.max_dd_vip_amt, ruleset.max_dd_vip_pct, capital)
    return _amount(ruleset.max_dd_normal_amt, ruleset.max_dd_normal_pct, capital)


def daily_loss_amount(ruleset: Ruleset | None, capital: Decimal) -> Decimal | None:
    if ruleset is None:
        return None
    return _amount(ruleset.daily_loss_limit_amt, ruleset.daily_loss_limit_pct, capital)


def profit_target_amount(ruleset: Ruleset | None, capital: Decimal) -> Decimal | None:
    if ruleset is None:
        return None
    return _amount(ruleset.profit_target_amt, ruleset.profit_target_pct, capital)


def dd_method(ruleset: Ruleset | None) -> str:
    return (ruleset.dd_calc_method if ruleset else None) or "STATIC"


def ruleset_snapshot(ruleset: Ruleset | None) -> dict:
    if ruleset is None:
        return {}
    keys = (
        "id", "name", "dd_calc_method", "max_dd_normal_amt", "max_dd_normal_pct", "max_dd_vip_amt",
        "max_dd_vip_pct", "daily_loss_limit_amt", "daily_loss_limit_pct", "profit_target_amt",
        "profit_target_pct", "min_trading_days", "consistency_pct",
    )
    return {k: (str(v) if isinstance(v, Decimal) else v) for k in keys if (v := getattr(ruleset, k, None)) is not None}


# ── 계좌 묶음 ───────────────────────────────────────────────────────


@dataclass
class Target:
    account: TradingAccount
    product: Product
    ruleset: Ruleset | None
    user: User
    challenge: Challenge | None

    @property
    def capital(self) -> Decimal:
        return Decimal(self.account.capital or 0)

    @property
    def vip(self) -> bool:
        return self.user.grade in VIP_GRADES

    @property
    def period_start(self) -> datetime | None:
        if self.challenge is not None:
            return self.challenge.started_at or self.challenge.start_at
        return self.account.start_at or self.account.issued_at

    @property
    def period_end(self) -> datetime | None:
        """대회 종료 시각 (관리자 조기 종료면 그 시각). 펀디드는 없음."""
        c = self.challenge
        if c is None:
            return None
        if c.closed_at is not None and c.closed_at < c.end_at:
            return c.closed_at
        return c.end_at


def _target_query():
    a = TradingAccount
    return (
        select(a, Product, Ruleset, User, Challenge)
        .join(Product, Product.product_id == a.product_id)
        .outerjoin(Ruleset, Ruleset.id == Product.ruleset_id)
        .join(User, User.id == a.user_id)
        .outerjoin(Challenge, Challenge.challenge_id == a.challenge_id)
        .where(a.tier.in_((CHALLENGE, FUNDED)), a.provision_status == "DONE", a.mt4_login.is_not(None))
    )


async def _targets(session: AsyncSession, *conditions) -> list[Target]:
    rows = await session.execute(_target_query().where(*conditions).order_by(TradingAccount.id))
    return [Target(*row) for row in rows]


# ── 감시 상태 ───────────────────────────────────────────────────────


async def ensure_state(session: AsyncSession, t: Target, now: datetime) -> AccountRiskState:
    state = await session.get(AccountRiskState, t.account.id)
    if state is not None:
        return state
    capital = t.capital
    dd = dd_amount(t.ruleset, capital, t.vip)
    start = t.period_start or now
    # 챌린지는 자본금에서 시작. 펀디드는 감시를 시작할 때의 잔고에서 시작한다.
    base_balance = capital if t.account.tier == CHALLENGE else Decimal(t.account.balance or capital)
    base_equity = capital if t.account.tier == CHALLENGE else Decimal(t.account.equity or base_balance)
    state = AccountRiskState(
        account_id=t.account.id,
        ruleset_id=t.ruleset.id if t.ruleset else None,
        capital=capital,
        dd_amount=dd,
        dd_floor=(capital - dd) if dd is not None else None,
        peak_close_equity=None,
        current_trading_date=trading_date(min(start, now)),
        day_start_balance=base_balance,
        day_start_equity=base_equity,
    )
    session.add(state)
    await session.flush()
    return state


async def record_violation(
    session: AsyncSession,
    t: Target,
    rule_key: str,
    severity: str,
    day: date,
    observed: Decimal | None,
    limit: Decimal | None,
    detail: str,
    now: datetime,
    action: str | None = None,
) -> bool:
    """위반 한 줄 기록. 같은 계좌·룰·거래일이 이미 있으면 기록하지 않는다 (True = 새로 기록).

    action이 있으면 조치까지 하는 위반(mode ENFORCED, status ACTIONED). 없으면 기록만(SHADOW·OPEN).
    """
    stmt = (
        insert(RuleViolation)
        .values(
            account_id=t.account.id,
            challenge_id=t.account.challenge_id,
            rule_key=rule_key,
            severity=severity,
            trading_date=day,
            detected_at=now,
            observed_value=observed,
            limit_value=limit,
            detail=detail,
            ruleset_snapshot=ruleset_snapshot(t.ruleset),
            mode="ENFORCED" if action else "SHADOW",
            action=action or "NONE",
            status="ACTIONED" if action else "OPEN",
        )
        .on_conflict_do_nothing(index_elements=["account_id", "rule_key", "trading_date"])
        .returning(RuleViolation.id)
    )
    new_id = await session.scalar(stmt)
    if new_id is not None:
        logger.info(
            "룰 위반(%s) %s %s 계좌 %s (MT4 %s) %s", action or "기록만", severity, rule_key, t.account.id,
            t.account.mt4_login, detail,
        )
    return new_id is not None


async def change_status(
    session: AsyncSession, account: TradingAccount, to_status: str, action: str, reason: str,
    changed_by: uuid.UUID | None = None,
) -> None:
    """계좌 상태를 바꾸고 이력(core.trading_account_status_history)을 남긴다. 시스템 조치는 changed_by = null.
    챌린지 계좌가 PASSED로 바뀌거나 PASSED에서 빠지면 홈 통과자 띠(core.challenge_pass_feed)도 맞춘다."""
    from app.services import pass_feed

    await pass_feed.on_status_change(session, account, account.status, to_status)
    session.add(
        TradingAccountStatusHistory(
            account_id=account.id, action=action, from_status=account.status, to_status=to_status,
            reason=reason[:500], changed_by=changed_by,
        )
    )
    account.status = to_status


def _enforce() -> bool:
    return bool(settings.risk_enforce)


async def _fail_on_drawdown(
    session: AsyncSession, t: Target, equity: Decimal, floor: Decimal, at_close: bool = True
) -> None:
    """Max Drawdown 위반 조치: FAILED + 전량 청산·읽기 전용 + 안내 메일. at_close = 마감 판정(챌린지), 아니면 장중(펀디드)."""
    a = t.account
    ko = "마감 평가금액" if at_close else "평가금액"
    en = "end-of-day equity" if at_close else "equity"
    await change_status(session, a, "FAILED", "RULE_VIOLATION", f"Max Drawdown 위반: {ko} ${equity:,.2f} ≤ 기준선 ${floor:,.2f}")
    await orders.enqueue_close_all(session, a, "max drawdown")
    await jobs.enqueue(
        session, orders.VIOLATION_MAIL_JOB,
        {
            "account_id": str(a.id), "rule_key": MAX_DRAWDOWN,
            "message_en": f"Max Drawdown breached: {en} ${equity:,.2f} was at or below the limit ${floor:,.2f}",
            "message_ko": f"최대 손실 한도 위반: {ko} ${equity:,.2f}이 기준선 ${floor:,.2f} 이하",
        },
        dedupe_key=f"mail:violated:{a.id}:{MAX_DRAWDOWN}", ref_type="trading_account", ref_id=str(a.id),
    )


async def _halt_for_day(session: AsyncSession, t: Target, day: date) -> None:
    """펀디드 Daily Loss 위반 조치: 다음 거래일 시작까지 정지 (전량 청산·읽기 전용, 상태 ACTIVE 유지)."""
    t.account.trading_halted_until = day_bounds(day)[1]
    await orders.enqueue_close_all(session, t.account, "daily loss")


async def release_halts(session: AsyncSession, now: datetime) -> int:
    """하루 정지가 끝난(다음 거래일이 된) 계좌의 읽기 전용을 푼다."""
    a = TradingAccount
    rows = list(
        await session.scalars(
            select(a).where(a.trading_halted_until.is_not(None), a.trading_halted_until <= now).with_for_update()
        )
    )
    for account in rows:
        account.trading_halted_until = None
        if account.status in orders.TRADABLE_STATUSES:
            await orders.enqueue_read_only(session, account, False)
    return len(rows)


async def _has_violation(session: AsyncSession, account_id: uuid.UUID, rule_key: str) -> bool:
    v = RuleViolation
    found = await session.scalar(
        select(v.id).where(v.account_id == account_id, v.rule_key == rule_key, v.status != "DISMISSED").limit(1)
    )
    return found is not None


# ── 마감 판정 (Max Drawdown) ─────────────────────────────────────────


async def check_drawdown_at_close(
    session: AsyncSession, t: Target, state: AccountRiskState, day: date, close_equity: Decimal, now: datetime
) -> bool:
    """챌린지 Max Drawdown 마감 판정: 마감 평가금액 ≤ (그날 올리기 전) 기준선이면 위반. True = 새로 위반.
    펀디드는 장중 실시간 판정(check_account)이라 여기서 보지 않는다.

    거래 중(ACTIVE) 계좌는 FAILED + 전량 청산·읽기 전용 + 메일. 대회가 이미 끝난 계좌(최종 판정 전 결산)는
    위반만 남기고 상태는 최종 판정이 정한다.
    """
    if t.account.tier != CHALLENGE or state.dd_amount is None or state.dd_floor is None:
        return False
    floor = Decimal(state.dd_floor)
    if close_equity > floor or await _has_violation(session, t.account.id, MAX_DRAWDOWN):
        return False
    trading = t.account.status == "ACTIVE"
    action = None
    if _enforce():
        action = "CLOSE_ALL+READ_ONLY+FAILED" if trading else "FINAL_EVALUATION"
    if not await record_violation(
        session, t, MAX_DRAWDOWN, HARD, day, close_equity, floor,
        f"마감 평가금액 ${close_equity:,.2f} ≤ 기준선 ${floor:,.2f} (DD ${Decimal(state.dd_amount):,.2f})", now,
        action=action,
    ):
        return False
    if _enforce() and trading:
        await _fail_on_drawdown(session, t, close_equity, floor)
    return True


def close_due_day(state: AccountRiskState, now: datetime) -> date | None:
    """마감 순간 값을 기록할 거래일. 마감 ~ 마감 + 유예(결산 전) 사이에 아직 기록하지 않았으면 그 날."""
    day = state.current_trading_date
    if state.close_checked_date is not None and state.close_checked_date >= day:
        return None
    day_end = day_bounds(day)[1]
    if day_end <= now < day_end + timedelta(seconds=settings.risk_close_grace_seconds):
        return day
    return None


def _day_start_balance(state: AccountRiskState, today: date) -> Decimal | None:
    """Daily Loss 기준(오늘 시작 잔고). 마감 뒤 결산 전이면 마감 순간 잔고, 그것도 없으면 None(판정 안 함)."""
    if state.current_trading_date >= today:
        return Decimal(state.day_start_balance)
    if state.close_checked_date == state.current_trading_date and state.close_balance is not None:
        return Decimal(state.close_balance)
    return None


# ── 일일 마감 결산 ───────────────────────────────────────────────────


async def _close_values(
    session: AsyncSession, t: Target, start: datetime, end: datetime
) -> tuple[Decimal | None, Decimal | None, Decimal | None, Decimal | None]:
    """(마감 잔고, 마감 평가금액, 구간 최저, 구간 최고). 마감 값 = end 이전 마지막 스냅샷과 계좌 최근 값 중 늦은 값."""
    snap = TradingAccountEquitySnapshot
    last = (
        await session.execute(
            select(snap.balance, snap.equity, snap.taken_at)
            .where(snap.account_id == t.account.id, snap.taken_at <= end)
            .order_by(snap.taken_at.desc())
            .limit(1)
        )
    ).first()
    balance = equity = taken = None
    if last is not None:
        balance, equity, taken = last
    a = t.account
    if (
        a.equity is not None
        and a.equity_updated_at is not None
        and a.equity_updated_at <= end
        and (taken is None or a.equity_updated_at > taken)
    ):
        balance, equity = a.balance, a.equity
    lo, hi = (
        await session.execute(
            select(func.min(snap.equity), func.max(snap.equity)).where(
                snap.account_id == t.account.id, snap.taken_at >= start, snap.taken_at <= end
            )
        )
    ).one()
    return balance, equity, lo, hi


async def _fills(session: AsyncSession, account_id: uuid.UUID, start: datetime, end: datetime) -> int:
    """구간 안의 체결 수 = 진입한 매수·매도 + 청산한 매수·매도.
    장 마감 전 강제 청산(eod_flatten) 체결은 세지 않는다 (회원이 한 거래가 아님, 2026-12-21 사용자 결정)."""
    from app.services import eod_flatten

    t = TradingAccountTrade
    opened = case((and_(t.open_time >= start, t.open_time < end), 1), else_=0)
    closed = case(
        (and_(t.is_open.is_(False), t.close_time >= start, t.close_time < end, ~eod_flatten.forced_close_condition(t)), 1),
        else_=0,
    )
    total = await session.scalar(
        select(func.coalesce(func.sum(opened + closed), 0)).where(
            t.account_id == account_id,
            t.action.in_(TRADE_ACTIONS),
            or_(and_(t.open_time >= start, t.open_time < end), and_(t.close_time >= start, t.close_time < end)),
        )
    )
    return int(total or 0)


async def refresh_daily_fills(session: AsyncSession, account_id: uuid.UUID, times: list[datetime]) -> int:
    """이미 결산한 거래일의 체결 수·거래일 여부를 저장된 거래 내역으로 다시 센다. 바꾼 날 수.

    마감 수집이 실패(장 닫힘 등)해 거래 내역 없이 결산된 날을, 나중에 거래 내역을 받았을 때 바로잡는다 (2026-12-18).
    잔고·평가금액·손익·기준선은 평가금액 기준이라 건드리지 않는다.
    """
    days = {trading_date(at) for at in times}
    if not days:
        return 0
    stats = (
        await session.scalars(
            select(AccountDailyStat).where(
                AccountDailyStat.account_id == account_id, AccountDailyStat.trading_date.in_(sorted(days))
            )
        )
    ).all()
    changed = 0
    for s in stats:
        fills = await _fills(session, account_id, s.period_start, s.period_end)
        if fills != s.fills_count:
            logger.info(
                "일일 결산 체결 수 다시 셈: 계좌 %s %s %s → %s", account_id, s.trading_date, s.fills_count, fills
            )
            await session.execute(
                update(AccountDailyStat)
                .where(AccountDailyStat.account_id == account_id, AccountDailyStat.trading_date == s.trading_date)
                .values(fills_count=fills, is_trading_day=fills > 0)
            )
            changed += 1
    return changed


async def close_day(
    session: AsyncSession, t: Target, state: AccountRiskState, day: date, end_limit: datetime | None, now: datetime
) -> AccountDailyStat:
    day_start, day_end = day_bounds(day)
    start = max(day_start, t.period_start) if t.period_start else day_start
    end = min(day_end, end_limit) if end_limit else day_end
    end = max(end, start)
    balance, equity, lo, hi = await _close_values(session, t, start, end)
    if state.close_checked_date == day and state.close_equity is not None and end == day_end:
        # 마감 순간 기록한 값 (판정에 쓴 값과 같게)
        balance, equity = state.close_balance, state.close_equity
    close_balance = Decimal(balance) if balance is not None else Decimal(state.day_start_balance)
    close_equity = Decimal(equity) if equity is not None else Decimal(state.day_start_equity)
    lo = min(Decimal(lo), close_equity) if lo is not None else close_equity
    hi = max(Decimal(hi), close_equity) if hi is not None else close_equity
    fills = await _fills(session, t.account.id, start, end)

    # 챌린지 Max Drawdown 마감 판정 (마감 순간 이미 판정했으면 중복 기록 안 함). 기준선을 올리기 전에 비교한다.
    await check_drawdown_at_close(session, t, state, day, close_equity, now)
    floor_before = state.dd_floor
    if state.dd_amount is not None and dd_method(t.ruleset) in ("EOD", "INTRADAY"):
        candidate = close_equity - Decimal(state.dd_amount)
        state.dd_floor = max(Decimal(state.dd_floor), candidate) if state.dd_floor is not None else candidate
    state.peak_close_equity = (
        max(Decimal(state.peak_close_equity), close_equity) if state.peak_close_equity is not None else close_equity
    )
    values = {
        "period_start": start,
        "period_end": end,
        "start_balance": state.day_start_balance,
        "start_equity": state.day_start_equity,
        "close_balance": close_balance,
        "close_equity": close_equity,
        "day_pnl": close_equity - Decimal(state.day_start_equity),
        "low_equity": lo,
        "high_equity": hi,
        "fills_count": fills,
        "is_trading_day": fills > 0,
        "dd_floor_before": floor_before,
        "dd_floor_after": state.dd_floor,
        "closed_at": now,
    }
    stmt = insert(AccountDailyStat).values(account_id=t.account.id, trading_date=day, **values)
    await session.execute(stmt.on_conflict_do_update(index_elements=["account_id", "trading_date"], set_=values))
    state.day_start_balance = close_balance
    state.day_start_equity = close_equity
    state.current_trading_date = day + timedelta(days=1)
    await session.flush()

    if t.account.tier == CHALLENGE:
        await _consistency_warning(session, t, day, close_equity, now)
    return await session.get(AccountDailyStat, (t.account.id, day), populate_existing=True)


async def _consistency_warning(session: AsyncSession, t: Target, day: date, close_equity: Decimal, now: datetime) -> None:
    pct = t.ruleset.consistency_pct if t.ruleset else None
    if pct is None or pct <= 0:
        return
    total = close_equity - t.capital
    if total <= 0:
        return
    best = await session.scalar(select(func.max(AccountDailyStat.day_pnl)).where(AccountDailyStat.account_id == t.account.id))
    if best is None or best <= 0:
        return
    ratio = (Decimal(best) / total * 100).quantize(CENT)
    if ratio > Decimal(pct):
        await record_violation(
            session, t, CONSISTENCY, WARN, day, ratio, Decimal(pct),
            f"하루 최대 수익 ${Decimal(best):,.2f} / 전체 순수익 ${total:,.2f} = {ratio}% (기준 {pct}%, 종료 때 확정)",
            now,
        )


def _ingest_delay() -> timedelta:
    return timedelta(seconds=max(0, settings.mt4_challenge_ingest_delay_seconds))


async def _challenge_synced_at(session: AsyncSession, t: Target) -> datetime | None:
    """챌린지 계좌 거래 내역을 마지막으로 MT4에서 받은 시각."""
    return await session.scalar(
        select(TradingAccountSync.last_synced_at).where(TradingAccountSync.account_id == t.account.id)
    )


async def close_due_days(
    session: AsyncSession, t: Target, state: AccountRiskState, now: datetime, until: datetime | None = None
) -> int:
    """마감이 지난 거래일을 차례로 결산한다.

    until이 없으면(1분 감시) 마감 + 유예 시간이 지난 날까지. until이 있으면(최종 판정) 그 시각 전에 시작한
    날을 모두 결산하고 마지막 날은 until에서 자른다.
    """
    grace = timedelta(seconds=settings.risk_close_grace_seconds)
    # 챌린지 거래 내역은 마감 뒤에만 받으므로(mt4_ingest.run_challenge) 그날 마감 뒤에 받은 계좌만 결산한다.
    synced_at = await _challenge_synced_at(session, t) if t.account.tier == CHALLENGE and until is None else None
    closed = 0
    while True:
        day = state.current_trading_date
        day_start, day_end = day_bounds(day)
        if until is None:
            if day_end + grace > now:
                break
            if t.account.tier == CHALLENGE and (synced_at is None or synced_at < day_end + _ingest_delay()):
                break
            await close_day(session, t, state, day, None, now)
        else:
            if day_start >= until:
                break
            await close_day(session, t, state, day, until, now)
        closed += 1
    return closed


# ── 1분 감시 ────────────────────────────────────────────────────────


async def check_account(session: AsyncSession, t: Target, now: datetime) -> dict[str, int]:
    counts = {"checked": 0, "violations": 0, "days_closed": 0}
    state = await ensure_state(session, t, now)
    counts["days_closed"] = await close_due_days(session, t, state, now)
    a = t.account
    if a.status != "ACTIVE":  # 결산 중 Max Drawdown 마감 판정으로 탈락
        counts["violations"] += 1
        await session.flush()
        return counts
    max_age = timedelta(seconds=settings.risk_equity_max_age_seconds)
    if a.equity is None or a.equity_updated_at is None or a.equity_updated_at < now - max_age:
        return counts  # 수집이 늦은 계좌는 오래된 값으로 판정하지 않는다
    equity = Decimal(a.equity)
    state.last_equity = equity
    state.last_checked_at = now
    counts["checked"] = 1
    today = trading_date(now)

    # INTRADAY 방식은 장중 고점에 맞춰 기준선을 올린다
    if state.dd_amount is not None and state.dd_floor is not None and dd_method(t.ruleset) == "INTRADAY":
        state.dd_floor = max(Decimal(state.dd_floor), equity - Decimal(state.dd_amount))
    # Max Drawdown 장중 판정은 펀디드만 (챌린지는 마감 판정)
    floor = state.dd_floor
    if (
        a.tier == FUNDED
        and state.dd_amount is not None
        and floor is not None
        and equity <= Decimal(floor)
        and not await _has_violation(session, a.id, MAX_DRAWDOWN)
        and await record_violation(
            session, t, MAX_DRAWDOWN, HARD, today, equity, Decimal(floor),
            f"평가금액 ${equity:,.2f} ≤ 기준선 ${Decimal(floor):,.2f} (DD ${Decimal(state.dd_amount):,.2f})", now,
            action="CLOSE_ALL+READ_ONLY+FAILED" if _enforce() else None,
        )
    ):
        counts["violations"] += 1
        if _enforce():
            await _fail_on_drawdown(session, t, equity, Decimal(floor), at_close=False)
            await session.flush()
            return counts

    halted = a.trading_halted_until is not None and a.trading_halted_until > now
    start_balance = _day_start_balance(state, today)
    if a.tier == FUNDED and not halted and start_balance is not None:
        limit = daily_loss_amount(t.ruleset, t.capital)
        if limit is not None:
            loss = start_balance - equity
            if loss >= limit and await record_violation(
                session, t, DAILY_LOSS, HARD, today, loss, limit,
                f"오늘 손실 ${loss:,.2f} ≥ 한도 ${limit:,.2f} (시작 잔고 ${start_balance:,.2f})", now,
                action="CLOSE_ALL+READ_ONLY_DAY" if _enforce() else None,
            ):
                counts["violations"] += 1
                if _enforce():
                    await _halt_for_day(session, t, today)
    await session.flush()
    return counts


async def monitor(session: AsyncSession, now: datetime) -> dict[str, int]:
    counts = {"checked": 0, "violations": 0, "days_closed": 0, "failed": 0, "released": 0}
    if _enforce():
        counts["released"] = await release_halts(session, now)
    for t in await _targets(session, TradingAccount.status == "ACTIVE"):
        try:
            async with session.begin_nested():
                result = await check_account(session, t, now)
            for k, v in result.items():
                counts[k] += v
        except Exception:
            logger.exception("룰 감시 실패: 계좌 %s", t.account.id)
            counts["failed"] += 1
    return counts


# ── 5초 평가금액 감시 ───────────────────────────────────────────────


def needs_check(t: Target, state: AccountRiskState, equity: Decimal, now: datetime) -> bool:
    """메모리 비교: 이 평가금액으로 판정(DB 쓰기)이 필요한가."""
    a = t.account
    if state.dd_amount is not None and state.dd_floor is not None:
        # 펀디드는 장중 실시간 판정 (챌린지는 마감 때 판정)
        if a.tier == FUNDED and equity <= Decimal(state.dd_floor):
            return True
        # INTRADAY는 장중 고점마다 기준선을 올린다
        if dd_method(t.ruleset) == "INTRADAY" and equity - Decimal(state.dd_amount) > Decimal(state.dd_floor):
            return True
    halted = a.trading_halted_until is not None and a.trading_halted_until > now
    start_balance = _day_start_balance(state, trading_date(now))
    if a.tier == FUNDED and not halted and start_balance is not None:
        limit = daily_loss_amount(t.ruleset, t.capital)
        if limit is not None and start_balance - equity >= limit:
            return True
    return False


# live(펀디드) 일괄 조회 연속 실패 수·경고 메일 상태 (Worker 프로세스 안)
_live_watch = {"failures": 0, "alerted": False, "since": None}


def risk_room(t: Target, state: AccountRiskState | None, now: datetime) -> Decimal | None:
    """마지막으로 아는 평가금액이 Max Drawdown 기준선·Daily Loss 한도까지 남은 여유 (초기 자본 대비 비율).
    작을수록 위험하다. 평가금액을 모르면 None (가장 먼저 봐야 할 계좌), 볼 한도가 없으면 매우 큰 값."""
    if state is None or t.account.equity is None:
        return None
    equity = Decimal(t.account.equity)
    rooms: list[Decimal] = []
    if state.dd_floor is not None:
        rooms.append(equity - Decimal(state.dd_floor))
    start_balance = _day_start_balance(state, trading_date(now))
    limit = daily_loss_amount(t.ruleset, t.capital) if t.account.tier == FUNDED else None
    if start_balance is not None and limit is not None:
        rooms.append(limit - (start_balance - equity))
    if not rooms:
        return Decimal("1e9")
    room = min(rooms)
    return room / t.capital if t.capital > 0 else room


def by_risk(targets: list[Target], states: dict, now: datetime) -> list[Target]:
    """한도에 가까운(위험한) 계좌부터. 평가금액을 모르는 계좌가 맨 앞."""
    def key(t: Target):
        room = risk_room(t, states.get(t.account.id), now)
        return (room is not None, room if room is not None else Decimal(0), int(t.account.mt4_login))
    return sorted(targets, key=key)


async def _live_watch_fallback(
    sessionmaker: async_sessionmaker[AsyncSession], client, logins: list[int], balances: dict[int, dict],
    errors: list, now: datetime,
) -> dict[int, dict]:
    """live(펀디드) 일괄 조회가 연속 RISK_LIVE_WATCH_FALLBACK_AFTER(기본 3)번 실패하면 펀디드 Max Drawdown·Daily Loss 감시가
    비지 않도록 계좌별 조회(GET …/{login}/balance)로 받고, 처음 한 번 관리자에게 경고 메일을 보낸다 (2026-12-17 사용자 결정).
    펀디드 계좌가 계속 늘어나므로 계좌별 조회는 5초마다 RISK_LIVE_WATCH_FALLBACK_MAX(기본 20)개까지만 한다.
    logins는 위험한 순(by_risk)으로 넘겨야 한도에 가까운 계좌부터 본다.
    demo(챌린지)는 장중 판정이 없어 보완하지 않는다."""
    from app.services import mt4, ops_alert

    limit = settings.risk_live_watch_fallback_after
    if not errors:
        if _live_watch["alerted"]:
            logger.warning("펀디드 평가금액 일괄 조회 복구 (연속 실패 %s번 뒤)", _live_watch["failures"])
            since = _live_watch["since"]
            await ops_alert.send(
                sessionmaker,
                title="펀디드 평가금액 일괄 조회 복구",
                detail=(
                    f"MT4 live 서버의 잔고 일괄 조회가 다시 성공했습니다. 연속 실패 {_live_watch['failures']}번"
                    + (f", {ops_alert.kst_text(since)}부터" if since else "")
                    + ". 계좌별 보완 조회를 멈추고 평소처럼 5초마다 일괄 조회합니다."
                ),
                now=now,
            )
        _live_watch.update(failures=0, alerted=False, since=None)
        return balances
    _live_watch["failures"] += 1
    if _live_watch["since"] is None:
        _live_watch["since"] = now
    if limit <= 0 or _live_watch["failures"] < limit:
        return balances
    missing = [x for x in logins if x not in balances]
    cap = settings.risk_live_watch_fallback_max
    picked = missing[:cap] if cap > 0 else missing
    skipped = len(missing) - len(picked)
    fetched = dict(balances)
    failed: list[str] = []
    for login in picked:
        try:
            data = await client.balance(login)
        except mt4.Mt4Error as exc:
            failed.append(f"{login}: {exc}")
            continue
        if data:
            fetched[login] = data
    logger.warning(
        "펀디드 평가금액 일괄 조회 연속 %s번 실패 → 한도에 가까운 계좌부터 계좌별로 다시 조회 (%s/%s개 받음, %s개 이번엔 못 봄): %s",
        _live_watch["failures"], len(fetched) - len(balances), len(picked), skipped, errors[-1],
    )
    if not _live_watch["alerted"]:
        _live_watch["alerted"] = True
        await ops_alert.send(
            sessionmaker,
            title="펀디드 평가금액 일괄 조회 연속 실패",
            detail=(
                f"5초 평가금액 감시의 MT4 live 잔고 일괄 조회가 연속 {_live_watch['failures']}번 실패했습니다. "
                f"펀디드 Max Drawdown·Daily Loss 감시가 비지 않도록 한도에 가까운 계좌부터 5초마다 최대 {len(picked)}개씩 "
                f"계좌별로 다시 조회하고 있습니다 ({len(fetched) - len(balances)}/{len(picked)}개 받음"
                + (f", 나머지 {skipped}개는 일괄 조회가 복구될 때까지 감시가 비므로 확인이 필요합니다" if skipped else "")
                + ").\n"
                f"마지막 오류: {errors[-1]}"
                + (f"\n계좌별 조회도 실패: {'; '.join(failed[:5])}" if failed else "")
            ),
            now=now,
        )
    return fetched


async def watch_equity(sessionmaker: async_sessionmaker[AsyncSession], now: datetime | None = None) -> dict[str, int]:
    """Worker 5초 주기: 평가금액만 일괄 조회해 기준선을 넘은 계좌를 바로 판정한다."""
    from app.services import mt4, mt4_ingest

    now = now or datetime.now(UTC)
    counts = {"accounts": 0, "fetched": 0, "checked": 0, "violations": 0, "closes": 0, "saved": 0, "failed": 0}
    async with sessionmaker() as session:
        targets = await _targets(session, TradingAccount.status == "ACTIVE")
        ids = [t.account.id for t in targets]
        states = (
            {s.account_id: s for s in await session.scalars(select(AccountRiskState).where(AccountRiskState.account_id.in_(ids)))}
            if ids else {}
        )
    # 감시 상태(기준선)가 있는 계좌만. 처음 보는 계좌는 1분 감시가 상태를 만든 뒤부터 본다.
    targets = [t for t in targets if t.account.id in states]
    counts["accounts"] = len(targets)
    if not targets:
        return counts

    by_server: dict[str, list[Target]] = {}
    for t in targets:
        by_server.setdefault(t.account.mt4_server, []).append(t)
    due: list[tuple[Target, dict, date | None]] = []
    # 챌린지 잔고·평가금액은 1분 수집 대신 이 일괄 조회 값을 1분마다 저장한다 (목록·Leaderboard·마감 값)
    to_save: list[tuple[uuid.UUID, dict]] = []
    for server, group in by_server.items():
        client = mt4.client_for(server)
        if not client.base_url or not client.api_key:
            continue
        if server == mt4.LIVE:
            group = by_risk(group, states, now)
        logins = [int(t.account.mt4_login) for t in group]
        errors: list[mt4.Mt4Error] = []
        async with client:
            balances = await mt4_ingest._balances(client, logins, errors=errors, on_fail="이번 5초 조회 건너뜀")
            if server == mt4.LIVE:
                balances = await _live_watch_fallback(sessionmaker, client, logins, balances, errors, now)
        for t in group:
            data = balances.get(int(t.account.mt4_login))
            equity = mt4_ingest._dec(data.get("equity")) if data else None
            if equity is None:
                continue
            counts["fetched"] += 1
            # 마감 직후 첫 조회는 모든 계좌의 마감 값을 남기고 Max Drawdown을 판정한다
            close_day_ = close_due_day(states[t.account.id], now)
            if close_day_ is not None or needs_check(t, states[t.account.id], equity, now):
                due.append((t, data, close_day_))
            elif t.account.tier == CHALLENGE and mt4_ingest.equity_save_due(t.account.equity_updated_at, now):
                to_save.append((t.account.id, data))
    if to_save:
        async with sessionmaker() as session:
            counts["saved"] = await mt4_ingest.save_equity_batch(session, to_save, now)
            await session.commit()
    if not due:
        return counts

    async with sessionmaker() as session:
        for t, data, close_day_ in due:
            try:
                async with session.begin_nested():
                    await session.execute(
                        update(TradingAccount)
                        .where(TradingAccount.id == t.account.id)
                        .values(
                            balance=mt4_ingest._dec(data.get("balance"), Decimal(t.account.balance or 0)),
                            equity=mt4_ingest._dec(data.get("equity")),
                            equity_updated_at=now,
                            updated_at=TradingAccount.updated_at,
                        )
                    )
                    fresh = await _targets(session, TradingAccount.id == t.account.id, TradingAccount.status == "ACTIVE")
                    if not fresh:
                        continue
                    await session.refresh(fresh[0].account)
                    if close_day_ is not None:
                        state = await ensure_state(session, fresh[0], now)
                        await session.refresh(state)
                        if close_due_day(state, now) == close_day_:
                            equity = mt4_ingest._dec(data.get("equity"))
                            state.close_checked_date = close_day_
                            state.close_balance = mt4_ingest._dec(data.get("balance"), equity)
                            state.close_equity = equity
                            counts["closes"] += 1
                            if await check_drawdown_at_close(session, fresh[0], state, close_day_, equity, now):
                                counts["violations"] += 1
                            await session.flush()
                            if fresh[0].account.status != "ACTIVE":
                                continue
                    result = await check_account(session, fresh[0], now)
                counts["checked"] += result["checked"]
                counts["violations"] += result["violations"]
            except Exception:
                logger.exception("5초 평가금액 감시 실패: 계좌 %s", t.account.id)
                counts["failed"] += 1
        await session.commit()
    return counts


# ── 대회 종료 자동 최종 판정 ───────────────────────────────────────


async def finalize(session: AsyncSession, now: datetime) -> dict[str, int]:
    from app.services import challenge_evaluation

    counts = {"evaluated": 0, "failed": 0}
    delay = timedelta(seconds=settings.risk_final_delay_seconds)
    end = func.least(Challenge.end_at, func.coalesce(Challenge.closed_at, Challenge.end_at))
    has_auto = (
        select(ChallengeEvaluation.id)
        .where(ChallengeEvaluation.account_id == TradingAccount.id, ChallengeEvaluation.source == "AUTO")
        .exists()
    )
    # 종료·청산 뒤 거래 내역을 다 받은 계좌만 (mt4_ingest.run_challenge가 final_synced_at을 남긴다)
    synced = (
        select(TradingAccountSync.account_id)
        .where(TradingAccountSync.account_id == TradingAccount.id, TradingAccountSync.final_synced_at.is_not(None))
        .exists()
    )
    targets = await _targets(
        session,
        TradingAccount.tier == CHALLENGE,
        Challenge.status == "CLOSED",
        end <= now - delay,
        end >= now - FINAL_LOOKBACK,
        ~has_auto,
        synced,
    )
    for t in targets:
        try:
            async with session.begin_nested():
                state = await ensure_state(session, t, now)
                await close_due_days(session, t, state, now, until=t.period_end)
                await challenge_evaluation.evaluate(session, t.account.id, None, now, source="AUTO")
            counts["evaluated"] += 1
        except Exception:
            logger.exception("자동 최종 판정 실패: 계좌 %s — 다음 주기에 다시 시도", t.account.id)
            counts["failed"] += 1
    return counts


async def run(sessionmaker: async_sessionmaker[AsyncSession], now: datetime | None = None) -> dict[str, int]:
    """Worker 주기 작업 한 번: 1분 감시(+ 마감 결산) → 대회 종료 자동 판정."""
    now = now or datetime.now(UTC)
    async with sessionmaker() as session:
        counts = await monitor(session, now)
        await session.commit()
        final = await finalize(session, now)
        await session.commit()
    counts["evaluated"] = final["evaluated"]
    counts["failed"] += final["failed"]
    return counts


# ── 관리자 조회 ─────────────────────────────────────────────────────


async def daily_stats(session: AsyncSession, account_id: uuid.UUID) -> list[AccountDailyStat]:
    rows = await session.scalars(
        select(AccountDailyStat).where(AccountDailyStat.account_id == account_id).order_by(AccountDailyStat.trading_date)
    )
    return list(rows)


async def violations_of(session: AsyncSession, account_id: uuid.UUID) -> list[RuleViolation]:
    rows = await session.scalars(
        select(RuleViolation).where(RuleViolation.account_id == account_id).order_by(RuleViolation.detected_at)
    )
    return list(rows)


async def list_violations(
    session: AsyncSession,
    *,
    rule_key: str | None,
    severity: str | None,
    status: str | None,
    tier: str | None,
    keyword: str | None,
    page: int,
    size: int,
) -> tuple[list[dict], int]:
    v, a = RuleViolation, TradingAccount
    query = select(v, a.mt4_login, a.tier, User.email).join(a, a.id == v.account_id).join(User, User.id == a.user_id)
    if rule_key:
        query = query.where(v.rule_key == rule_key.upper())
    if severity:
        query = query.where(v.severity == severity.upper())
    if status:
        query = query.where(v.status == status.upper())
    if tier:
        query = query.where(a.tier == tier.upper())
    if keyword:
        like = f"%{keyword.strip()}%"
        query = query.where(or_(User.email.ilike(like), cast(a.mt4_login, String).ilike(like)))
    total = await session.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = await session.execute(query.order_by(v.detected_at.desc(), v.id.desc()).offset((page - 1) * size).limit(size))
    items = [
        {**violation_out(row[0]), "mt4_login": row.mt4_login, "tier": row.tier, "email": row.email}
        for row in rows
    ]
    return items, total


def violation_out(v: RuleViolation) -> dict:
    return {
        "id": v.id,
        "account_id": str(v.account_id),
        "challenge_id": v.challenge_id,
        "rule_key": v.rule_key,
        "severity": v.severity,
        "trading_date": v.trading_date,
        "detected_at": v.detected_at,
        "observed_value": float(v.observed_value) if v.observed_value is not None else None,
        "limit_value": float(v.limit_value) if v.limit_value is not None else None,
        "detail": v.detail,
        "mode": v.mode,
        "action": v.action,
        "status": v.status,
    }
