"""MT4 거래 내역·잔고(equity) 수집. Worker가 주기마다(기본 60초) 부른다.

기존 서버(altos_funding_backend/app/domains/trading/sync_service.py)와 같은 API·같은 저장 기준을 쓰되,
계좌 50개씩 돌려 가며 받던 방식 대신 매 주기 대상 계좌 전체를 동시에(기본 10개씩)조회한다.

대상 계좌
- 발급이 끝났고(provision DONE) MT4 번호가 있는 계좌 중 거래 가능 상태(ACTIVE)인 계좌
- ACTIVE를 벗어난 계좌(대회 종료·비활성·정지 등)는 처음 본 뒤 MT4_INGEST_AFTER_CLOSE_SECONDS(기본 30분) 동안
  더 수집해 종료 청산 내역까지 받고 멈춘다 (trading_account_sync.final_synced_at). 다시 ACTIVE가 되면 이어서 수집한다.
- 대회 시작 전(PENDING) 계좌는 거래가 잠겨 있어 수집하지 않는다.
- 데모(DEMO) 계좌는 수집하지 않는다. 거래 내역·잔고는 사용자가 MT4 터미널에서 직접 확인한다 (사용자 결정 2026-12-02).

계좌 하나 처리
1. 조회 기간: 마지막으로 받은 청산 시각 − 겹침 구간(기본 1시간) ~ 지금 + 1일. 처음이면 MT4 계좌 생성 시각부터.
   기간은 MT4 서버 시간대(MT4_SERVER_TIMEZONE, 기본 Europe/Athens) 시각 문자열로 보낸다 (기존 서버와 같음).
2. GET /api/mt4/accounts/{login}/orders/all: 기간 안에 청산된 주문 + 지금 열린 포지션.
3. core.trading_account_trades에 (계좌, MT4 주문번호) 기준으로 덮어쓴다 → 몇 번을 다시 받아도 중복 없음.
   열린 포지션은 is_open = true, 청산되면 같은 행이 청산 값으로 바뀐다. 응답에서 사라진 열린 포지션 행은 지운다.
4. 잔고·평가금액: 서버별 POST /api/mt4/accounts/balances로 한 번에 받고, 빠진 계좌만 GET …/{login}/balance.
   최신 값은 trading_accounts.balance·equity…에, 이력은 MT4_EQUITY_SNAPSHOT_SECONDS(기본 5분) 간격으로 쌓는다.
5. 실패하면 커서를 그대로 두고 trading_account_sync에 오류·연속 실패 수를 남긴다 → 다음 주기에 같은 기간부터 다시 받는다.

손실 한도·수익 목표 자동 판정과 위반 시 잠금·청산은 이번 범위가 아니다 (사용자 결정 2026-11-19).

챌린지 계좌 (2026-12-02 사용자 결정: MT4 API 호출 줄이기)
- 위 1분 수집(run)은 펀디드 계좌만 한다. 챌린지는 run_challenge가 아래 시점이 지난 뒤에만 받는다.
  · 거래일 마감(MT4 서버 자정) + MT4_CHALLENGE_INGEST_DELAY_SECONDS(기본 60초) — 일일 결산 전에
  · 대회 종료(조기 종료면 그 시각) + 같은 시간 — 최종 판정 전에
  · 전량 청산 작업(mt4.close_all_and_lock)이 끝난 뒤 + 같은 시간 — 위반·종료 청산 내역
- 대회가 끝나 거래할 수 없게 된 계좌는 종료 후 수집과 청산 뒤 수집을 마치면 final_synced_at을 남기고 멈춘다.
  일일 결산(trading_rules.close_due_days)과 최종 판정(finalize)은 이 수집이 끝난 계좌만 진행한다.
- 잔고·평가금액은 5초 평가금액 감시가 이미 받는 일괄 조회 값을 1분마다 저장한다(save_equity_batch, 추가 호출 없음).
- MT4 demo 429 대책 (2026-12-17 사용자 결정): 마감 직후 106계좌를 동시 10개로 한꺼번에 받다가 demo 서버가 느려지고 429가 났다.
  · 동시 MT4_CHALLENGE_INGEST_CONCURRENCY(기본 3)개, demo 대량 수집 속도 MT4_DEMO_MAX_RPS(기본 초당 2건, mt4.bulk)
  · 끝난 대회 계좌(최종 판정용)부터 받고, 진행 중 대회 계좌(일일 결산용)는 그 뒤에
  · 429·503·응답 없음이면 demo 대량 수집만 쉬고(MT4_DEMO_COOLDOWN_SECONDS), 그 계좌는 대기열 맨 뒤로 보내 한 번 더 받는다
  · 그래도 실패한 계좌는 2·4·6…분 + 계좌마다 0~59초 뒤에 다시 (같은 때 몰리지 않게)
  · 받아야 할 시점에서 MT4_CHALLENGE_INGEST_WARN_MINUTES(기본 45분)가 지나도 못 받으면 경고 로그·관리자 메일(ops_alert)
- 웹 Details·백오피스 '새로 받기'는 refresh_account로 그 계좌만 바로 받는다.

펀디드 계좌 누적 대비 (2026-12-17 사용자 결정: 펀디드는 종료일 없이 하루 약 10개씩 늘어난다)
- 1분 수집은 서버별 잔고 일괄 조회(100계좌당 1회)로 잔고·평가금액·증거금·크레딧을 받아, 지난번 거래 내역을 받을 때
  (trading_account_sync.last_balance_key)와 같은 계좌는 orders/all을 부르지 않는다. 열린 포지션이 있으면 평가금액이
  계속 바뀌므로 매분 받고, 거래가 없는 계좌는 잔고만 저장한다. 이때도 last_synced_at은 지금으로 남긴다
  (거래가 없었다는 확인이므로 출금 점검이 기다리지 않는다). MT4_INGEST_CHANGED_ONLY=false면 예전처럼 전부 매분.
- 거래일 마감(MT4 서버 자정) 뒤 첫 수집은 모든 계좌의 거래 내역을 받는다 (하루 1회 전체 확인).
- live 대량 수집은 MT4_LIVE_MAX_RPS(기본 초당 5건)를 지키고 429면 MT4_LIVE_COOLDOWN_SECONDS 쉰다 (mt4.bulk).
  5초 평가금액 감시·잠금·청산·출금은 기다리지 않는다.
- 수익 출금 신청 때 그 계좌는 payout.request가 refresh_account로 바로 받는다 (거래일 수·뉴스·양방 점검 전에).
"""

