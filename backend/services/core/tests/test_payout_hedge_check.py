"""펀디드 출금 양방(헤지) 거래 점검 1단계 (2026-12-14 사용자 결정).

신청 → WAITING → (신청 계좌·거래 중인 다른 펀디드 계좌 거래 수집이 신청 시각을 넘기면) Worker 점검 → CLEAN | HITS.
비교 상대 = 다른 펀디드 계좌만 (챌린지 제외). 짝 = 같은 심볼('.' 뒤 무시)·반대 방향·진입 5초 이내·같은 수량.
결과는 기록만 하고, '걸린 거래 수익 빼고 지급'은 뉴스·양방 점검에 걸린 거래를 합쳐(같은 거래는 한 번) 뺀다.
"""

import asyncio
from datetime import UTC, datetime, timedelta

from app.config import settings
from app.services import payout_hedge_check

from tests.conftest import run_sql
from tests.test_admin_users import ADMIN_EMAIL, _create, admin_headers  # noqa: F401
from tests.test_challenge_orders import buyer  # noqa: F401
from tests.test_login import member  # noqa: F401
from tests.test_payouts import LOGIN, REQUEST, _funded_account, _work, live_mt4  # noqa: F401

HEDGE = "/api/v1/admin/payouts/{}/hedge-check"
OTHER = "other@example.com"


def _run(now=None):
    from app import db

    db.get_engine()
    return asyncio.run(payout_hedge_check.run(db._sessionmaker, now))


def _account(product_id, email, login, tier="FUNDED", status="ACTIVE"):
    return run_sql(
        "insert into core.trading_accounts (user_id, product_id, tier, mt4_server, mt4_group, mt4_login, leverage,"
        " capital, status, provision_status, start_at, issued_at)"
        " select id, $1, $4, 'live', 'real\\funded', $3, 100, 10000, $5, 'DONE', now() - interval '10 days',"
        " now() - interval '10 days' from core.users where email = $2 returning id",
        product_id, email, login, tier, status,
    )[0]["id"]


def _trade(account_id, login, order, action, open_time, close_time=None, profit=0, symbol="EURUSD.ao", volume=1):
    run_sql(
        "insert into core.trading_account_trades (account_id, mt4_order, mt4_login, type, action, is_open, symbol,"
        " volume, open_time, close_time, profit, commission, swap)"
        " values ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, -1, 0)",
        account_id, order, login, action.title(), action, close_time is None, symbol, volume, open_time, close_time, profit,
    )


def _synced(account_id, at):
    run_sql(
        "insert into core.trading_account_sync (account_id, last_synced_at) values ($1, $2)"
        " on conflict (account_id) do update set last_synced_at = excluded.last_synced_at",
        account_id, at,
    )


