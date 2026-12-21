"""장 마감 전 챌린지 포지션 강제 청산 (eod_flatten, 2026-12-21 사용자 결정)."""

import asyncio
import uuid
from datetime import UTC, datetime, time, timedelta
from zoneinfo import ZoneInfo

import httpx
import pytest
from app.config import settings
from app.services import eod_flatten, trading_rules

from tests.conftest import run_sql
from tests.test_admin_users import admin_headers  # noqa: F401
from tests.test_challenge_orders import (  # noqa: F401
    POOL_START,
    buyer,
    fake_mt4,
    round_,
)
from tests.test_login import member  # noqa: F401
from tests.test_mt4_ingest import _bal, active, broker  # noqa: F401

A, B = POOL_START, POOL_START + 1
ATHENS = ZoneInfo("Europe/Athens")


def _server_time(days_ahead: int, at: time) -> datetime:
    """오늘(서버 날짜)부터 days_ahead일 뒤 서버 시각 at (UTC). 대회 기간(내일~6일 뒤) 안으로 잡는다."""
    day = datetime.now(ATHENS).date() + timedelta(days=days_ahead)
    return datetime.combine(day, at, tzinfo=ATHENS).astimezone(UTC)


IN_WINDOW = _server_time(3, time(23, 55, 5))


def _run(now):
    from app import db

    db.get_engine()
    return asyncio.run(eod_flatten.run(db._sessionmaker, now))


@pytest.fixture
def enabled(monkeypatch):
    monkeypatch.setattr(settings, "eod_flatten_enabled", True)
    monkeypatch.setattr(settings, "eod_flatten_max_rps", 100)
    monkeypatch.setattr(settings, "eod_flatten_pause_seconds", 0)


def _closes(broker):  # noqa: F811
    return [p for m, p, _ in broker.fake.calls if p.endswith("/orders-pending/close")]


def _capture_comments(broker):  # noqa: F811
    comments = []
    real = broker.fake.handler

    def handler(request):
        if request.url.path.endswith("/orders-pending/close"):
            comments.append(request.url.params.get("comment"))
        return real(request)

    broker.fake.handler = handler
    return comments


def test_window_is_server_time():
    day = datetime(2026, 12, 21, tzinfo=UTC).date()
    winter = datetime(2026, 12, 21, 21, 55, 0, tzinfo=UTC)  # 서버 23:55 = 06:55 KST
    assert eod_flatten.window(winter) == (day, winter, datetime(2026, 12, 21, 21, 58, 30, tzinfo=UTC))
    assert eod_flatten.window(winter - timedelta(seconds=1)) is None
    assert eod_flatten.window(datetime(2026, 12, 21, 21, 58, 30, tzinfo=UTC)) is None
    # 여름 시간에는 서버 23:55 = 20:55 UTC
    assert eod_flatten.window(datetime(2027, 7, 1, 20, 56, tzinfo=UTC)) is not None
    # 토·일도 돈다
    assert eod_flatten.window(datetime(2026, 12, 26, 21, 56, tzinfo=UTC)) is not None


def test_closes_only_accounts_with_open_positions(enabled, active, broker):  # noqa: F811
    comments = _capture_comments(broker)
    readonly_before = sum(1 for m, p, _ in broker.fake.calls if p.endswith("/readonly"))
    broker.fake.open_positions[A] = [{"order": 3}]
    broker.balances[A] = _bal(A, 100000, 99950, margin=500)
    broker.balances[B] = _bal(B, 100000, 100000, margin=0)

    result = _run(IN_WINDOW)
    assert result["targets"] == 1 and result["closed"] == 1 and result["failed"] == 0 and result["skipped"] == 0
    assert _closes(broker) == [f"/api/mt4/accounts/{A}/orders-pending/close"]
    assert comments == ["End of Day Close"]
    # 잠그지 않는다: 읽기 전용 호출 없음, 계좌는 그대로 ACTIVE
    assert sum(1 for m, p, _ in broker.fake.calls if p.endswith("/readonly")) == readonly_before
    assert {r["status"] for r in run_sql("select status from core.trading_accounts")} == {"ACTIVE"}
    run = run_sql("select * from core.eod_flatten_runs")[0]
    assert run["finished_at"] is not None and run["targets"] == 1 and run["closed"] == 1
    row = run_sql("select * from core.eod_flatten_accounts")[0]
    assert row["mt4_login"] == A and row["ok"] is True and row["finished_at"] >= row["started_at"]

    # 같은 날 두 번 돌지 않는다
    broker.fake.open_positions[A] = [{"order": 4}]
    assert _run(IN_WINDOW + timedelta(seconds=30)) == {}
    assert len(_closes(broker)) == 1