import asyncio
import logging
import uuid
from collections import deque
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from decimal import Decimal, InvalidOperation
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy import and_, delete, func, or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.config import settings
from app.models import TradingAccount, TradingAccountEquitySnapshot, TradingAccountSync, TradingAccountTrade
from app.services import challenge_order as orders
from app.services import market_hours, mt4

logger = logging.getLogger(__name__)

# MT4 order type → 화면용 구분 (기존 서버와 같은 기준: 문자열에 Buy/Sell/Balance/Credit이 들어 있는지)
BUY, SELL, BALANCE, CREDIT, OTHER = "BUY", "SELL", "BALANCE", "CREDIT", "OTHER"
TRADE_ACTIONS = (BUY, SELL)
# 대회 시작 전 계좌 상태 (거래 잠금 상태라 수집하지 않는다)
ACCOUNT_PENDING = "PENDING"
# 수집하지 않는 계좌 등급 (데모 계좌는 MT4 터미널에서 직접 확인)
SKIP_TIERS = ("DEMO",)
# 챌린지 계좌는 1분 수집에서 빼고 마감·종료·청산 뒤에만 받는다 (run_challenge)
CHALLENGE = "CHALLENGE"
MINUTE_SKIP_TIERS = (*SKIP_TIERS, CHALLENGE)
# 잔고 일괄 조회 한 번에 넣는 계좌 수
BALANCES_CHUNK = 100
# 이보다 이른 시각은 '없음'으로 본다 (열린 포지션의 청산 시각이 1970-01-01로 오는 경우)
EPOCH_FLOOR = datetime(2000, 1, 1, tzinfo=UTC)


def server_zone() -> ZoneInfo:
    try:
        return ZoneInfo(settings.mt4_server_timezone or "UTC")
    except (ZoneInfoNotFoundError, ValueError):
        return ZoneInfo("UTC")


def to_server_time(value: datetime) -> str:
    return value.astimezone(server_zone()).strftime("%Y-%m-%dT%H:%M:%S")


def parse_time(value: Any) -> datetime | None:
    """MT4 응답 시각. 시간대가 붙어 있으면 그대로, 없으면 MT4 서버 시간대로 읽는다."""
    if not value or not isinstance(value, str):
        return None
    text = value.strip().replace("Z", "+00:00")
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=server_zone())
    parsed = parsed.astimezone(UTC)
    return parsed if parsed >= EPOCH_FLOOR else None


def action_of(order_type: str) -> str:
    t = (order_type or "").lower()
    if "buy" in t:
        return BUY
    if "sell" in t:
        return SELL
    if "balance" in t:
        return BALANCE
    if "credit" in t:
        return CREDIT
    return OTHER


def _dec(value: Any, default: Decimal | None = None) -> Decimal | None:
    if value is None or value == "":
        return default
    try:
        number = Decimal(str(value))
    except (InvalidOperation, ValueError):
        return default
    return number if number.is_finite() else default


def trade_values(account_id: uuid.UUID, login: int, order: dict, now: datetime) -> dict | None:
    """MT4 주문(OrderI) 한 건 → core.trading_account_trades 값. 주문번호가 없으면 None."""
    try:
        number = int(order.get("order") or 0)
    except (TypeError, ValueError):
        return None
    if number <= 0:
        return None
    order_type = str(order.get("type") or "")
    close_time = parse_time(order.get("dateClose"))
    zero = Decimal("0")
    return {
        "account_id": account_id,
        "mt4_order": number,
        "mt4_login": login,
        "type": order_type or "Unknown",
        "action": action_of(order_type),
        "is_open": close_time is None,
        "symbol": order.get("symbol") or None,
        "volume": _dec(order.get("volume"), zero),
        "open_time": parse_time(order.get("dateOpen")),
        "open_price": _dec(order.get("priceOpen")),
        "close_time": close_time,
        "close_price": _dec(order.get("priceClose")) if close_time else None,
        "stop_loss": _dec(order.get("stopLoss")),
        "take_profit": _dec(order.get("takeProfit")),
        "profit": _dec(order.get("profit"), zero),
        "commission": _dec(order.get("commission"), zero),
        "swap": _dec(order.get("swap"), zero),
        "taxes": _dec(order.get("taxes"), zero),
        "contract_size": _dec(order.get("contractSize")),
        "base_currency": order.get("symbolBaseCurrency") or None,
        "quote_currency": order.get("symbolQuoteCurrency") or None,
        "comment": order.get("comment") or None,
        "reason": order.get("reason") or None,
        "raw": order,
        "updated_at": now,
    }


# ── 대상 계좌 ───────────────────────────────────────────────


@dataclass
class Target:
    account_id: uuid.UUID
    mt4_server: str
    mt4_login: int
    status: str
    since: datetime  # 처음 수집할 때의 조회 시작 시각 (MT4 계좌 생성 시각)
    last_close_time: datetime | None
    last_snapshot_at: datetime | None
    inactive_since: datetime | None
    tier: str | None = None
    last_synced_at: datetime | None = None
    last_balance_key: str | None = None

    @property
    def tradable(self) -> bool:
        return self.status in orders.TRADABLE_STATUSES


async def load_targets(session: AsyncSession, now: datetime, skip_tiers: tuple[str, ...] = MINUTE_SKIP_TIERS) -> list[Target]:
    sync = TradingAccountSync
    a = TradingAccount
    rows = await session.execute(
        select(
            a.id, a.mt4_server, a.mt4_login, a.status, a.mt4_created_at, a.issued_at, a.created_at,
            sync.last_close_time, sync.last_snapshot_at, sync.inactive_since, a.tier,
            sync.last_synced_at, sync.last_balance_key,
        )
        .outerjoin(sync, sync.account_id == a.id)
        .where(
            a.provision_status == orders.DONE,
            a.mt4_login.is_not(None),
            a.tier.not_in(skip_tiers),
            or_(
                a.status.in_(orders.TRADABLE_STATUSES),
                and_(
                    # ACTIVE를 벗어난 계좌: 마지막 수집을 아직 안 끝냈고, 한 번이라도 거래 가능했던 계좌
                    sync.final_synced_at.is_(None),
                    a.status != ACCOUNT_PENDING,
                    or_(sync.last_synced_at.is_not(None), and_(a.start_at.is_not(None), a.start_at <= now)),
                ),
            ),
        )
        .order_by(a.mt4_server, a.mt4_login)
    )
    return [
        Target(
            account_id=r[0], mt4_server=r[1], mt4_login=int(r[2]), status=r[3],
            since=r[4] or r[5] or r[6], last_close_time=r[7], last_snapshot_at=r[8], inactive_since=r[9], tier=r[10],
            last_synced_at=r[11], last_balance_key=r[12],
        )
        for r in rows.all()
    ]


