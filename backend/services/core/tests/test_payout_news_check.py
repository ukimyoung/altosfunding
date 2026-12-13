"""펀디드 뉴스 거래 점검 3단계: 출금 신청 때 발표 전후 거래 점검 (2026-12-14 사용자 결정).

신청 → WAITING → (그 계좌 거래 수집이 신청 시각을 넘기면) Worker 점검 → CLEAN | HITS.
경계(정확히 5분)는 포함, 매핑 없는 종목·시각 미정 일정·일정 없는 주·수집 지연은 '불완전'. 결과는 기록만 한다.
"""

import asyncio
from datetime import UTC, datetime, timedelta

from app.config import settings
from app.services import payout_news_check
from app.services.news_calendar import week_start_of

from tests.conftest import run_sql
from tests.test_admin_users import ADMIN_EMAIL, admin_headers  # noqa: F401
from tests.test_challenge_orders import buyer  # noqa: F401
from tests.test_login import member  # noqa: F401
from tests.test_payouts import LOGIN, REQUEST, _funded_account, live_mt4  # noqa: F401

NEWS = "/api/v1/admin/payouts/{}/news-check"


def _run(now=None):
    from app import db

    db.get_engine()
    return asyncio.run(payout_news_check.run(db._sessionmaker, now))


def _event(code, at, *, time_unknown=False):
    """대상 지표 발표 (code=None이면 참고용)."""
    return run_sql(
        "insert into core.news_events (event_type_id, source, country, title, impact, scheduled_at, time_unknown,"
        " week_start) values ((select id from core.news_event_types where code = $1), 'ADMIN', 'XXX', 'test', 'High',"
        " $2, $3, $4) returning id",
        code, at, time_unknown, week_start_of(at),
    )[0]["id"]


def _trade(account_id, order, symbol, open_time, close_time, profit=0, reason=None):
    run_sql(
        "insert into core.trading_account_trades (account_id, mt4_order, mt4_login, type, action, is_open, symbol,"
        " volume, open_time, close_time, profit, commission, swap, reason)"
        " values ($1, $2, $3, 'Buy', 'BUY', false, $4, 1, $5, $6, $7, -1, 0, $8)",
        account_id, order, LOGIN, symbol, open_time, close_time, profit, reason,
    )


def _synced(account_id, at):
    run_sql(
        "insert into core.trading_account_sync (account_id, last_synced_at) values ($1, $2)"
        " on conflict (account_id) do update set last_synced_at = excluded.last_synced_at",
        account_id, at,
    )


def _fill_weeks(start, end):
    week = week_start_of(start)
    while week <= week_start_of(end):
        _event(None, datetime(week.year, week.month, week.day, 18, tzinfo=UTC))
        week += timedelta(days=7)


