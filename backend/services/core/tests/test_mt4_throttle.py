"""MT4 demo 429 대책 (2026-12-17 사용자 결정).

- demo 대량 수집만 속도 제한·쉬기, 감시·잠금·청산 같은 명령 호출은 기다리지 않는다.
- 마감 뒤 챌린지 수집: 서버가 바빠 실패한 계좌는 대기열 뒤로 보내 같은 주기 안에서 한 번 더 받는다.
- 실패 계좌 재시도 시각은 계좌마다 흩는다. 오래 못 받으면 관리자 경고.
- live(펀디드) 5초 감시: 일괄 조회가 연속 실패하면 계좌별로 받고 경고 메일.
- 읽기 전용 잠금이 429면 짧게 다시 시도.
"""

import asyncio
import time
import uuid
from datetime import UTC, date, datetime, timedelta

import httpx
import pytest

from app.config import settings
from app.jobs import mt4 as mt4_jobs
from app.services import market_hours, mt4, mt4_ingest, ops_alert, trading_rules
from tests.test_admin_users import admin_headers  # noqa: F401
from tests.test_challenge_ingest import _challenge, _orders_calls, _started_at
from tests.test_challenge_orders import POOL_START, buyer, fake_mt4, round_  # noqa: F401
from tests.test_login import member  # noqa: F401
from tests.test_mt4_ingest import _bal, _order, _sync, active, broker  # noqa: F401

A, B = POOL_START, POOL_START + 1


@pytest.fixture
def throttle(monkeypatch):
    monkeypatch.setattr(settings, "mt4_demo_max_rps", 1000)
    monkeypatch.setattr(settings, "mt4_demo_cooldown_seconds", 0.3)
    mt4.reset_throttle()
    yield
    mt4.reset_throttle()


@pytest.fixture
def alerts(monkeypatch):
    sent: list[dict] = []

    async def fake_send(sessionmaker, *, title, detail, now=None, sender=None):
        sent.append({"title": title, "detail": detail})
        return 1

    monkeypatch.setattr(ops_alert, "send", fake_send)
    mt4_ingest._warned_points.clear()  # 같은 마감 시점 경고는 프로세스에서 한 번만 → 테스트마다 비운다
    return sent


def _client(handler):
    return mt4.Mt4Client(mt4.DEMO, "https://mt4-demo.test", "k", httpx.MockTransport(handler))


# ── 속도 제한·쉬기 ─────────────────────────────────────────────────


def test_bulk_waits_during_cooldown_but_commands_do_not(throttle):
    calls: list[str] = []

    def handler(request):
        calls.append(request.url.path)
        if request.url.path.endswith("/balances") and len(calls) == 1:
            return httpx.Response(429, json={"Code": "TooManyRequests"})
        return httpx.Response(200, json={"balances": []} if request.url.path.endswith("/balances") else {})

    client = _client(handler)

    async def scenario():
        with pytest.raises(mt4.Mt4Error):
            await client.balances([1])  # 5초 감시: 429 → 대량 수집 쉬기 시작
        assert mt4.cooling_down()
        started = time.monotonic()
        await client.set_read_only(1, True)  # 명령: 쉬는 중에도 바로 나간다
        assert time.monotonic() - started < 0.2
        with mt4.bulk():
            started = time.monotonic()
            await client.balances([1])  # 대량 수집: 쉬기가 끝날 때까지 기다린다
            waited = time.monotonic() - started
        return waited

    waited = asyncio.run(scenario())
    assert waited >= 0.2
    assert calls == ["/api/mt4/accounts/balances", "/api/mt4/accounts/1/readonly", "/api/mt4/accounts/balances"]