# ── 저장 ────────────────────────────────────────────────────


async def save_orders(session: AsyncSession, target: Target, raw_orders: list[dict], now: datetime) -> tuple[int, datetime | None]:
    """주문을 덮어쓰고, 응답에 없는 열린 포지션 행을 지운다. (저장 건수, 가장 늦은 청산 시각)."""
    values = [v for v in (trade_values(target.account_id, target.mt4_login, o, now) for o in raw_orders) if v]
    # 같은 응답에 같은 주문번호가 두 번 오면 마지막 것을 쓴다 (ON CONFLICT는 한 문장 안 중복을 못 받는다).
    by_order = {v["mt4_order"]: v for v in values}
    rows = list(by_order.values())
    for start in range(0, len(rows), 500):
        chunk = rows[start : start + 500]
        stmt = insert(TradingAccountTrade).values(chunk)
        updatable = {c: stmt.excluded[c] for c in chunk[0] if c not in ("account_id", "mt4_order")}
        await session.execute(
            stmt.on_conflict_do_update(index_elements=["account_id", "mt4_order"], set_=updatable)
        )
    open_orders = [v["mt4_order"] for v in rows if v["is_open"]]
    gone = delete(TradingAccountTrade).where(
        TradingAccountTrade.account_id == target.account_id, TradingAccountTrade.is_open.is_(True)
    )
    if open_orders:
        gone = gone.where(TradingAccountTrade.mt4_order.not_in(open_orders))
    await session.execute(gone)
    # 이미 결산한 거래일의 거래가 늦게 들어왔으면(마감 수집 실패 뒤 다시 받음) 그날 체결 수·거래일을 다시 센다.
    times = [
        at for v in rows if v["action"] in TRADE_ACTIONS
        for at in (v["open_time"], None if v["is_open"] else v["close_time"]) if at is not None
    ]
    if times:
        from app.services import trading_rules

        await trading_rules.refresh_daily_fills(session, target.account_id, times)
    closes = [v["close_time"] for v in rows if v["close_time"] is not None]
    return len(rows), max(closes) if closes else None


async def save_balance(session: AsyncSession, target: Target, data: dict, now: datetime) -> bool:
    """최근 잔고·평가금액을 계좌에 넣고, 간격이 지났으면 이력에도 쌓는다. 이력을 쌓았으면 True."""
    balance, equity = _dec(data.get("balance")), _dec(data.get("equity"))
    if balance is None or equity is None:
        return False
    values = {
        "balance": balance,
        "equity": equity,
        "credit": _dec(data.get("credit")),
        "margin": _dec(data.get("margin")),
        "free_margin": _dec(data.get("marginFree")),
        "margin_level": _dec(data.get("marginLevel")),
    }
    await session.execute(
        update(TradingAccount)
        .where(TradingAccount.id == target.account_id)
        # 수집 갱신은 계좌 '수정 시각'을 건드리지 않는다.
        .values(**values, equity_updated_at=now, updated_at=TradingAccount.updated_at)
    )
    interval = timedelta(seconds=settings.mt4_equity_snapshot_seconds)
    if target.last_snapshot_at is not None and now - target.last_snapshot_at < interval:
        return False
    session.add(TradingAccountEquitySnapshot(account_id=target.account_id, taken_at=now, **values))
    return True


# record_success의 final 값: 1분 수집 기준(종료 후 30분)으로 정한다 / 바꾸지 않는다
AFTER_CLOSE, KEEP = "after_close", "keep"


def balance_key(data: dict | None) -> str | None:
    """변화 감지용 잔고 값: 잔고·평가금액·증거금·크레딧. 거래(진입·청산·입출금)가 있거나 포지션이 열려 있으면 바뀐다."""
    if not data:
        return None
    values = [_dec(data.get(k)) for k in ("balance", "equity", "margin", "credit")]
    if values[0] is None or values[1] is None:
        return None
    return "|".join("" if v is None else format(v.normalize(), "f") for v in values)


def last_close_point(now: datetime) -> datetime:
    """지금 기준 가장 최근 거래일 마감 시각 (MT4 서버 자정, UTC)."""
    local = now.astimezone(server_zone())
    return local.replace(hour=0, minute=0, second=0, microsecond=0).astimezone(UTC)


def unchanged(target: Target, data: dict | None, now: datetime) -> bool:
    """1분 펀디드 수집: 지난번 거래 내역을 받은 뒤 잔고 값이 그대로라 orders/all을 건너뛰어도 되는가."""
    key = balance_key(data)
    return (
        target.tradable
        and target.tier != CHALLENGE
        and key is not None
        and key == target.last_balance_key
        and target.last_synced_at is not None
        and target.last_synced_at >= last_close_point(now)  # 마감 뒤 첫 수집은 전체
    )


async def record_unchanged(session: AsyncSession, target: Target, data: dict, now: datetime) -> None:
    """거래가 없던 계좌: 잔고만 저장하고 '지금까지 받음'으로 남긴다 (커서·거래 수는 그대로)."""
    snapshot = await save_balance(session, target, data, now)
    values: dict[str, Any] = {"last_synced_at": now, "consecutive_failures": 0, "updated_at": now}
    if snapshot:
        values["last_snapshot_at"] = now
    await session.execute(update(TradingAccountSync).where(TradingAccountSync.account_id == target.account_id).values(**values))


async def record_success(
    session: AsyncSession, target: Target, now: datetime, *, count: int, last_close: datetime | None, snapshot: bool,
    final: datetime | None | str = AFTER_CLOSE, balance: dict | None = None,
) -> None:
    """수집 성공 기록. final: AFTER_CLOSE면 종료 후 30분 기준으로 정하고, KEEP이면 그대로 두고, 시각·None이면 그 값."""
    cursor = target.last_close_time
    if last_close is not None and (cursor is None or last_close > cursor):
        cursor = last_close
    inactive_since = None if target.tradable else (target.inactive_since or now)
    values = {
        "last_close_time": cursor,
        "last_synced_at": now,
        "last_trades_count": count,
        "consecutive_failures": 0,
        "inactive_since": inactive_since,
        "updated_at": now,
    }
    if final == AFTER_CLOSE:
        done = inactive_since is not None and now - inactive_since >= timedelta(seconds=settings.mt4_ingest_after_close_seconds)
        values["final_synced_at"] = now if done else None
    elif final != KEEP:
        values["final_synced_at"] = final
    if snapshot:
        values["last_snapshot_at"] = now
    # 거래 내역을 받을 때의 잔고 값 (다음 1분 수집 변화 감지). 잔고를 못 받았으면 비워 다음에 다시 받게 한다.
    values["last_balance_key"] = balance_key(balance)
    stmt = insert(TradingAccountSync).values(account_id=target.account_id, **values)
    await session.execute(stmt.on_conflict_do_update(index_elements=["account_id"], set_=values))