def test_does_nothing_outside_window_or_when_disabled(active, broker, monkeypatch):  # noqa: F811
    broker.balances[A] = _bal(A, 100000, 99950, margin=500)
    assert _run(IN_WINDOW) == {}  # 기본 꺼짐
    monkeypatch.setattr(settings, "eod_flatten_enabled", True)
    assert _run(IN_WINDOW - timedelta(minutes=10)) == {}
    assert _run(IN_WINDOW + timedelta(minutes=4)) == {}  # 23:59:05, 마감 시각 지남
    assert _closes(broker) == []
    assert run_sql("select count(*) as n from core.eod_flatten_runs")[0]["n"] == 0


def test_skips_contest_ending_at_this_close(enabled, round_, active, broker):  # noqa: F811
    """이번 마감에 끝나는 대회 계좌는 대회 종료 청산이 하므로 건드리지 않는다."""
    run_sql("update core.challenges set end_at = $1 where id = $2", IN_WINDOW, round_["challenge_id"])
    broker.balances[A] = _bal(A, 100000, 99950, margin=500)
    result = _run(IN_WINDOW)
    assert result["targets"] == 0 and _closes(broker) == []


def test_throttled_call_pauses_and_retries_once(enabled, active, broker):  # noqa: F811
    real = broker.fake.handler
    hits = {"n": 0}

    def handler(request):
        if request.url.path.endswith(f"/{A}/orders-pending/close") and hits["n"] == 0:
            hits["n"] += 1
            return httpx.Response(429, json={"message": "Too many requests"})
        return real(request)

    broker.fake.handler = handler
    broker.balances[A] = _bal(A, 100000, 99950, margin=500)
    broker.balances[B] = _bal(B, 100000, 100010, margin=500)
    result = _run(IN_WINDOW)
    assert result["paused"] == 1 and result["closed"] == 2 and result["failed"] == 0
    assert sorted(broker.fake.closed_all) == [A, B]


def test_failure_is_recorded_without_retry(enabled, active, broker):  # noqa: F811
    real = broker.fake.handler

    calls = []

    def handler(request):
        if request.url.path.endswith(f"/{A}/orders-pending/close"):
            calls.append(request.url.path)
            return httpx.Response(400, json={"message": "Failed to close open orders"})
        return real(request)

    broker.fake.handler = handler
    broker.balances[A] = _bal(A, 100000, 99950, margin=500)
    result = _run(IN_WINDOW)
    assert result["failed"] == 1 and result["closed"] == 0 and len(calls) == 1
    row = run_sql("select * from core.eod_flatten_accounts")[0]
    assert row["ok"] is False and "Failed to close" in row["error"]
    # 작업 큐에 재시도·잠금 작업을 넣지 않는다
    assert run_sql("select count(*) as n from core.jobs where kind = 'mt4.close_all_and_lock'")[0]["n"] == 0


def test_stops_at_deadline(enabled, active, broker, monkeypatch):  # noqa: F811
    monkeypatch.setattr(settings, "eod_flatten_max_rps", 1)
    monkeypatch.setattr(settings, "eod_flatten_concurrency", 1)
    broker.balances[A] = _bal(A, 100000, 99950, margin=500)
    broker.balances[B] = _bal(B, 100000, 99990, margin=500)
    near_deadline = _server_time(3, time(23, 58, 29, 500000))
    result = _run(near_deadline)
    assert result["targets"] == 2 and result["closed"] == 1 and result["skipped"] == 1
    run = run_sql("select * from core.eod_flatten_runs")[0]
    assert run["skipped"] == 1 and run["targets"] == 2


