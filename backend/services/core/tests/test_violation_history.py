"""백오피스 규정 위반 이력 (챌린지 / 펀디드 탭): 출처 4가지를 한 목록으로 합치는지 확인한다."""

import json
import uuid
from datetime import UTC, date, datetime, timedelta

from tests.conftest import run_sql
from tests.test_admin_users import admin_headers  # noqa: F401
from tests.test_challenge_orders import POOL_START, buyer, fake_mt4, round_  # noqa: F401
from tests.test_login import member  # noqa: F401
from tests.test_mt4_ingest import active, broker  # noqa: F401

A, B = POOL_START, POOL_START + 1
URL = "/api/v1/admin/violation-history"


def _violation(account_id, rule_key, severity, day, observed, limit, detected_at, action="NONE"):
    run_sql(
        "insert into core.rule_violations (account_id, challenge_id, rule_key, severity, trading_date, detected_at, "
        "observed_value, limit_value, detail, ruleset_snapshot, action, status) "
        "select id, challenge_id, $2, $3, $4, $5, $6, $7, $8, $9, $10, case when $10 = 'NONE' then 'OPEN' else 'ACTIONED' end "
        "from core.trading_accounts where id = $1",
        uuid.UUID(account_id), rule_key, severity, day, detected_at, observed, limit, f"{rule_key} {day}",
        json.dumps({"max_dd_normal_amt": 5000}), action,
    )


def _ids(page):
    return {i["event_id"].split(":")[0] + ":" + i["rule_key"] for i in page["items"]}


