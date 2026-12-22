"""장 마감 전 챌린지 포지션 강제 청산 (Worker, 2026-12-21 사용자 결정).

문제: 거래일 마감(MT4 서버 자정, 겨울 07:00 KST) 직후에는 금·지수가 약 1시간 닫혀 있어서(21:59~23:00 UTC),
마감 판정으로 Max Drawdown 위반이 된 계좌의 청산이 실패하고 장이 다시 열린 뒤(08:05 KST)에야 성공한다.

그래서 마감 전(MT4 서버 EOD_FLATTEN_START 23:55:00 ~ EOD_FLATTEN_DEADLINE 23:58:30, 겨울 06:55:00~06:58:30 KST)에
거래 중(ACTIVE)인 챌린지 계좌의 열린 포지션을 모두 닫는다.

- 토·일 포함 매일 돈다 (주말엔 코인만 열려 있어 코인 포지션이 닫히고, 닫힌 상품은 실패로 남는다).
- 펀디드 계좌, 이번 마감에 끝나는 대회 계좌(대회 종료 청산이 따로 한다)는 대상이 아니다.
- 계좌는 잠그지 않는다 (읽기 전용 안 걸고, 06:55~07:00 새 주문도 막지 않는다). 다음 날에도 그대로 거래한다.
- 실패해도 다시 시도하지 않는다. 위반 계좌는 기존 흐름(07:00 판정·잠금, 장 닫힘이면 08:05 청산 재시도)이 처리한다.
- MT4 호출: 처음에 잔고 일괄 조회로 열린 포지션이 있는 계좌(margin > 0 또는 평가금액 ≠ 잔고)만 고르고,
  계좌당 전량 청산 1번. 초당 EOD_FLATTEN_MAX_RPS·동시 EOD_FLATTEN_CONCURRENCY로 나눠 보내고, 429·503·응답 없음이면
  EOD_FLATTEN_PAUSE_SECONDS 쉬고 절반 속도로 계속한다 (그 계좌는 한 번 더). Max Drawdown 기준선에 가까운 계좌부터.
  5초 감시·위반 청산·잠금 같은 다른 호출은 멈추지 않는다.
- 하루 한 번: core.eod_flatten_runs(거래일당 1행). Worker가 중간에 재시작되면 마감 시각 전까지 남은 계좌를 이어서 한다.
- 강제 청산 체결은 거래일(최소 거래일·일일 결산 체결 수) 계산에서 뺀다 (forced_close_condition·is_forced_close):
  comment가 EOD_FLATTEN_COMMENT이거나, 그 계좌의 청산 호출 시각(core.eod_flatten_accounts) ± EOD_FLATTEN_MATCH_SECONDS 안의 청산.
"""

import asyncio
import logging
import os
import socket
import time as monotime
import uuid
from collections import deque
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal

from sqlalchemy import and_, false, func, or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.config import settings
from app.models import (
    AccountRiskState,
    EodFlattenAccount,
    EodFlattenRun,
    TradingAccount,
    TradingAccountTrade,
)

logger = logging.getLogger(__name__)

WORKER_ID = f"{socket.gethostname()}-{os.getpid()}"
# 이보다 오래 진행 소식이 없는 실행은 멈춘 것으로 보고 다른 Worker가 이어 받는다
STALE_CLAIM = timedelta(seconds=30)
# 청산 호출 기록에 끝 시각이 없을 때(호출 중 Worker가 죽음) 체결을 찾는 구간 길이
OPEN_CALL_WINDOW = timedelta(minutes=5)
CHALLENGE = "CHALLENGE"


# ── 시각 ─────────────────────────────────────────────────────────────


def _parse(value: str, fallback: time) -> time:
    try:
        parts = [int(x) for x in (value or "").split(":")]
        return time(parts[0], parts[1] if len(parts) > 1 else 0, parts[2] if len(parts) > 2 else 0)
    except (ValueError, IndexError):
        return fallback