def test_hedge_check_on_payout_request(client, admin_headers, buyer, live_mt4):  # noqa: F811
    pid_product, account_id, user_id = _funded_account(client, admin_headers, payout_period_days=0)
    _create(client, admin_headers, email=OTHER)
    now = datetime.now(UTC).replace(microsecond=0)
    issued = now - timedelta(days=3)
    run_sql("update core.trading_accounts set issued_at = $2 where id = $1", account_id, issued)
    other = _account(pid_product, OTHER, 21000002)                      # 다른 회원 펀디드 (거래 중)
    mine2 = _account(pid_product, "buyer@example.com", 21000003, status="FAILED")  # 같은 회원의 다른 펀디드
    challenge = _account(pid_product, OTHER, 10000009, tier="CHALLENGE")  # 챌린지는 비교 안 함
    run_sql("insert into core.login_history (user_id, ip_address) values ($1, '198.51.100.9'),"
            " ((select id from core.users where email = $2), '198.51.100.9')", user_id, OTHER)

    t = now - timedelta(days=1)
    h = timedelta(hours=1)
    _trade(account_id, LOGIN, 1, "BUY", t, t + h, profit=301)                 # 순 300
    _trade(other, 21000002, 91, "SELL", t + timedelta(seconds=3), t + h + timedelta(seconds=2), profit=-299)
    _trade(account_id, LOGIN, 2, "SELL", t + 2 * h, t + 3 * h, profit=-49, symbol="XAUUSD.ao")  # 순 −50
    _trade(mine2, 21000003, 92, "BUY", t + 2 * h - timedelta(seconds=5), t + 3 * h + timedelta(minutes=9),
           profit=10, symbol="xauusd.cm")                                     # 경계 5초 포함, 접미사·대소문자 무시
    _trade(account_id, LOGIN, 3, "BUY", t + 4 * h, t + 5 * h, profit=101)
    _trade(challenge, 10000009, 93, "SELL", t + 4 * h, t + 5 * h)             # 챌린지 계좌 → 짝 아님
    _trade(other, 21000002, 94, "SELL", t + 4 * h + timedelta(seconds=6), t + 5 * h)  # 6초 → 아님
    _trade(other, 21000002, 95, "SELL", t + 4 * h, t + 5 * h, volume=2)       # 수량 다름 → 아님
    _trade(other, 21000002, 96, "BUY", t + 4 * h, t + 5 * h)                  # 같은 방향 → 아님
    _trade(account_id, LOGIN, 4, "BUY", issued - h, issued + h)               # 기간(발급) 전 진입
    _trade(other, 21000002, 97, "SELL", issued - h, issued + h)

    res = client.post(REQUEST, headers=buyer, json={"account_id": str(account_id)})
    assert res.status_code == 200, res.text
    pid = res.json()["id"]

    waiting = client.get(HEDGE.format(pid), headers=admin_headers).json()["current"]
    assert waiting["status"] == "WAITING" and waiting["complete"] is None
    assert datetime.fromisoformat(waiting["period_from"]) == issued
    assert (waiting["open_window_seconds"], waiting["close_window_seconds"], waiting["pnl_match_ratio"]) == (5, 5, 0.8)

    # 신청 계좌, 거래 중인 다른 펀디드 계좌(other)의 수집이 신청 시각을 넘기 전에는 기다린다
    assert _run()["waiting"] == 1
    later = datetime.now(UTC) + timedelta(seconds=1)
    _synced(account_id, later)
    assert _run()["waiting"] == 1
    _synced(other, later)  # FAILED인 mine2는 거래 중이 아니라 기다리지 않는다
    assert _run() == {"checked": 1, "hits": 1, "waiting": 0, "failed": 0}

    out = client.get(HEDGE.format(pid), headers=admin_headers).json()
    cur = out["current"]
    assert cur["status"] == "HITS" and cur["complete"] is True and cur["incomplete_reasons"] == []
    assert (cur["trades_count"], cur["pairs_count"], cur["paired_trades_count"], cur["counter_accounts_count"]) == (3, 2, 2, 2)
    assert cur["paired_profit"] == 250.0  # 300 + (−50)
    pairs = {p["mt4_order"]: p for p in cur["pairs"]}
    assert set(pairs) == {1, 2}
    p1, p2 = pairs[1], pairs[2]
    assert (p1["counter_mt4_login"], p1["counter_mt4_order"], p1["counter_action"]) == (21000002, 91, "SELL")
    assert (p1["open_diff_seconds"], p1["close_diff_seconds"], p1["close_match"], p1["pnl_match"]) == (3, 2, True, True)
    assert (p1["same_user"], p1["same_ips"], p1["counter_user_email"]) == (False, ["198.51.100.9"], OTHER)
    assert (p2["counter_mt4_login"], p2["counter_account_status"], p2["same_user"]) == (21000003, "FAILED", True)
    assert (p2["open_diff_seconds"], p2["close_match"], p2["pnl_match"]) == (5, False, False)

    # 출금 목록·상세·입출금 승인 목록에 요약
    summary = {"id": cur["id"], "status": "HITS", "complete": True, "paired_trades_count": 2, "paired_profit": 250.0}
    detail = client.get(f"/api/v1/admin/payouts/{pid}", headers=admin_headers).json()["hedge_check"]
    assert {k: detail[k] for k in summary} == summary
    listed = client.get("/api/v1/admin/payouts", headers=admin_headers).json()["items"][0]["hedge_check"]
    assert {k: listed[k] for k in summary} == summary
    pending = client.get("/api/v1/admin/wallets/requests/pending", headers=admin_headers).json()["items"][0]
    assert pending["hedge_check"]["paired_trades_count"] == 2

    # 대회 > 양방향 거래 검토 '펀디드 출금' 탭: hedge=HITS·status=PENDING 필터, 요약, 대시보드 카드 건수
    def _ids(query):
        return [i["id"] for i in client.get(f"/api/v1/admin/payouts?{query}", headers=admin_headers).json()["items"]]

    assert _ids("hedge=HITS") == [pid] and _ids("hedge=HITS&status=PENDING") == [pid]
    assert _ids("hedge=CLEAN") == [] and _ids("hedge=HITS&status=EXECUTED") == []
    hs = client.get("/api/v1/admin/payouts/summary?hedge=HITS", headers=admin_headers).json()
    assert (hs["total_count"], hs["pending_count"], hs["info_requested_count"]) == (1, 1, 0)
    assert client.get("/api/v1/admin/payouts/summary?hedge=CLEAN", headers=admin_headers).json()["total_count"] == 0
    actions = client.get("/api/v1/admin/dashboard/summary", headers=admin_headers).json()["actions"]
    assert (actions["payout_hedge_open"], actions["hedge_reviews_open"]) == (1, 0)

    # '빼고 지급' 미리 계산: 짝 있는 거래 중 이익 난 거래(순 300)만 뺀다 — 뉴스 점검 API도 같은 값
    preview = {"gross_profit": 500.0, "excluded_profit": 300.0, "payable_profit": 200.0, "profit_split_pct": 80.0,
               "trader_share": 160.0, "amount": 160.0, "full_amount": 400.0, "available": True}
    assert out["exclude_preview"] == preview
    assert client.get(f"/api/v1/admin/payouts/{pid}/news-check", headers=admin_headers).json()["exclude_preview"] == preview

    # 다시 점검: 바로 점검, 이전 결과는 이력
    res = client.post(HEDGE.format(pid) + "/recheck", headers=admin_headers, json={"reason": "상대 계좌 확인"})
    assert res.status_code == 200, res.text
    again = res.json()
    assert again["current"]["status"] == "HITS" and again["current"]["request_reason"] == "상대 계좌 확인"
    assert again["current"]["requested_by_email"] == ADMIN_EMAIL
    assert [p["id"] for p in again["previous"]] == [cur["id"]]
    assert run_sql("select count(*) n from core.payout_hedge_checks where is_current")[0]["n"] == 1

    # 점검 결과는 승인을 막지 않는다
    assert run_sql("select status from core.payout_requests where id = $1", pid)[0]["status"] == "REQUESTED"


