"""챌린지 계좌 거래 내역 수집 (2026-12-02): 1분 수집에서 빼고 마감·종료·청산 뒤에만 받는다.

웹 Details(refresh=true)와 백오피스 '새로 받기'는 그 계좌만 바로 받는다.
"""

import asyncio
import uuid
from datetime import UTC, datetime, timedelta

from app.services import market_hours, mt4_ingest, trading_rules
from tests.conftest import run_sql
from tests.test_admin_users import admin_headers  # noqa: F401
from tests.test_challenge_orders import POOL_START, _work, buyer, fake_mt4, round_  # noqa: F401
from tests.test_login import member  # noqa: F401
from tests.test_mt4_ingest import _bal, _order, _sync, active, broker  # noqa: F401

A, B = POOL_START, POOL_START + 1


def _db():
    from app import db

    db.get_engine()
    return db._sessionmaker


def _challenge(now):
    return asyncio.run(mt4_ingest.run_challenge(_db(), now))


def _minute(now=None):
    return asyncio.run(mt4_ingest.run(_db(), now))


def _orders_calls(broker, login=None):  # noqa: F811
    return [p for p in broker.paths if p.endswith("/orders/all") and (login is None or f"/{login}/" in p)]


def _started_at(round_):  # noqa: F811
    return run_sql("select started_at from core.challenges where id = $1", round_["challenge_id"])[0]["started_at"]


def test_minute_ingest_skips_challenge_but_collects_funded(active, broker):  # noqa: F811
    assert _minute()["accounts"] == 0
    assert not _orders_calls(broker)
    run_sql("update core.trading_accounts set tier = 'FUNDED' where mt4_login = $1", B)
    result = _minute()
    assert result["accounts"] == 1 and result["ok"] == 1
    assert _orders_calls(broker) == [f"/api/mt4/accounts/{B}/orders/all"]


def test_collects_after_each_trading_day_close(round_, active, broker):  # noqa: F811
    started = _started_at(round_)
    day_end = trading_rules.day_bounds(trading_rules.trading_date(started))[1]
    broker.orders[A] = [_order(9002, close="2026-11-19T09:30:00Z")]
    broker.balances[A] = _bal(A, 100120, 100120)

    # 장중에는 받지 않는다
    assert _challenge(started + timedelta(minutes=1))["accounts"] == 0
    assert _challenge(day_end + timedelta(seconds=30))["accounts"] == 0  # 마감 + 대기 1분 전
    assert not _orders_calls(broker)

    # 마감 + 1분: 두 계좌를 한 번씩 받는다 (잔고는 일괄 조회 1번)
    t1 = day_end + timedelta(minutes=1)
    result = _challenge(t1)
    assert result == {"accounts": 2, "ok": 2, "failed": 0, "trades": 1, "unconfigured": 0}
    assert len(_orders_calls(broker)) == 2 and broker.paths.count("/api/mt4/accounts/balances") == 1
    assert _sync(active[A])["last_synced_at"] == t1 and _sync(active[A])["final_synced_at"] is None
    assert run_sql("select count(*) n from core.trading_account_trades where mt4_login = $1", A)[0]["n"] == 1

    # 같은 마감은 다시 받지 않고, 다음 마감 뒤에 또 받는다
    assert _challenge(t1 + timedelta(minutes=1))["accounts"] == 0
    assert _challenge(t1 + timedelta(hours=12))["accounts"] == 0
    assert _challenge(day_end + timedelta(days=1, minutes=1))["accounts"] == 2


def test_failure_backs_off(round_, active, broker):  # noqa: F811
    day_end = trading_rules.day_bounds(trading_rules.trading_date(_started_at(round_)))[1]
    broker.orders_errors[A] = 500
    t1 = day_end + timedelta(minutes=1)
    result = _challenge(t1)
    assert result["ok"] == 1 and result["failed"] == 1
    assert _sync(active[A])["consecutive_failures"] == 1
    # 실패한 계좌는 2분 뒤에 다시 받는다
    assert _challenge(t1 + timedelta(minutes=1))["accounts"] == 0
    del broker.orders_errors[A]
    assert _challenge(t1 + timedelta(minutes=3))["ok"] == 1
    assert _sync(active[A])["consecutive_failures"] == 0


