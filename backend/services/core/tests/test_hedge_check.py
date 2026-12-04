"""계좌 간 양방향 거래 점검 1단계 (기록만): 짝 기준·연관 근거·상대 후보 새로 받기·계좌 상태 불변을 확인한다."""

import asyncio
import uuid
from datetime import UTC, datetime, timedelta

from app.services import hedge_check
from tests.conftest import run_sql
from tests.test_admin_users import _create, admin_headers  # noqa: F401
from tests.test_challenge_orders import POOL_START, buyer, fake_mt4, round_  # noqa: F401
from tests.test_login import member  # noqa: F401
from tests.test_mt4_ingest import _order, active, broker  # noqa: F401

A, B = POOL_START, POOL_START + 1


def _run(now):
    from app import db

    db.get_engine()
    return asyncio.run(hedge_check.run(db._sessionmaker, now))


def _trade(account_id, login, order, action, open_time, close_time=None, profit=0, volume=1, symbol="US500.ce",
           type_=None):
    run_sql(
        "insert into core.trading_account_trades (account_id, mt4_order, mt4_login, type, action, is_open, symbol, "
        "volume, open_time, close_time, profit) values ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11)",
        uuid.UUID(account_id), order, login, type_ or action.capitalize(), action, close_time is None, symbol, volume,
        open_time, close_time, profit,
    )


def _close_round(round_, ended):  # noqa: F811
    run_sql("update core.challenges set status = 'CLOSED', started_at = $2::timestamptz - interval '1 day', closed_at = $2 where id = $1",
            round_["challenge_id"], ended)
    row = run_sql("select coalesce(started_at, start_at) as s from core.challenges where id = $1", round_["challenge_id"])
    return row[0]["s"]


def _passed(account_id, challenge_id, start, end):
    run_sql(
        "update core.trading_accounts set status = 'PASSED' where id = $1", uuid.UUID(account_id)
    )
    run_sql(
        "insert into core.challenge_evaluations (account_id, challenge_id, result, period_start, period_end, capital, "
        "equity, profit, profit_rate, source) values ($1, $2, 'PASSED', $3, $4, 100000, 110000, 10000, 10, 'AUTO')",
        uuid.UUID(account_id), challenge_id, start, end,
    )


def _final_synced(account_id, at):
    run_sql(
        "insert into core.trading_account_sync (account_id, last_synced_at, final_synced_at) values ($1, $2, $2) "
        "on conflict (account_id) do update set last_synced_at = $2, final_synced_at = $2",
        uuid.UUID(account_id), at,
    )


def test_same_member_pairs_are_recorded_without_status_change(round_, active, broker):  # noqa: F811
    ended = datetime.now(UTC).replace(microsecond=0)
    start = _close_round(round_, ended)
    t0 = ended - timedelta(hours=3)
    acc, other = active[A], active[B]
    # 합격 계좌 A: 매수 3건
    _trade(acc, A, 11, "BUY", t0, t0 + timedelta(minutes=30), profit=5000)
    _trade(acc, A, 12, "BUY", t0 + timedelta(hours=1), t0 + timedelta(hours=1, minutes=5), profit=300)
    _trade(acc, A, 13, "BUY", t0 + timedelta(hours=2), None)
    _passed(acc, round_["challenge_id"], start, ended)
    _final_synced(acc, ended + timedelta(minutes=2))
    # 같은 회원 계좌 B
    _trade(other, B, 21, "SELL", t0 + timedelta(seconds=3), t0 + timedelta(minutes=30, seconds=2), profit=-4800,
           symbol="us500.ao")  # 짝: 3초, 심볼 '.' 뒤 접미사·대소문자 무시, 청산 2초, 손익 비슷
    _trade(other, B, 22, "SELL", t0 + timedelta(hours=1, seconds=6), None)  # 6초 → 짝 아님
    _trade(other, B, 23, "SELL", t0 + timedelta(hours=2, seconds=1), None, volume=2)  # 수량 다름 → 아님
    _trade(other, B, 24, "BUY", t0 + timedelta(seconds=1), None)  # 같은 방향 → 아님
    _trade(other, B, 25, "SELL", t0 + timedelta(hours=1, seconds=2), None, type_="SellLimit")  # 대기 주문 → 아님
    _trade(other, B, 26, "SELL", t0 + timedelta(hours=1, seconds=1), None, symbol="US30.ce")  # 다른 심볼 → 아님
    _final_synced(other, ended + timedelta(minutes=2))

    out = _run(ended + timedelta(minutes=15))
    assert out["checked"] == 1 and out["suspected"] == 1

    rec = run_sql("select * from core.hedge_checks where account_id = $1", uuid.UUID(acc))[0]
    assert rec["pairs_count"] == 1 and rec["counterpart_accounts"] == 1 and rec["review_id"] is not None
    review = run_sql("select * from core.hedge_reviews where id = $1", rec["review_id"])[0]
    assert review["status"] == "OPEN" and review["mode"] == "SHADOW"
    assert review["same_user"] is True and review["same_ip"] is False and review["referral"] is False
    pair = run_sql("select * from core.hedge_review_pairs where review_id = $1", rec["review_id"])[0]
    assert pair["mt4_order"] == 11 and pair["counter_mt4_order"] == 21
    assert pair["action"] == "BUY" and pair["counter_action"] == "SELL"
    assert float(pair["open_diff_seconds"]) == 3 and float(pair["close_diff_seconds"]) == 2
    assert pair["close_match"] is True and pair["pnl_match"] is True

    # 1단계: 계좌 상태는 그대로 (합격 유지), 다시 점검하지 않는다
    assert run_sql("select status from core.trading_accounts where id = $1", uuid.UUID(acc))[0]["status"] == "PASSED"
    assert _run(ended + timedelta(minutes=16))["checked"] == 0
    # B는 합격이 아니라 점검 대상이 아니다
    assert not run_sql("select 1 from core.hedge_checks where account_id = $1", uuid.UUID(other))