def window(now: datetime) -> tuple[date, datetime, datetime] | None:
    """now가 강제 청산 시간 안이면 (거래일, 시작, 마감) (UTC), 아니면 None. 시각은 MT4 서버 시각."""
    from app.services import market_hours, trading_rules

    zone = market_hours.server_zone()
    local = now.astimezone(zone)
    start_t = _parse(settings.eod_flatten_start, time(23, 55))
    end_t = _parse(settings.eod_flatten_deadline, time(23, 58, 30))
    start = datetime.combine(local.date(), start_t, tzinfo=zone).astimezone(UTC)
    deadline = datetime.combine(local.date(), end_t, tzinfo=zone).astimezone(UTC)
    if not (start <= now < deadline):
        return None
    return trading_rules.trading_date(now), start, deadline


# ── 강제 청산 체결 찾기 (거래일 계산에서 뺀다) ─────────────────────────────


def _match() -> timedelta:
    return timedelta(seconds=max(settings.eod_flatten_match_seconds, 0))


def forced_close_condition(t=TradingAccountTrade):
    """거래 t의 청산이 장 마감 전 강제 청산인가 (SQL 조건)."""
    e = EodFlattenAccount
    margin = _match()
    in_call = (
        select(e.account_id)
        .where(
            e.account_id == t.account_id,
            t.close_time >= e.started_at - margin,
            t.close_time <= func.coalesce(e.finished_at, e.started_at + OPEN_CALL_WINDOW) + margin,
        )
        .exists()
    )
    comment = settings.eod_flatten_comment
    # comment가 비어 있는(NULL) 거래도 참/거짓으로 나오게 한다 (NOT NULL이 NULL이 되어 체결이 빠지지 않도록)
    by_comment = func.coalesce(t.comment, "").ilike(f"{comment}%") if comment else false()
    return and_(t.close_time.is_not(None), or_(by_comment, in_call))


async def close_windows(session: AsyncSession, account_id: uuid.UUID) -> list[tuple[datetime, datetime]]:
    """계좌의 강제 청산 호출 구간 (± EOD_FLATTEN_MATCH_SECONDS)."""
    margin = _match()
    rows = await session.execute(
        select(EodFlattenAccount.started_at, EodFlattenAccount.finished_at).where(EodFlattenAccount.account_id == account_id)
    )
    return [(start - margin, (end or start + OPEN_CALL_WINDOW) + margin) for start, end in rows]


def is_forced_close(trade: TradingAccountTrade, windows: list[tuple[datetime, datetime]]) -> bool:
    if trade.is_open or trade.close_time is None:
        return False
    comment = settings.eod_flatten_comment
    if comment and (trade.comment or "").lower().startswith(comment.lower()):
        return True
    return any(lo <= trade.close_time <= hi for lo, hi in windows)


# ── 실행 ─────────────────────────────────────────────────────────────


@dataclass
class _Target:
    account_id: uuid.UUID
    mt4_login: int
    server: str
    room: Decimal | None  # 평가금액 − Max Drawdown 기준선 (작을수록 먼저)
    retried: bool = False


async def _claim(session: AsyncSession, day: date, now: datetime) -> bool:
    inserted = await session.scalar(
        insert(EodFlattenRun)
        .values(trading_date=day, started_at=now, claimed_by=WORKER_ID, heartbeat_at=now)
        .on_conflict_do_nothing(index_elements=["trading_date"])
        .returning(EodFlattenRun.trading_date)
    )
    if inserted is None:
        inserted = await session.scalar(
            update(EodFlattenRun)
            .where(
                EodFlattenRun.trading_date == day,
                EodFlattenRun.finished_at.is_(None),
                or_(EodFlattenRun.claimed_by == WORKER_ID, EodFlattenRun.heartbeat_at < now - STALE_CLAIM),
            )
            .values(claimed_by=WORKER_ID, heartbeat_at=now)
            .returning(EodFlattenRun.trading_date)
        )
    await session.commit()
    return inserted is not None


def _open_position(data: dict | None, account: TradingAccount) -> bool:
    from app.services import mt4_ingest

    if data is not None:
        margin = mt4_ingest._dec(data.get("margin"))
        equity, balance = mt4_ingest._dec(data.get("equity")), mt4_ingest._dec(data.get("balance"))
    else:
        margin, equity, balance = account.margin, account.equity, account.balance
    if margin is not None and margin > 0:
        return True
    return equity is not None and balance is not None and equity != balance