def test_timeout_also_pauses_bulk_and_servers_are_separate(throttle):
    """demo 쉬기는 live에 번지지 않는다 (여기선 MT4_LIVE_MAX_RPS=0: live 제한 끔)."""
    def handler(request):
        raise httpx.ReadTimeout("slow", request=request)

    async def scenario():
        with pytest.raises(mt4.Mt4Error):
            await _client(handler).server_time()
        assert mt4.cooling_down(mt4.DEMO)
        live = mt4.Mt4Client(mt4.LIVE, "https://mt4-live.test", "k", httpx.MockTransport(handler))
        with pytest.raises(mt4.Mt4Error):
            await live.server_time()
        assert not mt4.cooling_down(mt4.LIVE)

    asyncio.run(scenario())


def test_rate_limit_spaces_bulk_calls(monkeypatch):
    monkeypatch.setattr(settings, "mt4_demo_max_rps", 20)  # 0.05초 간격
    mt4.reset_throttle()
    client = _client(lambda r: httpx.Response(200, json=[]))

    async def scenario():
        started = time.monotonic()
        with mt4.bulk():
            await asyncio.gather(*(client.open_orders(i) for i in range(6)))
        return time.monotonic() - started

    assert asyncio.run(scenario()) >= 0.2
    mt4.reset_throttle()


def test_live_bulk_is_throttled_but_watch_and_commands_never_wait(monkeypatch):
    """펀디드 계좌 누적 대비: live 대량 수집(1분 펀디드 수집)도 속도 제한·쉬기, 5초 감시·잠금·청산은 기다리지 않는다."""
    monkeypatch.setattr(settings, "mt4_live_max_rps", 1000)
    monkeypatch.setattr(settings, "mt4_live_cooldown_seconds", 0.3)
    mt4.reset_throttle()
    calls: list[str] = []

    def handler(request):
        calls.append(request.url.path)
        if len(calls) == 1:
            return httpx.Response(429, json={"Code": "TooManyRequests"})
        return httpx.Response(200, json={"balances": []} if request.url.path.endswith("/balances") else {})

    live = mt4.Mt4Client(mt4.LIVE, "https://mt4-live.test", "k", httpx.MockTransport(handler))

    async def scenario():
        with mt4.bulk(), pytest.raises(mt4.Mt4Error):
            await live.all_orders(1, "a", "b")  # 1분 수집 중 429 → live 대량 수집만 쉼
        assert mt4.cooling_down(mt4.LIVE) and not mt4.cooling_down(mt4.DEMO)
        started = time.monotonic()
        await live.balances([1])  # 5초 감시
        await live.set_read_only(1, True)  # 잠금
        assert time.monotonic() - started < 0.2
        with mt4.bulk():
            started = time.monotonic()
            await live.balances([1])
            return time.monotonic() - started

    assert asyncio.run(scenario()) >= 0.2
    mt4.reset_throttle()


# ── 마감 뒤 챌린지 수집 ─────────────────────────────────────────────


def test_busy_account_is_requeued_within_the_same_run(round_, active, broker, throttle):  # noqa: F811
    day_end = trading_rules.day_bounds(trading_rules.trading_date(_started_at(round_)))[1]
    broker.orders[A] = [_order(9101)]
    broker.orders[B] = [_order(9102)]
    hits = {"n": 0}
    inner = broker.handler

    def handler(request):
        if request.url.path == f"/api/mt4/accounts/{A}/orders/all":
            hits["n"] += 1
            if hits["n"] == 1:
                broker.paths.append(request.url.path)
                return httpx.Response(429, json={"Code": "TooManyRequests"})
        return inner(request)

    mt4.set_transport(httpx.MockTransport(handler))
    result = _challenge(day_end + timedelta(minutes=1))
    # A는 429 → 대기열 뒤로 → 쉬었다가 다시 받아 성공. 실패로 남지 않는다.
    assert result["ok"] == 2 and result["failed"] == 0
    assert len(_orders_calls(broker, A)) == 2 and len(_orders_calls(broker, B)) == 1
    assert _sync(active[A])["consecutive_failures"] == 0