def test_after_contest_end_collects_once_then_stops(client, admin_headers, round_, active, broker):  # noqa: F811
    # 종료 직전 평가금액 (평가금액 감시가 1분마다 저장한 값)
    before_end = datetime.now(UTC) - timedelta(seconds=10)
    run_sql(
        "update core.trading_accounts set balance = 100000, equity = 101500, equity_updated_at = $2 where id = $1",
        uuid.UUID(active[A]), before_end,
    )
    broker.fake.open_positions[A] = [{"order": 3}]
    assert client.post(f"/api/v1/admin/challenges/{round_['challenge_id']}/close", headers=admin_headers).status_code == 200
    _work(rounds=2)  # 전량 청산·잠금
    closed_at = run_sql("select closed_at from core.challenges where id = $1", round_["challenge_id"])[0]["closed_at"]
    done = max(r["finished_at"] for r in run_sql("select finished_at from core.jobs where kind = 'mt4.close_all_and_lock'"))

    # 종료·청산 + 1분 전에는 받지 않는다
    assert _challenge(closed_at + timedelta(seconds=30))["accounts"] == 0
    broker.orders[A] = [_order(9007, close="2026-11-19T11:00:00Z", profit=1500)]
    broker.balances[A] = _bal(A, 101500, 101500)
    t1 = max(closed_at, done) + timedelta(minutes=1)
    assert _challenge(t1)["accounts"] == 2
    # 다 받았으면 멈춘다 → 자동 최종 판정 대상
    assert _sync(active[A])["final_synced_at"] == t1
    assert _challenge(t1 + timedelta(minutes=1))["accounts"] == 0
    assert run_sql("select count(*) n from core.trading_account_trades where mt4_order = 9007")[0]["n"] == 1
    # 종료 직전 값은 이력으로 남는다 (Leaderboard·최종 판정은 종료 시각 이전 마지막 값)
    snaps = run_sql(
        "select taken_at, equity from core.trading_account_equity_snapshots where account_id = $1 order by taken_at",
        uuid.UUID(active[A]),
    )
    assert (snaps[0]["taken_at"], float(snaps[0]["equity"])) == (before_end, 101500)


def test_already_synced_account_is_marked_finished(client, admin_headers, round_, active, broker):  # noqa: F811
    """종료 뒤에 이미 받았으면(예: 새로 받기) MT4를 다시 부르지 않고 끝난 것으로 표시한다."""
    assert client.post(f"/api/v1/admin/challenges/{round_['challenge_id']}/close", headers=admin_headers).status_code == 200
    _work(rounds=2)
    later = datetime.now(UTC) + timedelta(minutes=5)
    for account_id in active.values():
        run_sql(
            "insert into core.trading_account_sync (account_id, last_synced_at) values ($1, $2)",
            uuid.UUID(account_id), later,
        )
    assert _challenge(later + timedelta(seconds=1))["accounts"] == 0
    assert not _orders_calls(broker)
    assert _sync(active[A])["final_synced_at"] is not None