async def record_failure(session: AsyncSession, target: Target, now: datetime, error: str) -> None:
    stmt = insert(TradingAccountSync).values(
        account_id=target.account_id, last_error=error[:1000], last_error_at=now, consecutive_failures=1, updated_at=now
    )
    await session.execute(
        stmt.on_conflict_do_update(
            index_elements=["account_id"],
            set_={
                "last_error": stmt.excluded.last_error,
                "last_error_at": now,
                "consecutive_failures": TradingAccountSync.consecutive_failures + 1,
                "updated_at": now,
            },
        )
    )


# ── 주기 실행 ───────────────────────────────────────────────


@dataclass
class Counts:
    accounts: int = 0
    ok: int = 0
    failed: int = 0
    trades: int = 0
    unconfigured: int = 0
    unchanged: int = 0
    errors: list[str] = field(default_factory=list)

    def out(self) -> dict:
        out = {
            "accounts": self.accounts, "ok": self.ok, "failed": self.failed,
            "trades": self.trades, "unconfigured": self.unconfigured,
        }
        if self.unchanged:  # 거래 내역 없이 잔고만 저장한 계좌 (1분 펀디드 수집)
            out["unchanged"] = self.unchanged
        return out


def window(target: Target, now: datetime) -> tuple[str, str]:
    overlap = timedelta(seconds=settings.mt4_ingest_overlap_seconds)
    start = (target.last_close_time or target.since or now) - overlap
    # dateTo는 청산 시각에만 걸린다. 넉넉히 미래로 잡아 시간대 차이로 막 청산된 주문을 놓치지 않는다.
    return to_server_time(start), to_server_time(now + timedelta(days=1))


async def _balances(
    client: mt4.Mt4Client, logins: list[int], *, errors: list[mt4.Mt4Error] | None = None,
    on_fail: str = "계좌별로 다시 조회",
) -> dict[int, dict]:
    """잔고 일괄 조회 (100계좌씩). 실패한 묶음은 빠진다. errors를 주면 실패를 담는다.
    on_fail: 실패했을 때 부르는 쪽이 하는 일 (로그 문구). 5초 감시는 '이번 조회 건너뜀' 등으로 바꿔 준다."""
    found: dict[int, dict] = {}
    for start in range(0, len(logins), BALANCES_CHUNK):
        chunk = logins[start : start + BALANCES_CHUNK]
        try:
            items = await client.balances(chunk)
        except mt4.Mt4Error as exc:
            logger.warning("MT4 %s 잔고 일괄 조회 실패(%s): %s", client.server, on_fail, exc)
            if errors is not None:
                errors.append(exc)
            continue
        for item in items:
            try:
                found[int(item.get("login"))] = item
            except (TypeError, ValueError):
                continue
    return found


async def keep_last_value(session: AsyncSession, account_id: uuid.UUID) -> bool:
    """계좌에 저장된 최근 잔고·평가금액이 마지막 이력보다 늦으면 그 값을 이력으로 남긴다 (덮어쓰기 전에).

    챌린지는 대회가 끝난 뒤에 받은 값이 종료 시각의 값을 덮어쓰므로, 종료 직전 값을 이력에 남겨
    Leaderboard·최종 판정(종료 시각 이전 마지막 값)이 그대로 쓰게 한다.
    """
    a, snap, sync = TradingAccount, TradingAccountEquitySnapshot, TradingAccountSync
    last_snap = select(func.max(snap.taken_at)).where(snap.account_id == account_id).scalar_subquery()
    source = select(
        a.id, a.equity_updated_at, a.balance, a.equity, a.credit, a.margin, a.free_margin, a.margin_level
    ).where(
        a.id == account_id,
        a.equity.is_not(None),
        a.balance.is_not(None),
        a.equity_updated_at.is_not(None),
        or_(last_snap.is_(None), a.equity_updated_at > last_snap),
    )
    result = await session.execute(
        insert(snap).from_select(
            ["account_id", "taken_at", "balance", "equity", "credit", "margin", "free_margin", "margin_level"], source
        )
    )
    if not result.rowcount:
        return False
    await session.execute(
        update(sync).where(sync.account_id == account_id).values(last_snapshot_at=select(a.equity_updated_at).where(a.id == account_id).scalar_subquery())
    )
    return True


async def sync_account(
    session: AsyncSession, client: mt4.Mt4Client, target: Target, balance: dict | None, now: datetime,
    final: datetime | None | str = AFTER_CLOSE,
) -> int:
    """계좌 하나: 거래 내역(+ 일괄 조회에 없으면 잔고)을 MT4에서 받아 저장한다. 커밋은 부르는 쪽이 한다. 저장 건수."""
    date_from, date_to = window(target, now)
    raw = await client.all_orders(target.mt4_login, date_from, date_to)
    if balance is None:
        balance = await client.balance(target.mt4_login)
    count, last_close = await save_orders(session, target, raw, now)
    snapshot = False
    if balance:
        # 챌린지 수집(run_challenge)·새로 받기(final ≠ AFTER_CLOSE): 평가금액 감시가 저장한 최근 값을 먼저 이력으로 남긴다
        if target.tier == CHALLENGE and final != AFTER_CLOSE and await keep_last_value(session, target.account_id):
            target.last_snapshot_at = now  # 방금 남긴 이력 → 지금 값은 간격이 지나야 쌓는다
        snapshot = await save_balance(session, target, balance, now)
    await record_success(
        session, target, now, count=count, last_close=last_close, snapshot=snapshot, final=final, balance=balance
    )
    return count


def _busy(exc: Exception) -> bool:
    """서버가 바쁘다는 실패 (429·503·응답 없음): 쉬었다가 같은 주기 안에서 한 번 더 받을 만하다."""
    return isinstance(exc, mt4.Mt4Error) and not isinstance(exc, mt4.Mt4NotConfigured) and (
        exc.status is None or exc.status in (429, 503)
    )