def test_violation_history(client, admin_headers, active, round_):  # noqa: F811
    challenge, funded = active[A], active[B]
    now = datetime.now(UTC)
    d1, d2, d3 = date(2026, 12, 7), date(2026, 12, 8), date(2026, 12, 9)

    # B를 A에서 발급된 펀디드 계좌로 바꾼다
    run_sql("update core.trading_accounts set tier = 'FUNDED', source_account_id = $2, trading_halted_until = $3 where id = $1",
            uuid.UUID(funded), uuid.UUID(challenge), now + timedelta(hours=3))

    # 챌린지: Max Drawdown 위반 1건 + Consistency 경고 2일
    _violation(challenge, "MAX_DRAWDOWN", "HARD", d1, 94000, 95000, now - timedelta(hours=5), "CLOSE_ALL+READ_ONLY+FAILED")
    _violation(challenge, "CONSISTENCY", "WARN", d1, 55, 40, now - timedelta(hours=6))
    _violation(challenge, "CONSISTENCY", "WARN", d2, 52.3, 40, now - timedelta(hours=4))
    # 펀디드: Daily Loss 2번 + Max Drawdown
    _violation(funded, "DAILY_LOSS", "HARD", d1, 2100, 2000, now - timedelta(hours=7), "CLOSE_ALL+READ_ONLY_DAY")
    _violation(funded, "DAILY_LOSS", "HARD", d2, 2600, 2000, now - timedelta(hours=3), "CLOSE_ALL+READ_ONLY_DAY")
    _violation(funded, "MAX_DRAWDOWN", "HARD", d3, 94500, 95000, now - timedelta(hours=1), "CLOSE_ALL+READ_ONLY+FAILED")

    page = client.get(URL, params={"tier": "CHALLENGE"}, headers=admin_headers).json()
    assert page["total"] == 2 and _ids(page) == {"rv:MAX_DRAWDOWN", "cs:CONSISTENCY"}
    cs = next(i for i in page["items"] if i["rule_key"] == "CONSISTENCY")
    assert cs["kind"] == "WARNING" and cs["days"] == 2 and cs["observed_value"] == 52.3
    assert cs["trading_date_from"] == "2026-12-07" and cs["trading_date_to"] == "2026-12-08"
    assert cs["final_result"] == "PENDING" and cs["mt4_login"] == A and cs["challenge_name"] and cs["product_name"]
    assert cs["user_name"] == "김 철수" and cs["email"]

    # 대회 종료 + 최종 판정 FAILED (수익 목표·최소 거래일 미달, Max Drawdown(자동 감지와 중복), Consistency 위반)
    end = now - timedelta(minutes=30)
    run_sql("update core.challenges set status = 'CLOSED', start_at = $3, closed_at = $2, end_at = $2 where id = $1",
            round_["challenge_id"], end, end - timedelta(days=5))
    run_sql("update core.trading_accounts set status = 'FAILED' where id = $1", uuid.UUID(challenge))
    checks = [
        {"key": "profit_target", "label": "수익 목표", "passed": False, "detail": "수익 $-6,000.00 / 목표 $6,000.00",
         "values": {"profit": -6000, "target": 6000}},
        {"key": "min_trading_days", "label": "최소 거래일", "passed": False, "detail": "거래일 2일 / 최소 3일",
         "values": {"days": 2, "required": 3}},
        {"key": "max_drawdown", "label": "MDD", "passed": False, "detail": "위반", "values": {"equity": 94000, "floor": 95000}},
        {"key": "consistency", "label": "Consistency", "passed": False, "detail": "60%", "values": {"ratio": 60.5, "limit": 40}},
    ]
    run_sql(
        "insert into core.challenge_evaluations (account_id, challenge_id, result, period_start, period_end, capital, equity, "
        "profit, profit_rate, checks, source, created_at) values ($1, $2, 'FAILED', $3, $4, 100000, 94000, -6000, -6, $5, 'AUTO', $6)",
        uuid.UUID(challenge), round_["challenge_id"], end - timedelta(days=5), end, json.dumps(checks), now - timedelta(minutes=10),
    )
    # 양방향 위반 확정, 관리자 영구정지
    run_sql("insert into core.hedge_reviews (account_id, challenge_id, status, pairs_count, decided_at, decision_reason) "
            "values ($1, $2, 'CONFIRMED', 7, $3, '같은 회원 양방향')", uuid.UUID(challenge), round_["challenge_id"],
            now - timedelta(minutes=5))
    run_sql("insert into core.trading_account_status_history (account_id, action, from_status, to_status, reason, created_at) "
            "values ($1, 'BAN', 'FAILED', 'BANNED', '부정 거래', $2)", uuid.UUID(challenge), now - timedelta(minutes=1))

    page = client.get(URL, params={"tier": "CHALLENGE"}, headers=admin_headers).json()
    assert _ids(page) == {
        "rv:MAX_DRAWDOWN", "cs:CONSISTENCY", "ev:PROFIT_TARGET", "ev:MIN_TRADING_DAYS", "hd:HEDGE", "st:BAN",
    }
    assert page["items"][0]["rule_key"] == "BAN"  # 최신순
    cs = next(i for i in page["items"] if i["rule_key"] == "CONSISTENCY")
    assert cs["kind"] == "VIOLATION" and cs["source"] == "EVALUATION" and cs["observed_value"] == 60.5 and cs["days"] == 2
    short = client.get(URL, params={"tier": "CHALLENGE", "kind": "SHORTFALL"}, headers=admin_headers).json()
    assert short["total"] == 2
    profit = next(i for i in short["items"] if i["rule_key"] == "PROFIT_TARGET")
    assert profit["observed_value"] == -6000 and profit["limit_value"] == 6000 and profit["final_result"] == "FAILED"
    assert client.get(URL, params={"tier": "CHALLENGE", "rule_key": "HEDGE,BAN"}, headers=admin_headers).json()["total"] == 2
    assert client.get(URL, params={"tier": "CHALLENGE", "result": "PASSED"}, headers=admin_headers).json()["total"] == 0
    assert client.get(URL, params={"tier": "CHALLENGE", "keyword": str(A)}, headers=admin_headers).json()["total"] == 6
    today_kst = (now + timedelta(hours=9)).date()
    old = client.get(URL, params={"tier": "CHALLENGE", "date_from": "2020-01-01", "date_to": "2020-01-05"},
                     headers=admin_headers).json()
    assert old["total"] == 0
    assert client.get(URL, params={"tier": "CHALLENGE", "date_from": str(today_kst - timedelta(days=4)),
                                   "date_to": str(today_kst)}, headers=admin_headers).json()["total"] == 6
    assert client.get(URL, params={"tier": "CHALLENGE", "page": 2, "size": 4}, headers=admin_headers).json()["items"].__len__() == 2

    # 펀디드 탭
    fpage = client.get(URL, params={"tier": "FUNDED"}, headers=admin_headers).json()
    assert fpage["total"] == 3 and {i["kind"] for i in fpage["items"]} == {"HALT", "VIOLATION"}
    item = fpage["items"][0]
    assert item["rule_key"] == "MAX_DRAWDOWN" and item["daily_loss_count"] == 2 and item["source_mt4_login"] == A
    assert item["trading_halted_until"] and item["final_result"] is None
    assert client.get(URL, params={"tier": "FUNDED", "halted_only": True}, headers=admin_headers).json()["total"] == 3
    assert client.get(URL, params={"tier": "FUNDED", "min_daily_loss": 3}, headers=admin_headers).json()["total"] == 0

    # 요약 카드
    s = client.get(f"{URL}/summary", params={"date_from": str(today_kst - timedelta(days=4)), "date_to": str(today_kst)},
                   headers=admin_headers).json()
    assert s["challenge"] == {
        "total": 6, "accounts": 1, "max_drawdown_accounts": 1, "consistency_warning_active": 0, "consistency_failed": 1,
        "hedge_confirmed": 1, "profit_target_shortfall": 1, "min_trading_days_shortfall": 1, "admin_action_accounts": 1,
        "hedge_reviews_open": 0,
    }
    assert s["funded"] == {
        "total": 3, "accounts": 1, "max_drawdown_accounts": 1, "daily_loss_events": 2, "daily_loss_accounts": 1,
        "admin_action_accounts": 0, "halted_now": 1,
    }

    # 상세
    d = client.get(f"{URL}/{cs['event_id']}", headers=admin_headers).json()
    assert [w["observed_value"] for w in d["daily_warnings"]] == [55, 52.3]
    assert d["evaluation"]["result"] == "FAILED" and len(d["timeline"]) == 6
    assert [h["action"] for h in d["status_history"]] == ["BAN"]
    rv = next(i for i in page["items"] if i["rule_key"] == "MAX_DRAWDOWN")
    d = client.get(f"{URL}/{rv['event_id']}", headers=admin_headers).json()
    assert d["ruleset_snapshot"] == {"max_dd_normal_amt": 5000} and d["daily_stat"] is None
    hd = next(i for i in page["items"] if i["rule_key"] == "HEDGE")
    d = client.get(f"{URL}/{hd['event_id']}", headers=admin_headers).json()
    assert d["hedge_review"]["pairs_count"] == 7 and d["detail"] == "같은 회원 양방향"
    assert client.get(f"{URL}/rv:999999", headers=admin_headers).status_code == 404
    assert client.get(f"{URL}/nope", headers=admin_headers).status_code == 404
    assert client.get(URL, params={"tier": "LIVE"}, headers=admin_headers).status_code == 400