def test_hedge_check_clean_incomplete_after_max_wait(client, admin_headers, buyer, live_mt4, monkeypatch):  # noqa: F811
    pid_product, account_id, _ = _funded_account(client, admin_headers, payout_period_days=0)
    _create(client, admin_headers, email=OTHER)
    _account(pid_product, OTHER, 21000002)  # 수집이 한 번도 안 된 거래 중 펀디드 계좌
    from app.services import mt4_ingest

    async def no_refresh(*args, **kwargs):  # 신청 때 바로 받기가 MT4 오류로 실패한 경우
        return False

    monkeypatch.setattr(mt4_ingest, "refresh_account", no_refresh)
    res = client.post(REQUEST, headers=buyer, json={"account_id": str(account_id)})
    pid = res.json()["id"]
    monkeypatch.setattr(settings, "payout_hedge_check_max_wait_seconds", 0)
    assert _run()["checked"] == 1
    cur = client.get(HEDGE.format(pid), headers=admin_headers).json()["current"]
    assert cur["status"] == "CLEAN" and cur["complete"] is False and cur["pairs"] == []
    reasons = {r["code"]: r for r in cur["incomplete_reasons"]}
    assert set(reasons) == {"TRADES_NOT_SYNCED", "COUNTERPARTS_NOT_SYNCED"}
    assert (reasons["COUNTERPARTS_NOT_SYNCED"]["count"], reasons["COUNTERPARTS_NOT_SYNCED"]["mt4_logins"]) == (1, [21000002])