async def _pick_targets(
    sessionmaker: async_sessionmaker[AsyncSession], day: date, deadline: datetime
) -> tuple[list[_Target], dict]:
    """열린 포지션이 있는 ACTIVE 챌린지 계좌 (이번 마감에 끝나는 대회·이미 호출한 계좌 제외), 기준선에 가까운 순."""
    from app.services import mt4, mt4_ingest, trading_rules

    info = {"active": 0, "balances_failed": 0}
    async with sessionmaker() as session:
        targets = await trading_rules._targets(
            session, TradingAccount.status == "ACTIVE", TradingAccount.tier == CHALLENGE
        )
        targets = [t for t in targets if t.period_end is None or t.period_end > deadline]
        done = set(
            await session.scalars(select(EodFlattenAccount.account_id).where(EodFlattenAccount.trading_date == day))
        )
        targets = [t for t in targets if t.account.id not in done]
        ids = [t.account.id for t in targets]
        floors = (
            dict((await session.execute(
                select(AccountRiskState.account_id, AccountRiskState.dd_floor).where(AccountRiskState.account_id.in_(ids))
            )).all())
            if ids else {}
        )
        has_open_trade = (
            set(await session.scalars(
                select(TradingAccountTrade.account_id)
                .where(TradingAccountTrade.account_id.in_(ids), TradingAccountTrade.is_open.is_(True))
                .distinct()
            ))
            if ids else set()
        )
    info["active"] = len(targets)
    by_server: dict[str, list] = {}
    for t in targets:
        by_server.setdefault(t.account.mt4_server, []).append(t)
    picked: list[_Target] = []
    for server, group in by_server.items():
        client = mt4.client_for(server)
        if not client.base_url or not client.api_key:
            continue
        errors: list = []
        async with client:
            fresh = await mt4_ingest._balances(
                client, [int(t.account.mt4_login) for t in group], errors=errors, on_fail="저장된 값으로 대상 선정"
            )
        info["balances_failed"] += len(errors)
        for t in group:
            data = fresh.get(int(t.account.mt4_login))
            if not (_open_position(data, t.account) or t.account.id in has_open_trade):
                continue
            equity = mt4_ingest._dec(data.get("equity")) if data else t.account.equity
            floor = floors.get(t.account.id)
            room = Decimal(equity) - Decimal(floor) if equity is not None and floor is not None else None
            picked.append(_Target(t.account.id, int(t.account.mt4_login), server, room))
    picked.sort(key=lambda x: (x.room is None, x.room if x.room is not None else 0))
    return picked, info


def _throttling_error(exc: Exception) -> bool:
    from app.services import mt4

    return isinstance(exc, mt4.Mt4Error) and (exc.status in (429, 503) or exc.status is None)


async def _record(
    sessionmaker: async_sessionmaker[AsyncSession], day: date, t: _Target, started: datetime,
    finished: datetime | None = None, ok: bool | None = None, error: str | None = None,
) -> None:
    async with sessionmaker() as session:
        values = {"mt4_login": t.mt4_login, "started_at": started, "finished_at": finished, "ok": ok, "error": error}
        stmt = insert(EodFlattenAccount).values(trading_date=day, account_id=t.account_id, **values)
        # 다시 시도할 때는 처음 시작 시각을 남긴다 (그 사이 체결도 강제 청산 구간)
        await session.execute(
            stmt.on_conflict_do_update(
                index_elements=["trading_date", "account_id"],
                set_={"finished_at": finished, "ok": ok, "error": error},
            )
        )
        await session.execute(
            update(EodFlattenRun).where(EodFlattenRun.trading_date == day).values(heartbeat_at=finished or started)
        )
        await session.commit()