def test_details_refresh_for_trading_challenge_account(client, admin_headers, buyer, active, broker):  # noqa: F811
    broker.orders[A] = [_order(9002, close="2026-11-19T09:30:00Z")]
    broker.balances[A] = _bal(A, 100120, 100130)
    url = f"/api/v1/accounts/{active[A]}/trades"

    # refresh 없이는 저장된 값만
    assert client.get(url, headers=buyer).json()["total"] == 0
    assert not _orders_calls(broker)

    # Details: 그 계좌만 MT4에서 받아 저장하고 돌려준다
    res = client.get(url, headers=buyer, params={"refresh": "true"})
    assert res.status_code == 200 and res.json()["total"] == 1
    assert _orders_calls(broker) == [f"/api/mt4/accounts/{A}/orders/all"]
    assert f"/api/mt4/accounts/{A}/balance" in broker.paths
    detail = client.get(f"/api/v1/accounts/{active[A]}", headers=buyer).json()
    assert detail["balance"] == 100120 and detail["equity"] == 100130
    assert _sync(active[A])["final_synced_at"] is None

    # 1분 안에 다시 열면 MT4를 부르지 않는다
    assert client.get(url, headers=buyer, params={"refresh": "true"}).json()["total"] == 1
    assert len(_orders_calls(broker)) == 1

    # 펀디드는 1분 수집이 받으므로 Details에서 따로 받지 않는다
    run_sql("update core.trading_accounts set tier = 'FUNDED' where mt4_login = $1", B)
    client.get(f"/api/v1/accounts/{active[B]}/trades", headers=buyer, params={"refresh": "true"})
    assert not _orders_calls(broker, B)

    # MT4가 실패해도 저장된 값을 그대로 보여 준다
    run_sql("update core.trading_account_sync set last_synced_at = now() - interval '2 minutes'")
    broker.orders_errors[A] = 500
    res = client.get(url, headers=buyer, params={"refresh": "true"})
    assert res.status_code == 200 and res.json()["total"] == 1


def test_admin_refresh(client, admin_headers, active, broker):  # noqa: F811
    broker.orders[A] = [_order(9002, close="2026-11-19T09:30:00Z")]
    url = f"/api/v1/admin/accounts/{A}/trades/refresh"
    res = client.post(url, headers=admin_headers)
    assert res.status_code == 200 and res.json()["refreshed"] is True and res.json()["synced_at"]
    assert client.get(f"/api/v1/admin/accounts/{A}/trades", headers=admin_headers).json()["total"] == 1
    # 10초 안에 다시 누르면 저장된 값을 그대로 쓴다
    assert client.post(url, headers=admin_headers).json()["refreshed"] is False
    assert len(_orders_calls(broker)) == 1
    assert client.post("/api/v1/admin/accounts/999999/trades/refresh", headers=admin_headers).status_code == 404


def test_leaderboard_evaluate_refreshes_first(client, admin_headers, active, broker):  # noqa: F811
    """Leaderboard '확인하기'는 판정 전에 그 계좌만 MT4에서 새로 받는다 (대회 중 오늘 거래까지 넣어 판정)."""
    broker.orders[A] = [_order(9002, close="2026-11-19T09:30:00Z")]
    broker.balances[A] = _bal(A, 100120, 100120)
    url = f"/api/v1/admin/challenges/leaderboard/accounts/{active[A]}/evaluate"
    res = client.post(url, headers=admin_headers)
    assert res.status_code == 200, res.text
    assert _orders_calls(broker) == [f"/api/mt4/accounts/{A}/orders/all"]
    assert run_sql("select count(*) n from core.trading_account_trades where mt4_login = $1", A)[0]["n"] == 1
    assert run_sql("select equity from core.trading_accounts where mt4_login = $1", A)[0]["equity"] == 100120
    # 10초 안에 다시 누르면 저장된 값으로 판정한다. MT4가 실패해도 판정은 된다
    assert client.post(url, headers=admin_headers).status_code == 200
    assert len(_orders_calls(broker)) == 1
    run_sql("update core.trading_account_sync set last_synced_at = now() - interval '1 minute'")
    broker.orders_errors[A] = 500
    assert client.post(url, headers=admin_headers).status_code == 200


# ── 장 닫힘 400 (2026-12-18 금요일 장 마감 뒤 'Symbol XAUUSD.ao not found') ──────────────

SYMBOL_NOT_FOUND = {"message": "Symbol XAUUSD.ao not found (RET_ERROR)", "code": "RET_ERROR"}


