"""전량 청산·잠금 재시도 (2026-12-11 사용자 결정).

- 청산이 실패해도 바로 읽기 전용으로 잠근다 (장이 닫혀 있어도 readonly는 된다).
- 장이 닫힌 동안(서버 00:00~01:05·주말·휴장 기간)은 시도하지 않고 다음 장 시작(서버 01:05)에 다시 시도한다.
- 장이 열린 뒤에도 실패하면 5분 간격 2시간, 그래도 안 되면 다음 장으로. 5일 넘으면 FAILED → 대시보드 '청산 실패 계좌'.
- 놓친 계좌 정리: FAILED·CLOSED인데 읽기 전용이 아닌 계좌에 작업을 다시 넣는다.
"""

import asyncio
import json
import uuid
from datetime import UTC, datetime, timedelta

import httpx

from app.services import challenge_order, market_hours
from tests.conftest import run_sql
from tests.test_admin_users import admin_headers  # noqa: F401
from tests.test_challenge_orders import POOL_START, buyer, fake_mt4, round_  # noqa: F401
from tests.test_login import member  # noqa: F401
from tests.test_mt4_ingest import active, broker  # noqa: F401

A, B = POOL_START, POOL_START + 1


def utc(*args):
    return datetime(*args, tzinfo=UTC)


# ── 장 시간 계산 (겨울: 서버 = UTC+2, 장 시작 01:05 = UTC 23:05 전날) ─────────────


def test_daily_break_waits_for_next_open():
    # 목 2026-12-10 22:00:30 UTC = 금 00:00:30 서버 → 휴식 중, 다음 장 = 금 01:05 서버 = 목 23:05 UTC (KST 금 08:05)
    now = utc(2026, 12, 10, 22, 0, 30)
    assert market_hours.is_closed(now)
    assert market_hours.close_retry_at(now, now) == utc(2026, 12, 10, 23, 5)


def test_weekend_waits_until_monday_open():
    # 금 2026-12-11 22:00 UTC = 토 00:00 서버 → 월 01:05 서버 = 일 2026-12-13 23:05 UTC (KST 월 08:05)
    now = utc(2026, 12, 11, 22, 0, 5)
    assert market_hours.is_closed(now)
    assert market_hours.close_retry_at(now, now) == utc(2026, 12, 13, 23, 5)
    # 주말 중간에 실패해도 같은 시각
    assert market_hours.close_retry_at(utc(2026, 12, 12, 12, 0), now) == utc(2026, 12, 13, 23, 5)
    # 월요일 서버 01:05 전도 닫힘
    assert market_hours.is_closed(utc(2026, 12, 13, 23, 0))
    assert not market_hours.is_closed(utc(2026, 12, 13, 23, 5))


def test_open_market_retries_every_5_minutes_for_2_hours():
    created = utc(2026, 12, 10, 22, 0, 1)  # 마감 판정 직후 작업 생성
    first = utc(2026, 12, 10, 23, 5, 2)  # 장 시작 첫 시도 실패
    assert market_hours.close_retry_at(first, created) == first + timedelta(minutes=5)
    late = utc(2026, 12, 11, 1, 6)  # 장 시작 2시간 뒤에도 실패 → 다음 장(금 01:05 서버 = 금 23:05 UTC는 토요일 → 월)
    assert market_hours.close_retry_at(late, created) == utc(2026, 12, 13, 23, 5)


def test_intraday_failure_retries_short_then_next_open():
    created = utc(2026, 12, 9, 10, 0)  # 수요일 장중 위반 (펀디드 등)
    assert market_hours.close_retry_at(utc(2026, 12, 9, 10, 0, 3), created) == utc(2026, 12, 9, 10, 5, 3)
    assert market_hours.close_retry_at(utc(2026, 12, 9, 12, 1), created) == utc(2026, 12, 9, 23, 5)


def test_contest_end_before_break():
    # 대회 종료 청산 = 서버 23:55 (UTC 21:55): 열려 있으니 5분 뒤, 그다음(서버 00:00)은 휴식이라 01:05
    created = utc(2026, 12, 9, 21, 55)
    assert market_hours.close_retry_at(utc(2026, 12, 9, 21, 55, 4), created) == utc(2026, 12, 9, 22, 0, 4)
    assert market_hours.close_retry_at(utc(2026, 12, 9, 22, 0, 5), created) == utc(2026, 12, 9, 23, 5)


def test_holiday_period_is_skipped():
    # 휴장 기간(금 하루 전체)에 걸리는 장 시작은 건너뛴다 → 다음 평일 장 시작
    closures = [(utc(2026, 12, 10, 22, 0), utc(2026, 12, 11, 22, 0))]
    now = utc(2026, 12, 10, 22, 0, 5)
    assert market_hours.close_retry_at(now, now, closures) == utc(2026, 12, 13, 23, 5)