async def _sync_one(
    sessionmaker: async_sessionmaker[AsyncSession], client: mt4.Mt4Client, target: Target,
    balance: dict | None, now: datetime, counts: Counts, final: datetime | None | str = AFTER_CLOSE,
    retry_busy: bool = False,
) -> bool:
    """계좌 하나를 받는다. 성공 True. retry_busy면 서버가 바쁜 실패는 기록하지 않고 False를 돌려준다(뒤에서 다시 받음)."""
    try:
        async with sessionmaker() as session:
            count = await sync_account(session, client, target, balance, now, final)
            await session.commit()
        counts.ok += 1
        counts.trades += count
        return True
    except Exception as exc:  # 계좌 하나의 실패가 다른 계좌 수집을 막지 않는다.
        if retry_busy and _busy(exc):
            logger.info("MT4 %s login=%s 서버가 바빠 대기열 뒤로 미룸: %s", target.mt4_server, target.mt4_login, exc)
            return False
        counts.failed += 1
        message = str(exc) if isinstance(exc, mt4.Mt4Error) else f"{type(exc).__name__}: {exc}"
        logger.warning("MT4 수집 실패 %s login=%s: %s", target.mt4_server, target.mt4_login, message)
        try:
            async with sessionmaker() as session:
                await record_failure(session, target, now, message)
                await session.commit()
        except Exception:
            logger.exception("MT4 수집 실패 기록 실패 login=%s", target.mt4_login)
        return True


async def run(
    sessionmaker: async_sessionmaker[AsyncSession], now: datetime | None = None,
    skip_tiers: tuple[str, ...] = MINUTE_SKIP_TIERS,
) -> dict:
    """1분 수집: 대상 계좌(펀디드)를 수집한다. 잔고 값이 그대로인 계좌는 거래 내역을 건너뛴다 (MT4_INGEST_CHANGED_ONLY).
    결과 건수를 돌려준다 (Worker 로그·생존 기록용)."""
    now = now or datetime.now(UTC)
    async with sessionmaker() as session:
        targets = await load_targets(session, now, skip_tiers)
    counts = Counts(accounts=len(targets))
    if not targets:
        return counts.out()
    await _collect(sessionmaker, targets, now, counts, changed_only=settings.mt4_ingest_changed_only)
    return counts.out()


async def _collect(
    sessionmaker: async_sessionmaker[AsyncSession], targets: list[Target], now: datetime, counts: Counts,
    finals: dict[uuid.UUID, Any] | None = None, concurrency: int | None = None, changed_only: bool = False,
) -> None:
    """서버별로 잔고를 일괄 조회하고 계좌마다 거래 내역을 받는다. finals: 계좌별 final_synced_at 값 (없으면 1분 수집 기준).

    targets 순서대로 concurrency개씩 받는다. 서버가 바빠(429·503·응답 없음) 실패한 계좌는 대기열 맨 뒤로 보내
    한 번 더 받고(그 사이 demo는 mt4 속도 제한이 쉬게 한다), 그래도 안 되면 실패로 기록한다.
    이 안의 호출은 대량 수집으로 서버별 속도 제한을 따른다 (mt4.bulk).
    changed_only: 잔고 값이 지난번 거래 내역을 받을 때와 같은 계좌는 orders/all 없이 잔고만 저장한다 (unchanged).
    """
    workers = max(1, concurrency or settings.mt4_ingest_concurrency)
    by_server: dict[str, list[Target]] = {}
    for t in targets:
        by_server.setdefault(t.mt4_server, []).append(t)

    with mt4.bulk():
        for server, group in by_server.items():
            client = mt4.client_for(server)
            if not client.base_url or not client.api_key:
                counts.unconfigured += len(group)
                continue
            async with client:
                balances = await _balances(client, [t.mt4_login for t in group])
                if changed_only:
                    idle = [t for t in group if unchanged(t, balances.get(t.mt4_login), now)]
                    if idle:
                        await _record_idle(sessionmaker, idle, balances, now, counts)
                        skip = {t.account_id for t in idle}
                        group = [t for t in group if t.account_id not in skip]
                queue: deque[tuple[Target, bool]] = deque((t, True) for t in group)

                async def worker() -> None:
                    while queue:
                        t, first = queue.popleft()
                        final = finals.get(t.account_id, AFTER_CLOSE) if finals is not None else AFTER_CLOSE
                        done = await _sync_one(
                            sessionmaker, client, t, balances.get(t.mt4_login), now, counts, final, retry_busy=first
                        )
                        if not done:
                            queue.append((t, False))

                if group:
                    await asyncio.gather(*(worker() for _ in range(min(workers, len(group)))))


async def _record_idle(
    sessionmaker: async_sessionmaker[AsyncSession], idle: list[Target], balances: dict[int, dict], now: datetime,
    counts: Counts,
) -> None:
    """잔고 값이 그대로인 계좌들: 한 트랜잭션으로 잔고만 저장한다 (MT4 호출 없음)."""
    try:
        async with sessionmaker() as session:
            for t in idle:
                await record_unchanged(session, t, balances[t.mt4_login], now)
            await session.commit()
        counts.unchanged += len(idle)
    except Exception:
        logger.exception("MT4 수집: 거래 없는 계좌 %s개 잔고 저장 실패", len(idle))


# ── 챌린지 계좌: 마감·종료·청산 뒤에만 수집 ─────────────────────


@dataclass
class ChallengeTarget:
    target: Target
    period_start: datetime | None
    period_end: datetime | None  # 대회 종료 시각 (조기 종료면 그 시각)
    last_synced_at: datetime | None
    consecutive_failures: int
    last_error_at: datetime | None
    close_done_at: datetime | None = None  # 마지막으로 끝난 전량 청산 작업 시각
    close_pending: bool = False  # 아직 끝나지 않은 전량 청산 작업이 있다
    last_error: str | None = None  # 마지막 수집 실패 문구 (장 닫힘 오류면 다음 장 시작까지 기다린다)


# 이 기간 안에 끝난(또는 진행 중인) 대회 계좌만 챌린지 수집 대상 (자동 최종 판정 FINAL_LOOKBACK과 같음)
CHALLENGE_LOOKBACK = timedelta(days=7)


def _delay() -> timedelta:
    return timedelta(seconds=max(0, settings.mt4_challenge_ingest_delay_seconds))