def test_market_closed_400_is_a_failure_not_empty(round_, active, broker):  # noqa: F811
    """장이 닫혀 심볼을 못 찾는 400은 거래 없음이 아니라 수집 실패: 다시 받고, 받은 뒤에야 거래가 저장된다."""
    day_end = trading_rules.day_bounds(trading_rules.trading_date(_started_at(round_)))[1]
    broker.orders[A] = [_order(9101, close="2026-11-19T09:30:00Z")]
    broker.orders_errors[A] = 400
    broker.orders_error_bodies[A] = SYMBOL_NOT_FOUND
    t1 = day_end + timedelta(minutes=1)
    result = _challenge(t1)
    assert result["failed"] == 1 and result["ok"] == 1
    sync = _sync(active[A])
    assert sync["consecutive_failures"] == 1 and "not found" in sync["last_error"]
    assert sync["last_synced_at"] is None or sync["last_synced_at"] < t1  # 받은 것으로 치지 않는다

    # 장이 닫힌 동안(일일 휴식·주말)은 다시 부르지 않고 다음 장 시작(서버 01:05)까지 기다린다
    assert market_hours.is_closed(t1)  # 서버 00:01
    opens = market_hours.next_open(t1)
    calls = len(_orders_calls(broker, A))
    _challenge(t1 + timedelta(minutes=3))
    _challenge(opens - timedelta(minutes=1))
    assert len(_orders_calls(broker, A)) == calls

    # 장이 열리면(오류가 사라지면) 다시 받아 거래가 들어온다
    del broker.orders_errors[A]
    assert _challenge(opens + timedelta(minutes=1))["ok"] == 1
    assert _sync(active[A])["consecutive_failures"] == 0
    assert run_sql("select count(*) n from core.trading_account_trades where mt4_order = 9101")[0]["n"] == 1


def test_market_closed_retry_waits_for_monday_open():
    """금요일 장 마감 뒤(서버 토요일 0시 이후) 장 닫힘 오류 → 월요일 장 시작(서버 01:05)에 다시 받는다.
    장이 열려 있을 때 난 장 닫힘 오류나 다른 오류는 2분, 4분 ... 간격 그대로."""
    zone = market_hours.server_zone()
    failed_at = datetime(2026, 12, 19, 0, 1, tzinfo=zone).astimezone(UTC)  # 서버 토요일 00:01 (= 12/18 22:01 UTC)
    target = mt4_ingest.Target(uuid.uuid4(), "demo", A, "ACTIVE", failed_at, None, None, None)
    ct = mt4_ingest.ChallengeTarget(
        target, None, None, None, consecutive_failures=1, last_error_at=failed_at,
        last_error="MT4 all_orders 실패 (HTTP 400): Symbol XAUUSD.ao not found (RET_ERROR)",
    )
    monday = datetime(2026, 12, 21, 1, 5, tzinfo=zone).astimezone(UTC)
    assert monday <= mt4_ingest.retry_at(ct) < monday + timedelta(minutes=1)
    # 등록된 휴장 기간이 월요일 장 시작에 걸리면 그다음 장
    closures = [(monday - timedelta(hours=1), monday + timedelta(hours=23))]
    assert mt4_ingest.retry_at(ct, closures) >= monday + timedelta(days=1)

    # 장 중(서버 수요일 10:00)에 난 같은 오류는 짧은 재시도
    ct.last_error_at = datetime(2026, 12, 16, 10, 0, tzinfo=zone).astimezone(UTC)
    assert mt4_ingest.retry_at(ct) < ct.last_error_at + timedelta(minutes=3)
    # 다른 오류도 짧은 재시도
    ct.last_error_at, ct.last_error = failed_at, "MT4 all_orders 실패 (HTTP 500): MtServerError"
    assert mt4_ingest.retry_at(ct) < failed_at + timedelta(minutes=3)