def test_busy_twice_is_recorded_and_retry_time_is_spread(round_, active, broker, throttle):  # noqa: F811
    day_end = trading_rules.day_bounds(trading_rules.trading_date(_started_at(round_)))[1]
    broker.orders_errors[A] = 429
    result = _challenge(day_end + timedelta(minutes=1))
    assert result["ok"] == 1 and result["failed"] == 1
    assert len(_orders_calls(broker, A)) == 2  # 한 번 더 받아 보고 실패 기록
    assert _sync(active[A])["consecutive_failures"] == 1
    target = mt4_ingest.Target(uuid.UUID(active[A]), "demo", A, "ACTIVE", day_end, None, None, None)
    ct = mt4_ingest.ChallengeTarget(target, None, None, None, consecutive_failures=1, last_error_at=None)
    wait = mt4_ingest._retry_wait(ct)
    assert timedelta(minutes=2) <= wait < timedelta(minutes=3)
    assert wait.seconds - 120 == uuid.UUID(active[A]).int % 60


def test_overdue_accounts_warn_once(round_, active, broker, alerts):  # noqa: F811
    day_end = trading_rules.day_bounds(trading_rules.trading_date(_started_at(round_)))[1]
    broker.orders_errors[A] = 500
    _challenge(day_end + timedelta(minutes=1))
    assert not alerts  # 아직 기한 전
    later = day_end + timedelta(minutes=1 + settings.mt4_challenge_ingest_warn_minutes, seconds=1)
    _challenge(later)
    assert len(alerts) == 1 and "1개 계좌" in alerts[0]["title"] and str(A) in alerts[0]["detail"]
    _challenge(later + timedelta(minutes=5))
    assert len(alerts) == 1  # 같은 마감은 한 번만


def test_market_closed_accounts_warn_only_after_open(round_, active, broker, alerts):  # noqa: F811
    """장 닫힘 오류로 못 받은 계좌는 장이 닫힌 동안 경고하지 않고, 장이 열린 뒤 기한이 지나야 경고한다."""
    day_end = trading_rules.day_bounds(trading_rules.trading_date(_started_at(round_)))[1]
    broker.orders_errors[A] = 400
    broker.orders_error_bodies[A] = {"message": "Symbol XAUUSD.ao not found (RET_ERROR)"}
    _challenge(day_end + timedelta(minutes=1))
    assert _sync(active[A])["consecutive_failures"] == 1
    later = day_end + timedelta(minutes=1 + settings.mt4_challenge_ingest_warn_minutes, seconds=1)
    assert market_hours.is_closed(later)  # 서버 00:46 — 일일 휴식
    _challenge(later)
    assert not alerts
    opens = market_hours.next_open(day_end)
    _challenge(opens + timedelta(minutes=settings.mt4_challenge_ingest_warn_minutes, seconds=1))
    assert len(alerts) == 1 and str(A) in alerts[0]["detail"]


def test_ended_contest_accounts_first():
    now = trading_rules.day_bounds(trading_rules.trading_date(datetime.now(UTC)))[0]
    mk = lambda login, status: mt4_ingest.Target(uuid.uuid4(), "demo", login, status, now, None, None, None)  # noqa: E731
    due = [mk(3, "ACTIVE"), mk(5, "CLOSED"), mk(1, "ACTIVE"), mk(4, "FAILED")]
    due.sort(key=lambda t: (t.tradable, t.mt4_login))
    assert [t.mt4_login for t in due] == [4, 5, 1, 3]


# ── live(펀디드) 5초 감시 보완 ───────────────────────────────────────


class _LiveClient:
    server = mt4.LIVE

    def __init__(self):
        self.single: list[int] = []

    async def balance(self, login):
        self.single.append(login)
        return {"login": login, "balance": 1000, "equity": 990}


