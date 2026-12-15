"""계좌 간 양방향 거래 점검: 짝 기준·연관 근거·상대 후보 새로 받기(1단계), 합격 보류·관리자 처리(2단계)."""

import asyncio
import json
import uuid
from datetime import UTC, datetime, timedelta

import pytest

from app.config import settings
from app.services import hedge_check
from tests.conftest import run_sql
from tests.test_admin_users import _create, admin_headers  # noqa: F401
from tests.test_challenge_orders import (  # noqa: F401
    POOL_START,
    buyer,
    fake_mt4,
    round_,
)
from tests.test_login import member  # noqa: F401
from tests.test_mt4_ingest import _order, active, broker  # noqa: F401

A, B = POOL_START, POOL_START + 1


@pytest.fixture(autouse=True)
def _hedge_on(monkeypatch):
    monkeypatch.setattr(settings, "hedge_check_seconds", 60)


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


def _passed(account_id, challenge_id, start, end, status="PASSED"):
    """최종 판정 PASSED 한 줄. status=PASSED면 2단계 전에 이미 합격 반영된 계좌, CLOSED면 점검을 기다리는 계좌."""
    run_sql("update core.trading_accounts set status = $2 where id = $1", uuid.UUID(account_id), status)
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
    ev = pair["evidence"] if isinstance(pair["evidence"], dict) else json.loads(pair["evidence"])
    assert ev == {"same_user": False, "same_ips": ["198.51.100.9"], "referral": "SPONSORED"}


# ── 2단계: 합격 보류·관리자 처리 ─────────────────────────────────


def _apply_passed(account_id):
    """최종 판정 반영(자동 판정·관리자 확인하기 공통 함수)을 직접 부른다."""
    from app import db
    from app.models import TradingAccount
    from app.services import challenge_evaluation

    async def go():
        async with db._sessionmaker() as session:
            account = await session.get(TradingAccount, uuid.UUID(account_id))
            done = await challenge_evaluation.apply_result(session, account, "PASSED", None)
            await session.commit()
            return done

    db.get_engine()
    return asyncio.run(go())


def _status(account_id):
    return run_sql("select status from core.trading_accounts where id = $1", uuid.UUID(account_id))[0]["status"]


def _result_mails(account_id):
    return run_sql("select 1 from core.jobs where kind = 'notify.challenge_result' and ref_id = $1", account_id)


def _held(round_, active):  # noqa: F811
    """A: 기존 룰 PASSED(아직 CLOSED), B와 반대 방향 짝 1건 → 점검이 보류한다."""
    ended = datetime.now(UTC).replace(microsecond=0)
    start = _close_round(round_, ended)
    t0 = ended - timedelta(hours=3)
    acc, other = active[A], active[B]
    run_sql("update core.trading_accounts set status = 'CLOSED' where id = $1", uuid.UUID(other))
    _trade(acc, A, 11, "BUY", t0, t0 + timedelta(minutes=30), profit=5000)
    _trade(other, B, 21, "SELL", t0 + timedelta(seconds=2), t0 + timedelta(minutes=30), profit=-5000)
    _passed(acc, round_["challenge_id"], start, ended, status="CLOSED")
    _final_synced(acc, ended)
    _final_synced(other, ended)
    return acc, ended


def test_passed_waits_for_check_and_suspect_is_held(round_, active, broker):  # noqa: F811
    acc, ended = _held(round_, active)
    # 점검 전에는 PASSED로 바꾸지 않는다 (자동 판정·관리자 확인하기 공통)
    assert _apply_passed(acc) is False and _status(acc) == "CLOSED"

    out = _run(ended + timedelta(minutes=12))
    assert out["suspected"] == 1
    review = run_sql("select * from core.hedge_reviews where account_id = $1", uuid.UUID(acc))[0]
    assert review["mode"] == "HOLD" and review["status"] == "OPEN"
    assert review["deadline_at"] is not None and review["deadline_at"] > ended + timedelta(days=2)
    assert _status(acc) == "CLOSED" and not _result_mails(acc)
    assert not run_sql("select 1 from core.trading_accounts where source_account_id = $1", uuid.UUID(acc))
    # 검토 중에는 확인하기로도 PASSED가 되지 않는다
    assert _apply_passed(acc) is False and _status(acc) == "CLOSED"
    hist = run_sql("select action from core.hedge_review_history where review_id = $1", review["id"])
    assert [h["action"] for h in hist] == ["HOLD"]