def test_other_400_still_means_no_trades(round_, active, broker):  # noqa: F811
    """그 밖의 400(예: 계좌 없음)은 기존처럼 거래 없음으로 본다."""
    day_end = trading_rules.day_bounds(trading_rules.trading_date(_started_at(round_)))[1]
    broker.orders_errors[A] = 400
    broker.orders_error_bodies[A] = {"message": "Account not found", "code": "RET_ERROR"}
    result = _challenge(day_end + timedelta(minutes=1))
    assert result["failed"] == 0
    assert _sync(active[A])["consecutive_failures"] == 0


def test_market_closed_at_contest_end_does_not_finish(client, admin_headers, round_, active, broker):  # noqa: F811
    """대회 종료 뒤 수집이 장 닫힘으로 실패하면 '최종 수집 완료'를 찍지 않는다 → 자동 최종 판정도 기다린다."""
    assert client.post(f"/api/v1/admin/challenges/{round_['challenge_id']}/close", headers=admin_headers).status_code == 200
    _work(rounds=2)
    closed_at = run_sql("select closed_at from core.challenges where id = $1", round_["challenge_id"])[0]["closed_at"]
    done = max(r["finished_at"] for r in run_sql("select finished_at from core.jobs where kind = 'mt4.close_all_and_lock'"))
    t1 = max(closed_at, done) + timedelta(minutes=1)
    broker.orders[A] = [_order(9102, close="2026-11-19T11:00:00Z")]
    broker.orders_errors[A] = 400
    broker.orders_error_bodies[A] = SYMBOL_NOT_FOUND
    _challenge(t1)
    assert _sync(active[A])["final_synced_at"] is None
    assert _sync(active[B])["final_synced_at"] == t1  # 다른 계좌는 그대로 끝난다

    del broker.orders_errors[A]
    # 장이 닫힌 때 실패했으면 다음 장 시작 뒤, 열린 때면 짧은 재시도 뒤에 다시 받는다
    t2 = market_hours.next_open(t1) + timedelta(minutes=2) if market_hours.is_closed(t1) else t1 + timedelta(minutes=5)
    assert _challenge(t2)["ok"] == 1
    assert _sync(active[A])["final_synced_at"] == t2
    assert run_sql("select count(*) n from core.trading_account_trades where mt4_order = 9102")[0]["n"] == 1


def test_late_trades_recount_daily_fills(round_, active, broker):  # noqa: F811
    """거래 내역 없이 결산된 날(체결 0·거래일 아님)은 나중에 거래를 받으면 체결 수·거래일을 다시 센다."""
    day = trading_rules.trading_date(datetime(2026, 11, 19, 9, 30, tzinfo=UTC))
    start, end = trading_rules.day_bounds(day)
    run_sql(
        """insert into core.account_daily_stats (account_id, trading_date, period_start, period_end, start_balance,
             start_equity, close_balance, close_equity, day_pnl, fills_count, is_trading_day)
           values ($1, $2, $3, $4, 100000, 100000, 100120, 100120, 120, 0, false)""",
        uuid.UUID(active[A]), day, start, end,
    )
    # 진입 09:00·청산 09:30 같은 날 → 체결 2건. 잔고 입금(Balance)은 세지 않는다.
    broker.orders[A] = [
        _order(9103, close="2026-11-19T09:30:00Z"),
        _order(9104, "Balance", close="2026-11-19T08:00:00Z", profit=100000, symbol=None, volume=0),
    ]
    broker.balances[A] = _bal(A, 100120, 100120)
    day_end = trading_rules.day_bounds(trading_rules.trading_date(_started_at(round_)))[1]
    assert _challenge(day_end + timedelta(minutes=1))["ok"] >= 1
    row = run_sql(
        "select fills_count, is_trading_day, close_balance from core.account_daily_stats where account_id = $1",
        uuid.UUID(active[A]),
    )[0]
    assert row["fills_count"] == 2 and row["is_trading_day"] is True
    assert float(row["close_balance"]) == 100120  # 잔고·손익은 그대로