def test_live_watch_falls_back_per_account_after_three_failures(alerts):
    trading_rules._live_watch.update(failures=0, alerted=False, since=None)
    client = _LiveClient()
    err = mt4.Mt4Error("get_balances", "Too Many Requests", 429)
    now = datetime.now(UTC)

    def run(errors, balances=None):
        return asyncio.run(trading_rules._live_watch_fallback(None, client, [11, 12], balances or {}, errors, now))

    assert run([err]) == {} and run([err]) == {}
    assert not client.single and not alerts
    got = run([err])  # 3번째: 계좌별로 받고 경고 1통
    assert set(got) == {11, 12} and client.single == [11, 12]
    assert len(alerts) == 1 and "연속 실패" in alerts[0]["title"]
    run([err])  # 계속 실패: 계좌별로 받지만 메일은 다시 안 보냄
    assert len(client.single) == 4 and len(alerts) == 1
    ok = {11: {"equity": 1}, 12: {"equity": 2}}
    assert run([], ok) == ok  # 복구: 복구 메일, 상태 초기화
    assert len(alerts) == 2 and "복구" in alerts[1]["title"]
    assert trading_rules._live_watch["failures"] == 0
    run([], ok)
    assert len(alerts) == 2


def test_live_watch_fallback_is_capped_to_riskiest_accounts(alerts, monkeypatch):
    """펀디드 계좌가 늘어도 계좌별 보완 조회는 5초당 RISK_LIVE_WATCH_FALLBACK_MAX개까지, 넘겨받은 순서(위험한 순)대로."""
    monkeypatch.setattr(settings, "risk_live_watch_fallback_after", 1)
    monkeypatch.setattr(settings, "risk_live_watch_fallback_max", 2)
    trading_rules._live_watch.update(failures=0, alerted=False, since=None)
    client = _LiveClient()
    err = mt4.Mt4Error("get_balances", "Too Many Requests", 429)
    got = asyncio.run(
        trading_rules._live_watch_fallback(None, client, [30, 10, 20, 40], {}, [err], datetime.now(UTC))
    )
    assert client.single == [30, 10] and set(got) == {30, 10}
    assert len(alerts) == 1 and "나머지 2개" in alerts[0]["detail"]
    trading_rules._live_watch.update(failures=0, alerted=False, since=None)


def test_by_risk_orders_closest_to_limit_first():
    from decimal import Decimal
    from types import SimpleNamespace

    now = datetime.now(UTC)

    def target(login, equity, floor, tier=trading_rules.FUNDED):
        acc = SimpleNamespace(id=login, mt4_login=str(login), equity=equity, capital=Decimal(10000), tier=tier)
        state = SimpleNamespace(dd_floor=floor, current_trading_date=date.min, close_checked_date=None, close_balance=None)
        return trading_rules.Target(acc, None, None, None, None), state

    rows = [
        target(1, Decimal(9800), Decimal(9000)),   # 여유 800
        target(2, Decimal(9100), Decimal(9000)),   # 여유 100 (가장 위험)
        target(3, None, Decimal(9000)),            # 평가금액 모름 → 맨 앞
        target(4, Decimal(9500), None),            # 볼 한도 없음 → 맨 뒤
    ]
    states = {t.account.id: st for t, st in rows}
    ordered = trading_rules.by_risk([t for t, _ in rows], states, now)
    assert [t.account.id for t in ordered] == [3, 2, 1, 4]


# ── 잠금 짧은 재시도 ─────────────────────────────────────────────────


class _LockClient:
    server = mt4.DEMO

    def __init__(self, fails: list[int | None]):
        self.fails = list(fails)
        self.calls = 0

    async def set_read_only(self, login, value):
        self.calls += 1
        if self.fails:
            status = self.fails.pop(0)
            raise mt4.Mt4Error("readonly", "x", status)


def test_lock_retries_on_429_and_timeout_only():
    c = _LockClient([429, None])
    asyncio.run(mt4_jobs._set_read_only(c, 1, True))
    assert c.calls == 3
    c = _LockClient([400])
    with pytest.raises(mt4.Mt4Error):
        asyncio.run(mt4_jobs._set_read_only(c, 1, True))
    assert c.calls == 1
    c = _LockClient([429, 429, 429])
    with pytest.raises(mt4.Mt4Error):
        asyncio.run(mt4_jobs._set_read_only(c, 1, True))
    assert c.calls == settings.mt4_lock_retry_attempts