def test_clean_closed_account_passes_after_check(round_, active, broker):  # noqa: F811
    ended = datetime.now(UTC).replace(microsecond=0)
    start = _close_round(round_, ended)
    acc = active[A]
    _trade(acc, A, 11, "BUY", ended - timedelta(hours=2), ended - timedelta(hours=1), profit=5000)
    _passed(acc, round_["challenge_id"], start, ended, status="CLOSED")
    _final_synced(acc, ended)
    _final_synced(active[B], ended)
    assert _run(ended + timedelta(minutes=12))["checked"] == 1
    assert _status(acc) == "PASSED" and _result_mails(acc)
    assert not run_sql("select 1 from core.hedge_reviews")


def test_disabled_check_passes_immediately(round_, active, monkeypatch):  # noqa: F811
    monkeypatch.setattr(settings, "hedge_check_seconds", 0)
    ended = datetime.now(UTC).replace(microsecond=0)
    start = _close_round(round_, ended)
    _passed(active[A], round_["challenge_id"], start, ended, status="CLOSED")
    assert _apply_passed(active[A]) is True and _status(active[A]) == "PASSED"


def _detail(client, headers, review_id):
    res = client.get(f"/api/v1/admin/hedge-reviews/{review_id}", headers=headers)
    assert res.status_code == 200, res.text
    return res.json()


def test_admin_review_list_detail_and_decisions(client, admin_headers, round_, active, broker):  # noqa: F811
    acc, ended = _held(round_, active)
    _run(ended + timedelta(minutes=12))
    base = "/api/v1/admin/hedge-reviews"

    page = client.get(base, headers=admin_headers, params={"status": "OPEN,INFO_REQUESTED"}).json()
    assert page["total"] == 1 and page["counts"]["OPEN"] == 1 and page["overdue"] == 0
    item = page["items"][0]
    assert item["mt4_login"] == A and item["user_email"] == "buyer@example.com" and item["same_user"] is True
    assert client.get(base, headers=admin_headers, params={"q": str(A)}).json()["total"] == 1
    assert client.get(base, headers=admin_headers, params={"q": "nobody"}).json()["total"] == 0
    assert client.get(base, headers=admin_headers, params={"sort": "oldest"}).json()["total"] == 1
    assert client.get(base, headers=admin_headers, params={"sort": "bad"}).status_code == 422
    actions = client.get("/api/v1/admin/dashboard/summary", headers=admin_headers).json()["actions"]
    assert actions["hedge_reviews_open"] == 1 and actions["hedge_reviews_overdue"] == 0
    rid = item["id"]

    d = _detail(client, admin_headers, rid)
    assert d["evaluation"]["result"] == "PASSED" and d["account_status"] == "CLOSED"
    assert len(d["pairs"]) == 1 and d["pairs"][0]["counter_mt4_login"] == B
    assert d["counterparts"][0]["same_user"] is True and d["counterparts"][0]["pairs_count"] == 1
    # 보류 계좌 거래 내역 (평가 기간) + 짝이면 상대 주문
    assert [x["mt4_order"] for x in d["trades"]] == [11]
    assert d["trades"][0]["pairs"][0]["mt4_login"] == B and d["trades"][0]["pairs"][0]["mt4_order"] == 21

    # 사유 필수
    assert client.post(f"{base}/{rid}/confirm", headers=admin_headers, json={"reason": "  "}).status_code == 422
    # 소명 요청 → 메모 → 위반 확정
    res = client.post(f"{base}/{rid}/request-info", headers=admin_headers, json={"message": "두 계좌 거래 경위를 알려 주세요"})
    assert res.status_code == 200 and res.json()["status"] == "INFO_REQUESTED"
    assert client.put(f"{base}/{rid}/note", headers=admin_headers, json={"note": "상대 계좌도 같은 회원"}).json()[
        "member_note"] == "상대 계좌도 같은 회원"
    res = client.post(f"{base}/{rid}/confirm", headers=admin_headers, json={"reason": "같은 회원 두 계좌 반대 방향"})
    assert res.status_code == 200, res.text
    d = res.json()
    assert d["status"] == "CONFIRMED" and d["account_status"] == "FAILED" and d["decided_by"] == "admin@example.com"
    assert _status(acc) == "FAILED" and not _result_mails(acc)
    hist = run_sql("select * from core.trading_account_status_history where account_id = $1 and action = 'HEDGE'",
                   uuid.UUID(acc))
    assert hist and hist[0]["to_status"] == "FAILED"
    # 이미 결정됨
    assert client.post(f"{base}/{rid}/clear", headers=admin_headers, json={"reason": "x"}).status_code == 409
    # 위반 확정이면 확인하기로도 PASSED가 되지 않는다
    run_sql("update core.trading_accounts set status = 'CLOSED' where id = $1", uuid.UUID(acc))
    assert _apply_passed(acc) is False
    run_sql("update core.trading_accounts set status = 'FAILED' where id = $1", uuid.UUID(acc))

    # 결정 되돌리기 → 보류 상태(CLOSED)로, 다시 혐의 없음 → PASSED·결과 메일
    res = client.post(f"{base}/{rid}/reopen", headers=admin_headers, json={"reason": "증거 재검토"})
    assert res.status_code == 200 and res.json()["status"] == "OPEN" and _status(acc) == "CLOSED"
    res = client.post(f"{base}/{rid}/clear", headers=admin_headers, json={"reason": "같은 가족 계좌 아님 확인"})
    assert res.status_code == 200 and res.json()["status"] == "CLEARED"
    assert _status(acc) == "PASSED" and _result_mails(acc)
    actions = [h["action"] for h in res.json()["history"]]
    assert actions == ["HOLD", "INFO_REQUEST", "NOTE", "CONFIRM", "REOPEN", "CLEAR"]