def test_summer_time_follows_server_clock():
    # 여름(서버 UTC+3): 장 시작 01:05 서버 = 22:05 UTC (KST 07:05)
    now = utc(2026, 7, 1, 21, 0, 5)  # 수 서버 자정
    assert market_hours.close_retry_at(now, now) == utc(2026, 7, 1, 22, 5)


# ── 청산 작업 ─────────────────────────────────────────────────


def _jobs(kind="mt4.close_all_and_lock"):
    rows = run_sql("select * from core.jobs where kind = $1 order by id", kind)
    return [{**r, "payload": json.loads(r["payload"]) if isinstance(r["payload"], str) else r["payload"]} for r in rows]


def _job_for(account_id):
    return next(j for j in _jobs() if j["payload"]["account_id"] == account_id)


def _db_read_only(account_id):
    return run_sql("select is_read_only from core.trading_accounts where id = $1", uuid.UUID(account_id))[0]["is_read_only"]


def _work_once():
    """작업 큐를 한 번만 돈다 (재시도 시각이 과거로 계산돼도 같은 작업을 다시 꺼내지 않게)."""
    from app import db
    from app.jobs import mt4 as _handlers  # noqa: F401  처리기 등록
    from app.services import jobs

    db.get_engine()
    run_sql("update core.jobs set run_at = now() - interval '1 second' where status = 'PENDING'")

    async def go():
        async with db._sessionmaker() as session:
            ids = await jobs.claim(session, "test", 50)
        for job_id in ids:
            await jobs.run_job(db._sessionmaker, job_id)

    asyncio.run(go())


def _run_now(monkeypatch, now):
    from app.jobs import mt4 as handlers

    monkeypatch.setattr(handlers, "_now", lambda: now)


def _market_closed_for(broker, login):  # noqa: F811
    """login 계좌 청산만 MT4 장 휴식처럼 400으로 거절한다 (readonly는 된다)."""
    real = broker.fake.handler

    def handler(request):
        if request.url.path.endswith(f"/{login}/orders-pending/close"):
            if broker.fake.accounts[login]["isReadOnly"]:
                return httpx.Response(400, json={"code": "TradeDisabled", "message": "Trade is disabled"})
            return httpx.Response(400, json={"message": "Failed to close open orders (3)"})
        return real(request)

    broker.fake.handler = handler
    return real


def test_close_failure_locks_now_and_retries_at_monday_open(client, admin_headers, round_, active, broker, monkeypatch):  # noqa: F811
    """금요일 마감(토 00:00 서버) 청산 실패 → 바로 읽기 전용, 다음 시도는 월요일 장 시작. 그때 성공하면 끝."""
    real = _market_closed_for(broker, A)
    broker.fake.open_positions[A] = [{"order": 3}]
    client.post(f"/api/v1/admin/challenges/{round_['challenge_id']}/close", headers=admin_headers)
    judged = utc(2026, 12, 11, 22, 0, 1)
    run_sql("update core.jobs set created_at = $1 where kind = 'mt4.close_all_and_lock'", judged)
    _run_now(monkeypatch, judged + timedelta(seconds=4))
    _work_once()

    job = _job_for(active[A])
    assert job["status"] == "PENDING" and job["attempts"] == 1
    assert "다음 시도 2026-12-13 23:05:00 UTC" in job["last_error"]  # KST 월 08:05
    assert "Failed to close open orders" in job["last_error"]
    assert broker.fake.accounts[A]["isReadOnly"] is True and _db_read_only(active[A]) is True
    assert A in broker.fake.open_positions  # 포지션은 아직 남아 있다
    assert _job_for(active[B])["status"] == "SUCCEEDED"  # 포지션 없는 계좌는 그대로 끝

    # 월요일 장이 열리면: 잠금을 잠깐 풀고 청산한 뒤 다시 잠근다
    broker.fake.handler = real
    _run_now(monkeypatch, utc(2026, 12, 13, 23, 5, 2))
    _work_once()
    job = _job_for(active[A])
    assert job["status"] == "SUCCEEDED" and job["attempts"] == 2
    assert A in broker.fake.closed_all and A not in broker.fake.open_positions
    assert broker.fake.accounts[A]["isReadOnly"] is True
    calls = [b for m, p, b in broker.fake.calls if p.endswith(f"/{A}/readonly")]
    assert calls[-1] == {"value": True}