def test_news_check_on_payout_request(client, admin_headers, buyer, live_mt4):  # noqa: F811
    _, account_id, _ = _funded_account(client, admin_headers, payout_period_days=0)
    now = datetime.now(UTC).replace(microsecond=0)
    issued = now - timedelta(days=3)
    run_sql("update core.trading_accounts set issued_at = $2 where id = $1", account_id, issued)

    cpi = now - timedelta(days=2)  # 캐나다 CPI (CAD)
    _event("CA_CPI_MM", cpi)
    _event("US_FED_RATE", now - timedelta(days=1), time_unknown=True)  # 시각 미정 → 점검 불가
    _event("CA_CPI_MM", now - timedelta(days=4))  # 점검 기간(발급) 전
    _fill_weeks(issued, now)
    m5 = timedelta(seconds=300)
    _trade(account_id, 1, "USDCAD.ao", cpi - m5, cpi + timedelta(hours=1), profit=51)  # 진입이 정확히 5분 전 → 걸림
    _trade(account_id, 2, "USDCAD.ao", cpi - timedelta(hours=2), cpi + timedelta(seconds=120), profit=-19, reason="SL")
    _trade(account_id, 3, "EURUSD.ao", cpi - timedelta(seconds=10), cpi + timedelta(hours=1))  # CAD 아님
    _trade(account_id, 4, "USDCAD.ao", cpi - m5 - timedelta(seconds=1), cpi + m5 + timedelta(seconds=1))  # 창 밖
    _trade(account_id, 5, "XAGUSD.ao", cpi, cpi + timedelta(minutes=1))  # 범위 없는 종목 (점검 안 함)
    _trade(account_id, 6, "NAS100.ao", cpi - timedelta(days=1), cpi - timedelta(hours=20))  # 매핑 없음
    _trade(account_id, 7, "USDCAD.ao", now - timedelta(days=4, seconds=60), now - timedelta(days=3, hours=1))  # 기간 전

    res = client.post(REQUEST, headers=buyer, json={"account_id": str(account_id)})
    assert res.status_code == 200, res.text
    pid = res.json()["id"]

    waiting = client.get(NEWS.format(pid), headers=admin_headers).json()["current"]
    assert waiting["status"] == "WAITING" and waiting["complete"] is None
    assert datetime.fromisoformat(waiting["period_from"]) == issued
    assert (waiting["before_seconds"], waiting["after_seconds"]) == (300, 300)

    # 거래 수집이 신청 시각을 넘기 전에는 기다린다
    assert _run()["waiting"] == 1
    _synced(account_id, datetime.now(UTC) + timedelta(seconds=1))
    assert _run()["checked"] == 1

    out = client.get(NEWS.format(pid), headers=admin_headers).json()
    cur = out["current"]
    assert cur["status"] == "HITS" and cur["complete"] is False
    assert (cur["events_count"], cur["trades_count"], cur["hit_trades_count"], cur["hits_count"]) == (1, 6, 2, 2)
    assert cur["hit_profit"] == 30.0  # (51−1) + (−19−1)
    assert cur["unmapped_symbols"] == ["NAS100"]
    assert {r["code"] for r in cur["incomplete_reasons"]} == {"UNMAPPED_SYMBOLS", "TIME_UNKNOWN_EVENTS"}
    assert cur["empty_weeks"] == [] and cur["unconfirmed_weeks"]
    hits = {(h["mt4_order"], h["leg"]): h for h in cur["hits"]}
    assert set(hits) == {(1, "OPEN"), (2, "CLOSE")}
    assert (hits[(1, "OPEN")]["offset_seconds"], hits[(1, "OPEN")]["event_type_code"]) == (-300, "CA_CPI_MM")
    assert (hits[(2, "CLOSE")]["offset_seconds"], hits[(2, "CLOSE")]["close_reason"]) == (120, "SL")
    assert hits[(1, "OPEN")]["scope_code"] == "CAD" and hits[(1, "OPEN")]["symbol_base"] == "USDCAD"

    # 출금 목록·상세에 요약
    summary = {"id": cur["id"], "status": "HITS", "complete": False, "hit_trades_count": 2, "hit_profit": 30.0}
    detail = client.get(f"/api/v1/admin/payouts/{pid}", headers=admin_headers).json()["news_check"]
    assert {k: detail[k] for k in summary} == summary
    listed = client.get("/api/v1/admin/payouts", headers=admin_headers).json()["items"][0]["news_check"]
    assert {k: listed[k] for k in summary} == summary

    # 매핑을 고치고 다시 점검: 새 결과, 이전 결과는 이력
    assert client.put("/api/v1/admin/news/symbols/NAS100", headers=admin_headers,
                      json={"scope_codes": ["USD"], "reason": "x"}).status_code == 200
    res = client.post(NEWS.format(pid) + "/recheck", headers=admin_headers, json={"reason": "NAS100 매핑 추가"})
    assert res.status_code == 200, res.text
    again = res.json()
    assert again["current"]["status"] == "HITS" and again["current"]["unmapped_symbols"] == []
    assert [r["code"] for r in again["current"]["incomplete_reasons"]] == ["TIME_UNKNOWN_EVENTS"]
    assert (again["current"]["requested_by_email"], again["current"]["request_reason"]) == (ADMIN_EMAIL, "NAS100 매핑 추가")
    assert [p["id"] for p in again["previous"]] == [cur["id"]] and again["previous"][0]["is_current"] is False
    assert run_sql("select count(*) n from core.payout_news_checks where is_current")[0]["n"] == 1

    # 점검 결과는 승인을 막지 않는다
    assert run_sql("select status from core.payout_requests where id = $1", pid)[0]["status"] == "REQUESTED"


def test_news_check_clean_and_period_after_last_payout(client, admin_headers, buyer, live_mt4, monkeypatch):  # noqa: F811
    _, account_id, user_id = _funded_account(client, admin_headers, payout_period_days=0)
    now = datetime.now(UTC).replace(microsecond=0)
    paid = now - timedelta(days=1)
    run_sql("update core.trading_accounts set issued_at = $2 where id = $1", account_id, now - timedelta(days=20))
    run_sql(
        "insert into core.payout_requests (account_id, user_id, mt4_login, capital, balance_at_request, gross_profit,"
        " profit_split_pct, trader_share, amount, status, executed_at, created_at)"
        " values ($1, $2, $3, 10000, 10100, 100, 80, 80, 80, 'EXECUTED', $4, $5)",
        account_id, user_id, LOGIN, paid, paid - timedelta(hours=1),
    )
    cpi = now - timedelta(days=9)  # 지난 지급 전 발표 → 점검 안 함
    _event("CA_CPI_MM", cpi)
    _trade(account_id, 1, "USDCAD.ao", cpi, cpi + timedelta(minutes=1))

    res = client.post(REQUEST, headers=buyer, json={"account_id": str(account_id)})
    assert res.status_code == 200, res.text
    pid = res.json()["id"]

    # 수집이 따라오지 않아도 최대 대기 시간이 지나면 점검하고 '불완전'으로 남긴다
    monkeypatch.setattr(settings, "news_check_max_wait_seconds", 0)
    assert _run()["checked"] == 1
    cur = client.get(NEWS.format(pid), headers=admin_headers).json()["current"]
    assert datetime.fromisoformat(cur["period_from"]) == paid
    assert cur["status"] == "CLEAN" and cur["hit_trades_count"] == 0 and cur["trades_count"] == 0
    codes = {r["code"] for r in cur["incomplete_reasons"]}
    assert codes == {"TRADES_NOT_SYNCED", "EMPTY_WEEKS"}  # 이번 주 일정도 올리지 않음
    assert cur["empty_weeks"]


def test_news_check_permissions(client, admin_headers, buyer):  # noqa: F811
    assert client.get(NEWS.format(999), headers=admin_headers).status_code == 404
    assert client.get(NEWS.format(1), headers=buyer).status_code == 403
    assert client.post(NEWS.format(1) + "/recheck", headers=buyer, json={}).status_code == 403