def challenge_sync_point(
    now: datetime, period_start: datetime | None, period_end: datetime | None, close_done_at: datetime | None
) -> datetime | None:
    """지금까지 지난 '받아야 하는 시점' 중 가장 늦은 것 (없으면 None). 그 뒤에 받은 적이 없으면 받는다.

    - 대회 기간 안의 거래일 마감(MT4 서버 자정) + 대기 시간
    - 대회 종료 + 대기 시간
    - 전량 청산 작업이 끝난 시각 + 대기 시간
    """
    from app.services import trading_rules

    delay = _delay()
    points: list[datetime] = []
    midnight = trading_rules.day_bounds(trading_rules.trading_date(now - delay))[0]
    if period_start is not None and period_start < midnight and (period_end is None or midnight <= period_end):
        points.append(midnight + delay)
    if period_end is not None and period_end + delay <= now:
        points.append(period_end + delay)
    if close_done_at is not None and close_done_at + delay <= now:
        points.append(close_done_at + delay)
    return max(points, default=None)


def challenge_sync_finished(ct: ChallengeTarget, synced_at: datetime | None, now: datetime) -> bool:
    """더 받을 필요가 없는가: 거래할 수 없는 계좌이고, 청산이 끝났고, 종료·청산 뒤에 받았다."""
    if synced_at is None or ct.target.tradable or ct.close_pending:
        return False
    delay = _delay()
    required = [p + delay for p in (ct.period_end, ct.close_done_at) if p is not None]
    if not required:
        return True
    last = max(required)
    return now >= last and synced_at >= last


def _retry_wait(ct: ChallengeTarget) -> timedelta:
    """연속 실패한 계좌는 2분, 4분 ... 최대 30분 뒤에 다시 받는다 (MT4가 안 될 때 매분 몰리지 않도록).
    같은 때 실패한 계좌들이 같은 때 다시 몰리지 않게 계좌마다 0~59초를 더한다 (2026-12-17)."""
    jitter = ct.target.account_id.int % 60
    return timedelta(minutes=min(2 * ct.consecutive_failures, 30), seconds=jitter)


def retry_at(ct: ChallengeTarget, closures: market_hours.Closures = ()) -> datetime | None:
    """실패한 계좌를 다시 받을 시각 (실패가 없으면 None).

    장 닫힘 오류('Symbol ... not found' 등)가 장이 닫힌 동안(일일 휴식·주말·휴장) 났으면 그 사이엔 다시 불러도
    같은 오류라서 다음 장 시작(MT4_MARKET_OPEN_TIME, 서버 01:05 — 주말이면 월요일)까지 기다린다 (2026-12-19 사용자 결정).
    그 밖의 실패는 2분, 4분 ... 최대 30분 간격.
    """
    if not ct.consecutive_failures or ct.last_error_at is None:
        return None
    if mt4.market_closed_error(ct.last_error) and market_hours.is_closed(ct.last_error_at, closures):
        jitter = timedelta(seconds=ct.target.account_id.int % 60)
        return market_hours.next_open(ct.last_error_at, closures) + jitter
    return ct.last_error_at + _retry_wait(ct)


def warn_from(point: datetime, closures: market_hours.Closures = ()) -> datetime:
    """'수집 지연' 경고 시간을 세기 시작하는 시각: 받아야 할 시점에 장이 닫혀 있었으면 다음 장 시작부터."""
    return market_hours.next_open(point, closures) if market_hours.is_closed(point, closures) else point


async def _challenge_candidates(session: AsyncSession, now: datetime) -> list[ChallengeTarget]:
    from app.models import Challenge, Job
    from app.services import jobs

    a, sync, c = TradingAccount, TradingAccountSync, Challenge
    rows = await session.execute(
        select(
            a.id, a.mt4_server, a.mt4_login, a.status, a.mt4_created_at, a.issued_at, a.created_at,
            sync.last_close_time, sync.last_snapshot_at, sync.inactive_since, a.tier,
            sync.last_synced_at, sync.consecutive_failures, sync.last_error_at,
            c.started_at, c.start_at, c.end_at, c.closed_at, a.start_at, sync.last_error,
        )
        .outerjoin(sync, sync.account_id == a.id)
        .outerjoin(c, c.challenge_id == a.challenge_id)
        .where(
            a.tier == CHALLENGE,
            a.provision_status == orders.DONE,
            a.mt4_login.is_not(None),
            sync.final_synced_at.is_(None),
            a.status != ACCOUNT_PENDING,
            # 오래전에 끝난 대회 계좌는 다시 보지 않는다 (배포 전 데이터·발급 뒤 한 번도 못 받은 계좌)
            or_(c.end_at.is_(None), func.least(c.end_at, func.coalesce(c.closed_at, c.end_at)) >= now - CHALLENGE_LOOKBACK),
            or_(
                sync.last_synced_at.is_not(None),
                a.status.in_(orders.TRADABLE_STATUSES),
                and_(a.start_at.is_not(None), a.start_at <= now),
                and_(c.started_at.is_not(None), c.started_at <= now),  # 관리자가 일찍 시작한 대회
            ),
        )
        .order_by(a.mt4_server, a.mt4_login)
    )
    out: dict[str, ChallengeTarget] = {}
    for r in rows.all():
        end_at, closed_at = r[16], r[17]
        period_end = closed_at if closed_at is not None and end_at is not None and closed_at < end_at else end_at
        target = Target(
            account_id=r[0], mt4_server=r[1], mt4_login=int(r[2]), status=r[3],
            since=r[4] or r[5] or r[6], last_close_time=r[7], last_snapshot_at=r[8], inactive_since=r[9], tier=r[10],
        )
        out[str(r[0])] = ChallengeTarget(
            target=target, period_start=r[14] or r[15] or r[18], period_end=period_end,
            last_synced_at=r[11], consecutive_failures=r[12] or 0, last_error_at=r[13], last_error=r[19],
        )
    if out:
        j = Job
        done = func.max(j.finished_at).filter(j.status.in_((jobs.SUCCEEDED, jobs.FAILED)))
        pending = func.bool_or(j.status.in_((jobs.PENDING, jobs.RUNNING)))
        closes = await session.execute(
            select(j.ref_id, done, pending)
            .where(j.kind == orders.CLOSE_ALL_JOB, j.ref_type == "trading_account", j.ref_id.in_(list(out)))
            .group_by(j.ref_id)
        )
        for ref_id, done_at, is_pending in closes.all():
            ct = out[ref_id]
            ct.close_done_at, ct.close_pending = done_at, bool(is_pending)
    return list(out.values())