def test_clean_account_is_checked_without_review(round_, active, broker):  # noqa: F811
    ended = datetime.now(UTC).replace(microsecond=0)
    start = _close_round(round_, ended)
    t0 = ended - timedelta(hours=3)
    acc, other = active[A], active[B]
    _trade(acc, A, 11, "BUY", t0, t0 + timedelta(minutes=30), profit=5000)
    _trade(other, B, 21, "SELL", t0 + timedelta(seconds=30), None)
    _passed(acc, round_["challenge_id"], start, ended)
    _final_synced(acc, ended)
    _final_synced(other, ended)
    assert _run(ended + timedelta(minutes=15)) == {"checked": 1, "suspected": 0, "failed": 0, "refreshed": 0}
    rec = run_sql("select * from core.hedge_checks where account_id = $1", uuid.UUID(acc))[0]
    assert rec["pairs_count"] == 0 and rec["review_id"] is None
    assert not run_sql("select 1 from core.hedge_reviews")


def test_other_member_evidence_and_counterpart_refresh(client, admin_headers, round_, active, broker):  # noqa: F811
    """다른 회원 계좌: 같은 로그인 IP·추천 관계를 근거로 남기고, 종료 뒤 받지 않은 상대 계좌는 MT4에서 새로 받는다."""
    ended = datetime.now(UTC).replace(microsecond=0)
    start = _close_round(round_, ended)
    t0 = ended - timedelta(hours=3)
    acc, other = active[A], active[B]
    me = run_sql("select user_id from core.trading_accounts where id = $1", uuid.UUID(acc))[0]["user_id"]
    friend = uuid.UUID(_create(client, admin_headers, email="friend@example.com")["id"])
    run_sql("update core.trading_accounts set user_id = $2 where id = $1", uuid.UUID(other), friend)
    run_sql("insert into core.login_history (user_id, ip_address) values ($1, '198.51.100.9'), ($2, '198.51.100.9'), "
            "($2, '203.0.113.50')", me, friend)
    run_sql("update core.member_relations set sponsor_id = $2 where member_id = $1", friend, me)

    _trade(acc, A, 11, "SELL", t0, t0 + timedelta(minutes=30), profit=5000)
    _passed(acc, round_["challenge_id"], start, ended)
    _final_synced(acc, ended)
    # 상대 계좌 B는 종료 전에 마지막으로 받았다 → 점검 전에 MT4에서 새로 받는다 (짝 거래는 MT4에만 있다)
    run_sql("insert into core.trading_account_sync (account_id, last_synced_at) values ($1, $2)",
            uuid.UUID(other), ended - timedelta(hours=5))
    broker.orders[B] = [_order(31, "Buy", login=B, symbol="US500.cm", volume=1.0,
                               dateOpen=(t0 + timedelta(seconds=4)).isoformat(), close=None, profit=-100)]

    out = _run(ended + timedelta(minutes=15))
    assert out["checked"] == 1 and out["suspected"] == 1 and out["refreshed"] == 1
    assert f"/api/mt4/accounts/{B}/orders/all" in broker.paths
    sync = run_sql("select * from core.trading_account_sync where account_id = $1", uuid.UUID(other))[0]
    assert sync["final_synced_at"] is None  # 새로 받기는 수집 완료 표시를 바꾸지 않는다

    review = run_sql("select * from core.hedge_reviews where account_id = $1", uuid.UUID(acc))[0]
    assert review["same_user"] is False and review["same_ip"] is True and review["referral"] is True
    pair = run_sql("select * from core.hedge_review_pairs where review_id = $1", review["id"])[0]
    assert pair["counter_mt4_order"] == 31 and pair["counter_user_id"] == friend
    assert pair["close_match"] is False and pair["pnl_match"] is False  # 상대가 아직 열린 포지션
    import json

    ev = pair["evidence"] if isinstance(pair["evidence"], dict) else json.loads(pair["evidence"])
    assert ev == {"same_user": False, "same_ips": ["198.51.100.9"], "referral": "SPONSORED"}