def test_exclude_combines_news_and_hedge(client, admin_headers, buyer, live_mt4):  # noqa: F811
    """'걸린 거래 수익 빼고 지급' = 뉴스 걸린 거래 + 양방 짝 거래(같은 거래는 한 번) 중 이익 난 거래 순손익 합계."""
    from tests.test_challenge_orders import _balance
    from tests.test_payout_news_check import _event, _fill_weeks, _run as _run_news

    pid_product, account_id, _ = _funded_account(client, admin_headers, payout_period_days=0)
    _create(client, admin_headers, email=OTHER)
    other = _account(pid_product, OTHER, 21000002)
    now = datetime.now(UTC).replace(microsecond=0)
    issued = now - timedelta(days=3)
    run_sql("update core.trading_accounts set issued_at = $2 where id = $1", account_id, issued)
    cpi = now - timedelta(days=2)
    _event("CA_CPI_MM", cpi)
    _fill_weeks(issued, now)
    _trade(account_id, LOGIN, 1, "BUY", cpi, cpi + timedelta(hours=1), profit=101, symbol="USDCAD.ao")  # 뉴스+양방, 순 100
    _trade(other, 21000002, 91, "SELL", cpi + timedelta(seconds=1), cpi + timedelta(hours=1), symbol="USDCAD.ao")
    _trade(account_id, LOGIN, 2, "BUY", cpi - timedelta(hours=5), cpi - timedelta(hours=4), profit=51)  # 양방만, 순 50
    _trade(other, 21000002, 92, "SELL", cpi - timedelta(hours=5), cpi - timedelta(hours=4))

    pid = client.post(REQUEST, headers=buyer, json={"account_id": str(account_id)}).json()["id"]
    _work()  # 거래 잠금
    later = datetime.now(UTC) + timedelta(seconds=1)
    _synced(account_id, later)
    _synced(other, later)
    _run_news()
    _run()
    out = client.get(HEDGE.format(pid), headers=admin_headers).json()
    assert out["current"]["paired_trades_count"] == 2
    assert out["exclude_preview"]["excluded_profit"] == 150.0  # 100(한 번만) + 50

    wallet_before = _balance(client, buyer)
    res = client.post(f"/api/v1/admin/payouts/{pid}/approve", headers=admin_headers, json={"mode": "EXCLUDE_NEWS"})
    assert res.status_code == 200, res.text
    assert (res.json()["trader_share"], res.json()["amount"]) == (280.0, 280.0)  # (500 − 150) × 80%
    _work(rounds=3)
    row = run_sql("select * from core.payout_requests where id = $1", pid)[0]
    assert (row["status"], float(row["excluded_profit"]), row["hedge_check_id"]) == ("EXECUTED", 150, out["current"]["id"])
    assert row["news_check_id"] is not None
    assert _balance(client, buyer) == wallet_before + 280