async def run_challenge(sessionmaker: async_sessionmaker[AsyncSession], now: datetime | None = None) -> dict:
    """챌린지 계좌 수집 (Worker 주기 작업). 받을 때가 된 계좌만 MT4에서 받고, 다 받은 계좌는 멈춘다."""
    now = now or datetime.now(UTC)
    due: list[Target] = []
    finals: dict[uuid.UUID, Any] = {}
    finished: list[uuid.UUID] = []
    overdue: list[tuple[ChallengeTarget, datetime]] = []
    warn_after = timedelta(minutes=settings.mt4_challenge_ingest_warn_minutes)
    async with sessionmaker() as session:
        from app.services import challenge as challenge_svc

        closures = await challenge_svc.active_holidays(session)
        market_closed = market_hours.is_closed(now, closures)
        for ct in await _challenge_candidates(session, now):
            point = challenge_sync_point(now, ct.period_start, ct.period_end, ct.close_done_at)
            if point is not None and (ct.last_synced_at is None or ct.last_synced_at < point):
                # 장 닫힘 오류로 못 받은 계좌는 장이 닫힌 동안 경고하지 않고, 장이 열린 뒤
                # MT4_CHALLENGE_INGEST_WARN_MINUTES가 지나도 못 받으면 경고한다. 그 밖의 실패는 받아야 할 시점부터 센다.
                closed_error = mt4.market_closed_error(ct.last_error)
                since = warn_from(point, closures) if closed_error else point
                if (
                    settings.mt4_challenge_ingest_warn_minutes > 0
                    and not (closed_error and market_closed)
                    and now - since >= warn_after
                ):
                    overdue.append((ct, point))
                again = retry_at(ct, closures)
                if again is not None and now < again:
                    continue
                due.append(ct.target)
                finals[ct.target.account_id] = now if challenge_sync_finished(ct, now, now) else None
            elif challenge_sync_finished(ct, ct.last_synced_at, now):
                finished.append(ct.target.account_id)  # 이미 받았다 (예: Details에서 새로 받기)
        if finished:
            await session.execute(
                update(TradingAccountSync)
                .where(TradingAccountSync.account_id.in_(finished))
                .values(final_synced_at=now, updated_at=now)
            )
            await session.commit()
    counts = Counts(accounts=len(due))
    if due:
        # 끝난 대회 계좌(최종 판정·결과 메일에 필요)부터, 그다음 진행 중인 대회 계좌(일일 결산)를 받는다.
        due.sort(key=lambda t: (t.tradable, t.mt4_login))
        await _collect(sessionmaker, due, now, counts, finals, concurrency=settings.mt4_challenge_ingest_concurrency)
    if overdue:
        await _warn_overdue(sessionmaker, overdue, now)
    out = counts.out()
    if not (settings.risk_enabled and settings.risk_equity_watch_seconds > 0):
        out["saved"] = await save_active_challenge_equity(sessionmaker, now)
    return out


# 같은 시점(마감·종료·청산)에 대한 경고는 한 번만 (Worker 프로세스 안에서)
_warned_points: set[datetime] = set()


async def _warn_overdue(
    sessionmaker: async_sessionmaker[AsyncSession], overdue: list[tuple[ChallengeTarget, datetime]], now: datetime
) -> None:
    """받아야 할 시점에서 MT4_CHALLENGE_INGEST_WARN_MINUTES(기본 45분)가 지나도 못 받은 챌린지 계좌 경고.
    일일 결산·최종 판정이 이 계좌들에서 멈춰 있다는 뜻이라 관리자에게 알린다 (시점마다 한 번)."""
    from app.services import ops_alert

    points = sorted({p for _, p in overdue if p not in _warned_points})
    if not points:
        return
    _warned_points.update(points)
    if len(_warned_points) > 500:
        _warned_points.clear()
        _warned_points.update(points)
    logins = sorted(ct.target.mt4_login for ct, p in overdue if p in points)
    shown = ", ".join(str(x) for x in logins[:30]) + (f" 외 {len(logins) - 30}개" if len(logins) > 30 else "")
    errors = sorted({(ct.target.mt4_login, ct.consecutive_failures) for ct, p in overdue if p in points and ct.consecutive_failures})
    logger.warning(
        "챌린지 거래 수집 지연: %s개 계좌를 받아야 할 시점에서 %s분 넘게 못 받음 (%s). 일일 결산·최종 판정이 이 계좌에서 멈춰 있습니다.",
        len(logins), settings.mt4_challenge_ingest_warn_minutes, shown,
    )
    await ops_alert.send(
        sessionmaker,
        title=f"챌린지 거래 수집 지연 ({len(logins)}개 계좌)",
        detail=(
            f"받아야 할 시점({', '.join(ops_alert.kst_text(p) for p in points)})에서 "
            f"{settings.mt4_challenge_ingest_warn_minutes}분이 지나도 MT4 demo 서버에서 거래 내역을 받지 못한 계좌가 있습니다. "
            f"이 계좌들의 일일 결산·최종 판정이 늦어지고 있습니다. Worker가 계속 다시 시도합니다.\n"
            f"계좌: {shown}\n연속 실패가 있는 계좌 수: {len(errors)}"
        ),
        now=now,
    )


# ── 챌린지 잔고·평가금액 1분 저장 ─────────────────────────────


async def save_equity_batch(session: AsyncSession, items: list[tuple[uuid.UUID, dict]], now: datetime) -> int:
    """일괄 조회로 받은 잔고·평가금액을 계좌에 저장하고, 간격이 지났으면 이력에도 쌓는다. 커밋은 부르는 쪽이 한다."""
    if not items:
        return 0
    sync = TradingAccountSync
    ids = [account_id for account_id, _ in items]
    last_snaps = dict(
        (await session.execute(select(sync.account_id, sync.last_snapshot_at).where(sync.account_id.in_(ids)))).all()
    )
    interval = timedelta(seconds=settings.mt4_equity_snapshot_seconds)
    saved = 0
    for account_id, data in items:
        balance, equity = _dec(data.get("balance")), _dec(data.get("equity"))
        if balance is None or equity is None:
            continue
        values = {
            "balance": balance,
            "equity": equity,
            "credit": _dec(data.get("credit")),
            "margin": _dec(data.get("margin")),
            "free_margin": _dec(data.get("marginFree")),
            "margin_level": _dec(data.get("marginLevel")),
        }
        await session.execute(
            update(TradingAccount)
            .where(TradingAccount.id == account_id)
            .values(**values, equity_updated_at=now, updated_at=TradingAccount.updated_at)
        )
        saved += 1
        last = last_snaps.get(account_id)
        if last is not None and now - last < interval:
            continue
        session.add(TradingAccountEquitySnapshot(account_id=account_id, taken_at=now, **values))
        stmt = insert(sync).values(account_id=account_id, last_snapshot_at=now, updated_at=now)
        await session.execute(
            stmt.on_conflict_do_update(index_elements=["account_id"], set_={"last_snapshot_at": now, "updated_at": now})
        )
    await session.flush()
    return saved