def test_closest_to_drawdown_floor_first(enabled, active, broker, monkeypatch):  # noqa: F811
    monkeypatch.setattr(settings, "eod_flatten_concurrency", 1)
    for login, floor in ((A, 90000), (B, 99000)):
        run_sql(
            "insert into core.account_risk_state (account_id, capital, dd_amount, dd_floor, current_trading_date, "
            "day_start_balance, day_start_equity) values ($1, 100000, 10000, $2, current_date, 100000, 100000)",
            uuid.UUID(active[login]), floor,
        )
    broker.balances[A] = _bal(A, 100000, 99950, margin=500)
    broker.balances[B] = _bal(B, 100000, 99950, margin=500)
    _run(IN_WINDOW)
    assert broker.fake.closed_all == [B, A]  # B가 기준선에 더 가깝다


def _trade(account_id, order, open_time, close_time, comment=None):
    run_sql(
        "insert into core.trading_account_trades (account_id, mt4_order, mt4_login, type, action, is_open, symbol, "
        "volume, open_time, close_time, profit, comment) values ($1, $2, $3, 'Buy', 'BUY', false, 'BTCUSD.ce', 1, $4, $5, 0, $6)",
        uuid.UUID(account_id), order, A, open_time, close_time, comment,
    )


def test_forced_close_fill_is_not_a_trading_day(enabled, active, broker):  # noqa: F811
    """23:55 뒤에 연 포지션이 다음 날 강제 청산되면 진입한 날만 거래일이다."""
    broker.balances[A] = _bal(A, 100000, 99950, margin=500)
    _run(IN_WINDOW)  # A 강제 청산 기록 (호출 시각 = IN_WINDOW 근처)
    day2 = trading_rules.trading_date(IN_WINDOW)
    opened = IN_WINDOW - timedelta(days=1) + timedelta(minutes=3)  # 전날 서버 23:58
    _trade(active[A], 7001, opened, IN_WINDOW + timedelta(seconds=1))  # 강제 청산 체결
    _trade(active[A], 7002, opened, IN_WINDOW - timedelta(days=2), comment="End of Day Close")  # comment로도 찾는다
    _trade(active[A], 7003, IN_WINDOW - timedelta(hours=3), IN_WINDOW - timedelta(hours=2))  # 회원이 직접 한 거래

    from app import db
    from app.models import TradingAccountTrade
    from sqlalchemy import select

    async def check():
        async with db._sessionmaker() as session:
            start, end = trading_rules.day_bounds(day2)
            fills = await trading_rules._fills(session, uuid.UUID(active[A]), start, end)
            windows = await eod_flatten.close_windows(session, uuid.UUID(active[A]))
            trades = {t.mt4_order: t for t in await session.scalars(select(TradingAccountTrade))}
            return fills, windows, trades

    fills, windows, trades = asyncio.run(check())
    assert fills == 2  # 7003 진입·청산만 (7001 강제 청산 제외)
    assert eod_flatten.is_forced_close(trades[7001], windows)
    assert eod_flatten.is_forced_close(trades[7002], windows)
    assert not eod_flatten.is_forced_close(trades[7003], windows)

    from app.services import challenge_evaluation as ce

    ctx = ce.EvaluationContext.__new__(ce.EvaluationContext)
    ctx.trades = [trades[7001], trades[7003]]
    ctx.forced_close_windows = windows
    ctx.period_start = IN_WINDOW - timedelta(days=5)
    ctx.period_end = IN_WINDOW + timedelta(days=1)
    assert ce.trading_days(ctx) == {trading_rules.trading_date(opened), day2}
    ctx.trades = [trades[7001]]
    assert ce.trading_days(ctx) == {trading_rules.trading_date(opened)}