def test_close_failure_after_open_retries_in_5_minutes(client, admin_headers, round_, active, broker, monkeypatch):  # noqa: F811
    _market_closed_for(broker, A)
    broker.fake.open_positions[A] = [{"order": 3}]
    client.post(f"/api/v1/admin/challenges/{round_['challenge_id']}/close", headers=admin_headers)
    run_sql("update core.jobs set created_at = $1 where kind = 'mt4.close_all_and_lock'", utc(2026, 12, 9, 22, 0, 1))
    now = utc(2026, 12, 9, 23, 5, 3)  # 장 시작 뒤 첫 시도
    _run_now(monkeypatch, now)
    _work_once()
    job = _job_for(active[A])
    assert job["status"] == "PENDING" and "다음 시도 2026-12-09 23:10:03 UTC" in job["last_error"]
    assert broker.fake.accounts[A]["isReadOnly"] is True


def test_close_gives_up_after_5_days_and_shows_on_dashboard(client, admin_headers, round_, active, broker, monkeypatch):  # noqa: F811
    _market_closed_for(broker, A)
    broker.fake.open_positions[A] = [{"order": 3}]
    client.post(f"/api/v1/admin/challenges/{round_['challenge_id']}/close", headers=admin_headers)
    created = utc(2026, 12, 9, 22, 0, 1)
    run_sql(
        "update core.jobs set created_at = $1 where kind = 'mt4.close_all_and_lock' and payload->>'account_id' = $2",
        created, active[A],
    )
    # 5일 기한을 넘긴 시도 → 더 미루지 않고 FAILED
    _run_now(monkeypatch, created + timedelta(days=5, minutes=1))
    _work_once()
    job = _job_for(active[A])
    assert job["status"] == "FAILED" and "5일 안에 청산하지 못했습니다" in job["last_error"]
    actions = client.get("/api/v1/admin/dashboard/summary", headers=admin_headers).json()["actions"]
    assert actions["close_failed_accounts"] == 1


def test_deadline_reached_by_next_retry_fails(client, admin_headers, round_, active, broker, monkeypatch):  # noqa: F811
    """다음 시도 시각이 기한을 넘으면 그 자리에서 끝낸다 (계좌는 이미 읽기 전용)."""
    _market_closed_for(broker, A)
    broker.fake.open_positions[A] = [{"order": 3}]
    client.post(f"/api/v1/admin/challenges/{round_['challenge_id']}/close", headers=admin_headers)
    created = utc(2026, 12, 7, 0, 0)
    run_sql("update core.jobs set created_at = $1 where kind = 'mt4.close_all_and_lock'", created)
    _run_now(monkeypatch, utc(2026, 12, 11, 22, 0, 5))  # 다음 시도 = 월 23:05 UTC > 기한(12-12 00:00)
    _work_once()
    job = _job_for(active[A])
    assert job["status"] == "FAILED" and broker.fake.accounts[A]["isReadOnly"] is True


# ── 놓친 계좌 정리 ───────────────────────────────────────────


def _reconcile():
    from app import db

    db.get_engine()

    async def go():
        async with db._sessionmaker() as session:
            return await challenge_order.reconcile_locks(session)

    return asyncio.run(go())


def test_reconcile_enqueues_unlocked_failed_accounts(active, broker, monkeypatch):  # noqa: F811
    run_sql(
        "update core.trading_accounts set status = 'FAILED', is_read_only = false where id = $1",
        uuid.UUID(active[A]),
    )
    assert _reconcile() == {"enqueued": 1}
    assert _reconcile() == {"enqueued": 0}  # 진행 중인 작업이 있으면 다시 넣지 않는다
    job = _job_for(active[A])
    assert job["payload"]["reason"] == "rule violation"
    _run_now(monkeypatch, utc(2026, 12, 9, 10, 0))  # 장중
    run_sql("update core.jobs set created_at = $1", utc(2026, 12, 9, 10, 0))
    _work_once()
    assert _job_for(active[A])["status"] == "SUCCEEDED"
    assert broker.fake.accounts[A]["isReadOnly"] is True and _db_read_only(active[A]) is True
    assert _reconcile() == {"enqueued": 0}  # ACTIVE 계좌 B는 대상이 아니다


def test_reconcile_skips_recently_given_up_accounts(active):  # noqa: F811
    run_sql(
        "update core.trading_accounts set status = 'FAILED', is_read_only = false where id = $1",
        uuid.UUID(active[A]),
    )
    run_sql(
        "insert into core.jobs (kind, payload, status, ref_type, ref_id, finished_at) "
        "values ('mt4.close_all_and_lock', $1, 'FAILED', 'trading_account', $2, now())",
        json.dumps({"account_id": active[A], "reason": "max drawdown"}), active[A],
    )
    assert _reconcile() == {"enqueued": 0}