def equity_save_due(equity_updated_at: datetime | None, now: datetime) -> bool:
    if equity_updated_at is None:
        return True
    return now - equity_updated_at >= timedelta(seconds=settings.mt4_challenge_equity_save_seconds)


async def save_active_challenge_equity(sessionmaker: async_sessionmaker[AsyncSession], now: datetime) -> int:
    """5초 평가금액 감시가 꺼져 있을 때만: 거래 중인 챌린지 계좌 잔고를 일괄 조회해 저장한다."""
    a = TradingAccount
    async with sessionmaker() as session:
        rows = (
            await session.execute(
                select(a.id, a.mt4_server, a.mt4_login, a.equity_updated_at).where(
                    a.tier == CHALLENGE, a.status.in_(orders.TRADABLE_STATUSES),
                    a.provision_status == orders.DONE, a.mt4_login.is_not(None),
                )
            )
        ).all()
    rows = [r for r in rows if equity_save_due(r[3], now)]
    by_server: dict[str, list] = {}
    for r in rows:
        by_server.setdefault(r[1], []).append(r)
    items: list[tuple[uuid.UUID, dict]] = []
    for server, group in by_server.items():
        client = mt4.client_for(server)
        if not client.base_url or not client.api_key:
            continue
        async with client:
            found = await _balances(client, [int(r[2]) for r in group])
        items += [(r[0], found[int(r[2])]) for r in group if int(r[2]) in found]
    if not items:
        return 0
    async with sessionmaker() as session:
        saved = await save_equity_batch(session, items, now)
        await session.commit()
    return saved


# ── 화면에서 새로 받기 (웹 Details·백오피스 계좌 상세) ─────────────


async def refresh_account(session: AsyncSession, account: TradingAccount, now: datetime, min_seconds: int) -> bool:
    """그 계좌의 거래 내역·잔고를 MT4에서 바로 받아 저장한다. 받았으면 True.

    min_seconds 안에 받은 적이 있거나, 다른 요청이 받는 중이거나, MT4가 안 되면 저장된 값을 그대로 쓴다 (False).
    """
    if account.provision_status != orders.DONE or account.mt4_login is None or account.tier in SKIP_TIERS:
        return False
    client = mt4.client_for(account.mt4_server)
    if not client.base_url or not client.api_key:
        return False
    sync = TradingAccountSync
    await session.execute(insert(sync).values(account_id=account.id, updated_at=now).on_conflict_do_nothing())
    row = await session.scalar(
        select(sync).where(sync.account_id == account.id).with_for_update(skip_locked=True).execution_options(populate_existing=True)
    )
    if row is None or (row.last_synced_at is not None and now - row.last_synced_at < timedelta(seconds=min_seconds)):
        await session.rollback()
        return False
    target = Target(
        account_id=account.id, mt4_server=account.mt4_server, mt4_login=int(account.mt4_login), status=account.status,
        since=account.mt4_created_at or account.issued_at or account.created_at, last_close_time=row.last_close_time,
        last_snapshot_at=row.last_snapshot_at, inactive_since=row.inactive_since, tier=account.tier,
    )
    try:
        async with client:
            await sync_account(session, client, target, None, now, final=KEEP)
    except Exception as exc:  # MT4 오류·이상한 응답이어도 화면·판정은 저장된 값으로 계속한다
        await session.rollback()
        logger.warning("MT4 새로 받기 실패 login=%s: %s", target.mt4_login, exc)
        return False
    await session.commit()
    return True


# ── 조회 (화면용) ───────────────────────────────────────────


def trade_out(t: TradingAccountTrade) -> dict:
    """기존 서버 TradeOut과 같은 모양 (웹 거래내역·백오피스 계좌 상세)."""
    from app.services import trading_rules

    return {
        "deal_id": t.mt4_order,
        "date": t.close_time,
        "symbol": t.symbol or "",
        "action": t.action,
        "volume": float(t.volume or 0),
        "price": float(t.open_price or 0),
        "close_price": float(t.close_price) if t.close_price is not None else None,
        "open_time": t.open_time,
        # MT4 터미널 Time 열과 같은 서버 시각 (화면 표시용)
        "open_server_time": t.open_time.astimezone(server_zone()).strftime("%Y-%m-%d %H:%M:%S") if t.open_time else None,
        # 거래일 = MT4 서버 날짜 (최소 거래일 판정과 같은 기준, trading_rules.trading_date)
        "trading_date": trading_rules.trading_date(t.close_time) if t.close_time else None,
        "open_trading_date": trading_rules.trading_date(t.open_time) if t.open_time else None,
        "profit": float(t.profit or 0),
        "fee": float(t.commission or 0),
        "commission": float(t.commission or 0),
        "swap": float(t.swap or 0),
        "taxes": float(t.taxes or 0),
        "entry": "Out",
        "comment": t.comment,
    }


async def closed_trades(
    session: AsyncSession, account_id: uuid.UUID, *, page: int, size: int,
    date_from: datetime | None = None, date_to: datetime | None = None,
) -> tuple[list[dict], int]:
    """청산된 매수·매도 거래 (잔고 입출금·열린 포지션 제외), 청산 시각 최신순."""
    filters = [
        TradingAccountTrade.account_id == account_id,
        TradingAccountTrade.is_open.is_(False),
        TradingAccountTrade.action.in_(TRADE_ACTIONS),
    ]
    if date_from:
        filters.append(TradingAccountTrade.close_time >= date_from)
    if date_to:
        filters.append(TradingAccountTrade.close_time <= date_to)
    total = await session.scalar(select(func.count()).select_from(TradingAccountTrade).where(*filters)) or 0
    rows = await session.scalars(
        select(TradingAccountTrade)
        .where(*filters)
        .order_by(TradingAccountTrade.close_time.desc(), TradingAccountTrade.mt4_order.desc())
        .offset((page - 1) * size)
        .limit(size)
    )
    return [trade_out(t) for t in rows], total