def test_reopen_blocked_after_funded_issued(client, admin_headers, round_, active, broker):  # noqa: F811
    acc, ended = _held(round_, active)
    _run(ended + timedelta(minutes=12))
    rid = run_sql("select id from core.hedge_reviews where account_id = $1", uuid.UUID(acc))[0]["id"]
    base = f"/api/v1/admin/hedge-reviews/{rid}"
    assert client.post(f"{base}/clear", headers=admin_headers, json={"reason": "정상"}).status_code == 200
    # 펀디드 계좌가 이 계좌에서 발급(대기)됐다고 가정
    row = run_sql("select * from core.trading_accounts where id = $1", uuid.UUID(acc))[0]
    run_sql(
        "insert into core.trading_accounts (user_id, product_id, tier, mt4_server, mt4_group, status, provision_status, "
        "source_account_id, capital) values ($1, $2, 'FUNDED', $3, $4, 'PENDING', 'QUEUED', $5, 100000)",
        row["user_id"], row["product_id"], row["mt4_server"], row["mt4_group"], uuid.UUID(acc),
    )
    res = client.post(f"{base}/reopen", headers=admin_headers, json={"reason": "다시 볼 것"})
    assert res.status_code == 409 and res.json()["error_code"] == "funded_already_issued"


def test_deadline_skips_weekend():
    # 2026-12-04(금) 10:00 KST → 3영업일 뒤 = 12-09(수) 10:00 KST
    fri = datetime(2026, 12, 4, 1, 0, tzinfo=UTC)
    assert hedge_check.deadline(fri) == datetime(2026, 12, 9, 1, 0, tzinfo=UTC)
    assert json


# ── 4단계: 회원 화면 '결과 확인 중' · 소명 요청·위반 확정 메일 ─────────────


def test_member_sees_result_pending_and_gets_mails(client, admin_headers, buyer, round_, active, broker,  # noqa: F811
                                                  sent_emails):
    from tests.test_challenge_orders import _work

    acc, ended = _held(round_, active)
    _run(ended + timedelta(minutes=12))
    items = {i["account_id"]: i for i in client.get("/api/v1/accounts", headers=buyer).json()["items"]}
    assert items[acc]["status"] == "CLOSED" and items[acc]["result_pending"] is True
    assert items[active[B]]["result_pending"] is False
    assert client.get(f"/api/v1/accounts/{acc}", headers=buyer).json()["result_pending"] is True

    base = "/api/v1/admin/hedge-reviews"
    rid = client.get(base, headers=admin_headers).json()["items"][0]["id"]
    sent_emails.clear()
    assert client.post(f"{base}/{rid}/request-info", headers=admin_headers,
                       json={"message": "두 계좌 거래 경위를 알려 주세요"}).status_code == 200
    _work()
    mails = [m for m in sent_emails if m["purpose"] == "hedge_info_request"]
    assert len(mails) == 1 and mails[0]["email"] == "buyer@example.com" and str(A) in mails[0]["subject"]

    assert client.post(f"{base}/{rid}/confirm", headers=admin_headers, json={"reason": "내부 판단 사유"}).status_code == 200
    _work()
    mails = [m for m in sent_emails if m["purpose"] == "hedge_violation_confirmed"]
    assert len(mails) == 1 and mails[0]["email"] == "buyer@example.com"
    assert client.get(f"/api/v1/accounts/{acc}", headers=buyer).json()["result_pending"] is False

    # 되돌린 뒤 늦게 도는 메일 작업은 보내지 않는다
    assert client.post(f"{base}/{rid}/reopen", headers=admin_headers, json={"reason": "재검토"}).status_code == 200
    assert client.post(f"{base}/{rid}/confirm", headers=admin_headers, json={"reason": "다시 확정"}).status_code == 200
    assert client.post(f"{base}/{rid}/reopen", headers=admin_headers, json={"reason": "또 재검토"}).status_code == 200
    sent_emails.clear()
    _work()
    assert not [m for m in sent_emails if m["purpose"] == "hedge_violation_confirmed"]