async def run(sessionmaker: async_sessionmaker[AsyncSession], now: datetime | None = None) -> dict:
    """Worker 5초 주기. 강제 청산 시간이 되면 그날 한 번 청산을 끝까지(마감 시각까지) 하고 결과를 돌려준다."""
    from app.services import mt4

    if not settings.eod_flatten_enabled or not settings.risk_enforce:
        return {}
    now = now or datetime.now(UTC)
    found = window(now)
    if found is None:
        return {}
    day, _, deadline = found
    async with sessionmaker() as session:
        if not await _claim(session, day, now):
            return {}

    # 테스트처럼 now를 넘겨도 마감 시각을 맞게 보도록 시작 시각 + 흐른 시간으로 잰다
    began = monotime.monotonic()

    def clock() -> datetime:
        return now + timedelta(seconds=monotime.monotonic() - began)

    targets, info = await _pick_targets(sessionmaker, day, deadline)
    counts = {"targets": len(targets), "closed": 0, "failed": 0, "skipped": 0, "paused": 0}
    errors: dict[str, int] = {}
    if targets:
        logger.info(
            "장 마감 전 강제 청산 시작: 거래일 %s, ACTIVE 챌린지 %d개 중 열린 포지션 %d개 (마감 %s UTC)",
            day, info["active"], len(targets), f"{deadline:%H:%M:%S}",
        )
    queue = deque(targets)
    rps = max(settings.eod_flatten_max_rps, 0.1)
    pace = {"interval": 1.0 / rps, "next": monotime.monotonic(), "pause_until": 0.0}
    clients = {server: mt4.client_for(server) for server in {t.server for t in targets}}

    async def slot() -> bool:
        """다음 호출 차례까지 기다린다. 마감 시각이 지나면 False."""
        while True:
            current = monotime.monotonic()
            wait = max(pace["next"], pace["pause_until"]) - current
            if clock() + timedelta(seconds=max(wait, 0)) >= deadline:
                return False
            if wait <= 0:
                pace["next"] = max(pace["next"], current) + pace["interval"]
                return True
            await asyncio.sleep(wait)

    async def close_one(t: _Target) -> None:
        started = clock()
        await _record(sessionmaker, day, t, started)
        try:
            await clients[t.server].close_all(t.mt4_login, settings.eod_flatten_comment)
        except Exception as exc:  # noqa: BLE001 — 실패는 기록만 하고 다음 계좌로
            message = str(exc)[:500]
            if _throttling_error(exc) and not t.retried:
                # 서버가 버거워하면 이 작업만 쉬고 절반 속도로. 이 계좌는 맨 앞에서 한 번 더.
                t.retried = True
                counts["paused"] += 1
                pace["pause_until"] = monotime.monotonic() + max(settings.eod_flatten_pause_seconds, 0)
                pace["interval"] = 2.0 / rps
                logger.warning("장 마감 전 강제 청산: MT4 %s → %s초 쉬고 절반 속도로 계속", message[:120],
                               int(settings.eod_flatten_pause_seconds))
                await _record(sessionmaker, day, t, started, clock(), False, message)
                queue.appendleft(t)
                return
            counts["failed"] += 1
            key = (getattr(exc, "status", None) or type(exc).__name__)
            errors[str(key)] = errors.get(str(key), 0) + 1
            await _record(sessionmaker, day, t, started, clock(), False, message)
            return
        counts["closed"] += 1
        await _record(sessionmaker, day, t, started, clock(), True, None)

    async def lane() -> None:
        while queue:
            if not await slot():
                return
            if not queue:
                return
            await close_one(queue.popleft())

    if targets:
        for client in clients.values():
            await client.__aenter__()
        try:
            lanes = max(settings.eod_flatten_concurrency, 1)
            await asyncio.gather(*(lane() for _ in range(lanes)))
        finally:
            for client in clients.values():
                await client.__aexit__(None, None, None)
    counts["skipped"] = len(queue)
    result = {"active": info["active"], "balances_failed": info["balances_failed"], "errors": errors,
              "paused": counts["paused"], "seconds": round(monotime.monotonic() - began, 1)}
    async with sessionmaker() as session:
        # Worker가 중간에 이어 받았을 수 있으니 합계는 계좌별 기록으로 센다
        e = EodFlattenAccount
        done = (await session.execute(
            select(
                func.count().filter(e.ok.is_(True)), func.count().filter(e.ok.is_not(True)), func.count()
            ).where(e.trading_date == day)
        )).one()
        await session.execute(
            update(EodFlattenRun)
            .where(EodFlattenRun.trading_date == day)
            .values(
                finished_at=clock(), heartbeat_at=clock(), targets=done[2] + counts["skipped"],
                closed=done[0], failed=done[1], skipped=counts["skipped"], result=result,
            )
        )
        await session.commit()
    if counts["skipped"]:
        logger.warning(
            "장 마감 전 강제 청산: 마감 시각까지 %d개 계좌를 호출하지 못함 (위반 계좌는 07:00 판정 뒤 기존 청산이 처리)",
            counts["skipped"],
        )
    if targets:
        logger.info("장 마감 전 강제 청산 끝: 거래일 %s %s %s", day, counts, result)
    return counts