def test_exclude_with_hedge_hits_only(client, admin_headers, buyer, live_mt4):  # noqa: F811
    """뉴스 점검이 깨끗해도 양방 짝이 있으면 '빼고 지급'을 할 수 있다. 둘 다 없거나 점검 전이면 409."""
    from tests.test_payout_news_check import _run as _run_news

    pid_product, account_id, _ = _funded_account(client, admin_headers, payout_period_days=0)
    _create(client, admin_headers, email=OTHER)
    other = _account(pid_product, OTHER, 21000002)
    t = datetime.now(UTC).replace(microsecond=0) - timedelta(hours=3)
    run_sql("update core.trading_accounts set issued_at = $2 where id = $1", account_id, t - timedelta(days=1))
    _trade(account_id, LOGIN, 1, "BUY", t, t + timedelta(hours=1), profit=41)
    pid = client.post(REQUEST, headers=buyer, json={"account_id": str(account_id)}).json()["id"]
    _work()
    url = f"/api/v1/admin/payouts/{pid}/approve"
    res = client.post(url, headers=admin_headers, json={"mode": "EXCLUDE_NEWS"})
    assert res.status_code == 409 and res.json()["message"] == "점검이 아직 끝나지 않았습니다."

    later = datetime.now(UTC) + timedelta(seconds=1)
    _synced(account_id, later)
    _synced(other, later)
    _run_news()
    _run()
    res = client.post(url, headers=admin_headers, json={"mode": "EXCLUDE_NEWS"})
    assert res.status_code == 409 and res.json()["error_code"] == "news_check_no_hits"
    assert "걸린 거래가 없어" in res.json()["message"]

    _trade(other, 21000002, 91, "SELL", t, t + timedelta(hours=1))
    client.post(HEDGE.format(pid) + "/recheck", headers=admin_headers, json={})
    res = client.post(url, headers=admin_headers, json={"mode": "EXCLUDE_NEWS"})
    assert res.status_code == 200, res.text
    assert res.json()["amount"] == 368.0  # (500 − 40) × 80%


def test_request_info_mail(client, admin_headers, buyer, live_mt4, sent_emails):  # noqa: F811
    from app import db
    from app.jobs import payout as _p  # noqa: F401  처리기 등록

    _, account_id, _ = _funded_account(client, admin_headers, payout_period_days=0)
    pid = client.post(REQUEST, headers=buyer, json={"account_id": str(account_id)}).json()["id"]
    url = HEDGE.format(pid) + "/request-info"
    assert client.post(url, headers=admin_headers, json={"message": "  "}).status_code == 422
    assert client.post(url, headers=buyer, json={"message": "x"}).status_code == 403

    res = client.post(url, headers=admin_headers, json={"message": "21000002 계좌와의 관계를\n설명해 주세요."})
    assert res.status_code == 200, res.text
    out = res.json()
    assert out["info_request_message"] == "21000002 계좌와의 관계를\n설명해 주세요."
    assert out["info_requested_by_email"] == ADMIN_EMAIL and out["info_requested_at"]
    sent_emails.clear()
    db.get_engine()
    _work()
    mails = [m for m in sent_emails if m["purpose"] == "payout_hedge_info_request"]
    assert len(mails) == 1 and mails[0]["email"] == "buyer@example.com"
    assert "설명해 주세요." in mails[0]["html"] and "clarification" in mails[0]["subject"]
    detail = client.get(f"/api/v1/admin/payouts/{pid}", headers=admin_headers).json()
    assert detail["info_request_message"].startswith("21000002")
    assert detail["history"][-1]["note"].startswith("양방 거래 소명 요청: 21000002")
    assert detail["history"][-1]["to_status"] == "REQUESTED"

    # 처리가 끝난 신청에는 요청할 수 없다
    run_sql("update core.payout_requests set status = 'REJECTED' where id = $1", pid)
    res = client.post(url, headers=admin_headers, json={"message": "x"})
    assert res.status_code == 409 and res.json()["error_code"] == "invalid_payout_status"


def test_hedge_check_permissions(client, admin_headers, buyer):  # noqa: F811
    assert client.get(HEDGE.format(999), headers=admin_headers).status_code == 404
    assert client.get(HEDGE.format(1), headers=buyer).status_code == 403
    assert client.post(HEDGE.format(1) + "/recheck", headers=buyer, json={}).status_code == 403