# ── 홈 통과자 띠 (core.challenge_pass_feed) 자동 등록 ─────────────────


def _feed(account_id):
    return run_sql("select name, mt4_login, passed_at from core.challenge_pass_feed where account_id = $1",
                   uuid.UUID(account_id))


def test_pass_feed_added_on_passed_and_removed_when_cancelled(client, admin_headers, round_, active, broker):  # noqa: F811
    acc, ended = _held(round_, active)
    _run(ended + timedelta(minutes=12))
    assert not _feed(acc)  # 보류 중에는 넣지 않는다
    base = "/api/v1/admin/hedge-reviews"
    rid = client.get(base, headers=admin_headers).json()["items"][0]["id"]

    # 혐의 없음 → PASSED → 한 줄 (이름 원래대로, 계좌 번호)
    assert client.post(f"{base}/{rid}/clear", headers=admin_headers, json={"reason": "정상"}).status_code == 200
    rows = _feed(acc)
    assert len(rows) == 1 and rows[0]["name"] == "김철수" and rows[0]["mt4_login"] == A
    assert client.get("/api/v1/public/challenge-passes").json()[0]["name"] == "김*수"

    # 결정 되돌림 → CLOSED → 삭제, 다시 혐의 없음 → 다시 한 줄
    assert client.post(f"{base}/{rid}/reopen", headers=admin_headers, json={"reason": "재검토"}).status_code == 200
    assert _status(acc) == "CLOSED" and not _feed(acc)
    assert client.post(f"{base}/{rid}/clear", headers=admin_headers, json={"reason": "정상"}).status_code == 200
    assert len(_feed(acc)) == 1

    # 재판정 등으로 PASSED → FAILED 이면 삭제
    from app import db
    from app.models import TradingAccount
    from app.services import trading_rules

    async def fail():
        async with db._sessionmaker() as session:
            account = await session.get(TradingAccount, uuid.UUID(acc))
            await trading_rules.change_status(session, account, "FAILED", "EVALUATION", "재판정")
            await session.commit()

    asyncio.run(fail())
    assert not _feed(acc)


def test_pass_feed_one_row_per_account_and_skips_nameless(round_, active, monkeypatch):  # noqa: F811
    monkeypatch.setattr(settings, "hedge_check_seconds", 0)
    ended = datetime.now(UTC).replace(microsecond=0)
    start = _close_round(round_, ended)
    a, b = active[A], active[B]
    _passed(a, round_["challenge_id"], start, ended, status="CLOSED")
    _passed(b, round_["challenge_id"], start, ended, status="CLOSED")
    assert _apply_passed(a) is True and _apply_passed(a) is False  # 이미 PASSED면 다시 넣지 않는다
    assert len(_feed(a)) == 1
    # 이름 없는 회원은 넣지 않는다
    run_sql("update core.users set first_name = null, last_name = ' ' where id = "
            "(select user_id from core.trading_accounts where id = $1)", uuid.UUID(b))
    assert _apply_passed(b) is True and not _feed(b)
    # 관리자가 직접 넣은 임시 데이터는 그대로
    run_sql("insert into core.challenge_pass_feed (name, passed_at) values ('Manual', now())")
    assert run_sql("select count(*) as n from core.challenge_pass_feed")[0]["n"] == 2
