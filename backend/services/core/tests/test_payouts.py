"""펀디드 수익 출금(Payout): 1단계 테이블 제약·설정값·펀디드 상품 출금 주기, 2단계 회원 신청 API,
3단계 관리자 승인·거절과 Worker 지급 (모의 MT4)."""

import asyncio
import json

import asyncpg
import httpx
import pytest

from app.config import settings
from app.services import mt4

from tests.conftest import run_sql
from tests.test_admin_users import ADMIN_EMAIL, admin_headers  # noqa: F401
from tests.test_catalog import _product, _ruleset
from tests.test_challenge_orders import BUYER, buyer  # noqa: F401
from tests.test_login import member  # noqa: F401
from tests.test_challenge_orders import _balance, _ledger

RULES = "/api/v1/admin/payout-settings/payout-rules"


def _funded_account(client, admin_headers, email=BUYER, **product_extra):  # noqa: F811
    product = _product(client, admin_headers, name="Funded 10K", tier_type="FUNDED", price_usdt=0,
                       mt4_group="real\\funded", mt4_login_pool_start=21000001, mt4_login_pool_end=21000009,
                       **product_extra)
    assert product.status_code == 200, product.text
    pid = product.json()["product_id"]
    row = run_sql(
        "insert into core.trading_accounts (user_id, product_id, tier, mt4_server, mt4_group, mt4_login, leverage,"
        " capital, status, provision_status, start_at)"
        " select id, $1, 'FUNDED', 'live', 'real\\funded', 21000001, 100, 10000, 'ACTIVE', 'DONE', now()"
        " from core.users where email = $2 returning id, user_id",
        pid, email,
    )[0]
    return pid, row["id"], row["user_id"]


def _insert_payout(account_id, user_id, status="REQUESTED", gross=1000, trader=800):
    return run_sql(
        "insert into core.payout_requests (account_id, user_id, mt4_login, capital, balance_at_request,"
        " gross_profit, profit_split_pct, trader_share, amount, status)"
        " values ($1, $2, 21000001, 10000, 10000 + $3::numeric, $3, 80, $4, $4, $5) returning id",
        account_id, user_id, gross, trader, status,
    )[0]["id"]


def executed_payouts(client, admin_headers, email, count):  # noqa: F811
    """트레이딩 보너스 테스트용: 그 회원의 펀디드 계좌와 지급 완료 신청 count건을 만들고 번호를 돌려준다."""
    _, account_id, user_id = _funded_account(client, admin_headers, email=email)
    ids = []
    for _ in range(count):
        pid = _insert_payout(account_id, user_id)
        run_sql("update core.payout_requests set status = 'EXECUTED', executed_at = now() where id = $1", pid)
        ids.append(pid)
    return ids


def test_payout_rules_setting(client, admin_headers, buyer):  # noqa: F811
    assert client.get(RULES, headers=buyer).status_code == 403
    assert client.get(RULES, headers=admin_headers).json() == {"min_payout_amount": 0.0}
    assert client.put(RULES, headers=admin_headers, json={"min_payout_amount": -1}).status_code == 422
    assert client.put(RULES, headers=admin_headers, json={"min_payout_amount": 10.555}).json()["error_code"] == (
        "invalid_min_payout_amount"
    )
    assert client.put(RULES, headers=admin_headers, json={"min_payout_amount": 50}).json() == {"min_payout_amount": 50.0}
    assert client.get(RULES, headers=admin_headers).json() == {"min_payout_amount": 50.0}
    hist = run_sql("select old_value, new_value from core.platform_config_history where key = 'min_payout_amount'")
    assert len(hist) == 1 and float(hist[0]["old_value"]) == 0 and float(hist[0]["new_value"]) == 50
    # 같은 값이면 이력을 남기지 않는다
    client.put(RULES, headers=admin_headers, json={"min_payout_amount": 50})
    assert len(run_sql("select 1 from core.platform_config_history where key = 'min_payout_amount'")) == 1


def test_funded_product_payout_period(client, admin_headers, buyer):  # noqa: F811
    """펀디드 상품 추가·수정에서 출금 주기(일)를 저장한다. 기본 14일."""
    res = _product(client, admin_headers, name="Funded 25K", tier_type="FUNDED", price_usdt=0,
                   mt4_group="real\\funded", payout_period_days=7,
                   mt4_login_pool_start=22000001, mt4_login_pool_end=22000009)
    assert res.status_code == 200, res.text
    pid = res.json()["product_id"]
    assert res.json()["payout_period_days"] == 7
    upd = client.put(f"/api/v1/catalog/products/{pid}", headers=admin_headers, json={"payout_period_days": 0})
    assert upd.status_code == 200, upd.text
    listed = client.get("/api/v1/catalog/products", headers=admin_headers, params={"tier_type": "FUNDED"}).json()
    assert [p["payout_period_days"] for p in listed["items"] if p["product_id"] == pid] == [0]
    other = _product(client, admin_headers, name="Funded 50K", tier_type="FUNDED", price_usdt=0, mt4_group="real\\f",
                     mt4_login_pool_start=23000001, mt4_login_pool_end=23000009)
    assert other.status_code == 200, other.text
    assert other.json()["payout_period_days"] == 14


def test_payout_request_constraints(client, admin_headers, buyer):  # noqa: F811
    _, account_id, user_id = _funded_account(client, admin_headers)

    # 입금·출금 요청과 같은 번호 시퀀스
    last = run_sql("select nextval('core.wallet_request_id_seq') as n")[0]["n"]
    first = _insert_payout(account_id, user_id)
    assert first == last + 1

    # 계좌당 진행 중(REQUESTED·APPROVED·FAILED) 신청은 1건
    with pytest.raises(asyncpg.UniqueViolationError):
        _insert_payout(account_id, user_id)
    run_sql("update core.payout_requests set status = 'FAILED' where id = $1", first)
    with pytest.raises(asyncpg.UniqueViolationError):
        _insert_payout(account_id, user_id)
    run_sql("update core.payout_requests set status = 'EXECUTED', executed_at = now() where id = $1", first)
    second = _insert_payout(account_id, user_id)
    run_sql("update core.payout_requests set status = 'REJECTED' where id = $1", second)
    _insert_payout(account_id, user_id, status="APPROVED")

    # 금액 검사: 수익 > 0, 트레이더 몫 ≤ 수익, 실지급 = 트레이더 몫 − 수수료
    run_sql("update core.payout_requests set status = 'REJECTED' where status = 'APPROVED'")
    with pytest.raises(asyncpg.CheckViolationError):
        _insert_payout(account_id, user_id, gross=0, trader=0)
    with pytest.raises(asyncpg.CheckViolationError):
        _insert_payout(account_id, user_id, gross=100, trader=120)
    with pytest.raises(asyncpg.CheckViolationError):
        run_sql("update core.payout_requests set fee = 5 where id = $1", first)
    with pytest.raises(asyncpg.CheckViolationError):
        run_sql("update core.payout_requests set status = 'DONE' where id = $1", first)

    # 상태 이력·트레이딩 보너스는 신청 번호에 연결된다
    run_sql("insert into core.payout_request_history (payout_request_id, from_status, to_status) values ($1, null, 'REQUESTED')", first)
    with pytest.raises(asyncpg.ForeignKeyViolationError):
        run_sql("insert into core.payout_request_history (payout_request_id, to_status) values (999999, 'REQUESTED')")
    with pytest.raises(asyncpg.ForeignKeyViolationError):
        run_sql(
            "insert into core.trading_bonus_records (user_id, payout_request_id, company_share, bonus_rate, bonus_amount)"
            " values ($1, 999999, 200, 0.01, 2)", user_id,
        )
    run_sql(
        "insert into core.trading_bonus_records (user_id, payout_request_id, company_share, bonus_rate, bonus_amount)"
        " values ($1, $2, 200, 0.01, 2)", user_id, first,
    )


def test_payout_ledger_account_exists(db):
    rows = run_sql("select account_type from core.ledger_accounts where code = 'EXPENSE:FUNDED_PAYOUT'")
    assert [r["account_type"] for r in rows] == ["EXPENSE"]


# ── 2단계: 회원 신청 API ──────────────────────────────────────

CHECK = "/api/v1/payouts/check-positions/{}"
CALC = "/api/v1/payouts/calculate"
REQUEST = "/api/v1/payouts/request"
MINE = "/api/v1/payouts/mine"
SUMMARY = "/api/v1/accounts/funding-summary"
LOGIN = 21000001


class LiveMt4:
    """펀디드(live) MT4 모의 서버: 잔고·열린 포지션 조회, 잔고 차감, 거래 잠금."""

    def __init__(self) -> None:
        self.balance = 10500.0
        self.positions: list[dict] = []
        self.fail = False
        self.read_only: bool | None = None
        self.calls: list[tuple[str, str]] = []

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.calls.append((request.method, request.url.path))
        if self.fail:
            return httpx.Response(500, json={"code": "MtServerError"})
        body = json.loads(request.content) if request.content else None
        if request.url.path == f"/api/mt4/accounts/{LOGIN}/balance" and request.method == "GET":
            return httpx.Response(200, json={"balance": self.balance, "equity": self.balance})
        if request.url.path == f"/api/mt4/accounts/{LOGIN}/balance" and request.method == "POST":
            self.balance = round(self.balance + body["value"], 2)
            return httpx.Response(200, json={"orderId": 777001})
        if request.url.path == f"/api/mt4/accounts/{LOGIN}/readonly":
            self.read_only = body["value"]
            return httpx.Response(200)
        if request.url.path == f"/api/mt4/accounts/{LOGIN}/orders/open":
            return httpx.Response(200, json=self.positions)
        return httpx.Response(404)

    def writes(self) -> list[tuple[str, str]]:
        return [c for c in self.calls if c[0] != "GET"]


@pytest.fixture
def live_mt4(monkeypatch):
    fake = LiveMt4()
    monkeypatch.setattr(settings, "mt4_live_base_url", "https://mt4-live.test")
    monkeypatch.setattr(settings, "mt4_live_api_key", "live-key")
    mt4.set_transport(httpx.MockTransport(fake.handler))
    yield fake
    mt4.set_transport(None)


def _trade(account_id, order, days_ago):
    # 서버 거래일 정오(11시 진입·12시 청산)에 둔다: now() 기준이면 MT4 서버 자정 직후 실행 때
    # 진입·청산이 서로 다른 거래일로 나뉘어 거래일 수가 달라진다.
    run_sql(
        "insert into core.trading_account_trades (account_id, mt4_order, mt4_login, type, action, is_open,"
        " open_time, close_time) select $1, $2, $3, 'Buy', 'BUY', false, noon - interval '1 hour', noon"
        " from (select (date_trunc('day', now() at time zone $5) - make_interval(days => $4)"
        " + interval '12 hours') at time zone $5 as noon) d",
        account_id, order, LOGIN, days_ago, settings.risk_trading_timezone,
    )


def test_payout_request_flow(client, admin_headers, buyer, live_mt4):  # noqa: F811
    _, account_id, _ = _funded_account(client, admin_headers, payout_period_days=0)
    aid = str(account_id)

    # 열린 포지션 확인 (대기 주문은 포지션이 아님)
    assert client.get(CHECK.format(aid), headers=buyer).json() == {
        "ok": True, "message": "No active positions. Payout can be requested."
    }
    live_mt4.positions = [{"ticket": 1, "type": "Buy"}, {"ticket": 2, "type": "BuyLimit"}]
    res = client.get(CHECK.format(aid), headers=buyer)
    assert res.status_code == 400 and res.json()["error_code"] == "active_positions_detected"
    assert client.post(REQUEST, headers=buyer, json={"account_id": aid}).json()["error_code"] == (
        "active_positions_detected"
    )
    live_mt4.positions = [{"ticket": 2, "type": "BuyLimit"}]

    # 남의 계좌는 찾을 수 없음
    assert client.get(CHECK.format(aid), headers=admin_headers).status_code == 404

    # 예상 금액: 서버가 MT4 잔고로 계산 (웹이 보낸 금액은 무시). 기본 분배율 80%
    calc = client.post(CALC, headers=buyer, json={"account_id": aid, "amount": 99999}).json()
    assert calc == {"gross_profit": 500.0, "trader_share": 400.0, "amount": 400.0, "fee": 0.0, "total_fee": 100.0,
                    "profit_split_pct": 80.0, "currency": "USDT", "network": None}

    res = client.post(REQUEST, headers=buyer, json={"account_id": aid, "amount": 1, "currency": "USDT",
                                                    "network": "", "wallet_address": ""})
    assert res.status_code == 200, res.text
    out = res.json()
    assert (out["status"], out["gross_profit"], out["trader_share"], out["amount"], out["mt4_login"]) == (
        "REQUESTED", 500.0, 400.0, 400.0, LOGIN
    )
    assert out["user_email"] == BUYER and out["user_nickname"] == "김 철수"
    # MT4에는 요청 안에서 아무것도 쓰지 않는다. 거래 잠금은 Worker 작업으로
    assert live_mt4.writes() == []
    acc = run_sql("select status from core.trading_accounts where id = $1", account_id)[0]
    assert acc["status"] == "PENDING_PAYOUT"
    job = run_sql("select payload from core.jobs where kind = 'mt4.set_read_only'")
    assert len(job) == 1 and json.loads(job[0]["payload"]) == {"account_id": aid, "read_only": True}
    hist = run_sql("select action, from_status, to_status from core.trading_account_status_history")
    assert [tuple(h.values()) for h in hist] == [("PAYOUT_REQUEST", "ACTIVE", "PENDING_PAYOUT")]
    req = run_sql("select balance_at_request, capital from core.payout_requests")[0]
    assert (float(req["balance_at_request"]), float(req["capital"])) == (10500, 10000)
    assert [r["to_status"] for r in run_sql("select to_status from core.payout_request_history")] == ["REQUESTED"]

    # 진행 중이면 다시 신청할 수 없다
    again = client.post(REQUEST, headers=buyer, json={"account_id": aid})
    assert again.status_code == 409 and again.json()["error_code"] == "payout_in_progress"

    # 내역·상단 요약
    mine = client.get(MINE, headers=buyer, params={"account_id": aid}).json()
    assert (mine["total"], mine["pages"], mine["items"][0]["id"]) == (1, 1, out["id"])
    assert client.get(MINE, headers=admin_headers).json()["total"] == 0
    assert client.get(MINE, headers=buyer, params={"account_id": ""}).json()["total"] == 1
    assert client.get(MINE, headers=buyer, params={"account_id": "x"}).status_code == 422
    summary = client.get(SUMMARY, headers=buyer).json()
    assert summary == {"total_fundings": 1, "active_fundings": 1, "closed_fundings": 0, "total_payout": 0.0,
                       "pending_payout_amount": 400.0, "pending_payout_count": 1,
                       "by_product": [{"product_id": summary["by_product"][0]["product_id"],
                                       "product_name": "Funded 10K", "count": 1}]}

    # 지급 완료되면 누적 정산액에 들어간다 (지급 실행은 3단계)
    run_sql("update core.payout_requests set status = 'EXECUTED', executed_at = now()")
    detail = client.get(f"/api/v1/accounts/{aid}", headers=buyer).json()
    assert detail["total_completed_payout"] == 400.0
    summary = client.get(SUMMARY, headers=buyer).json()
    assert (summary["total_payout"], summary["pending_payout_count"]) == (400.0, 0)


def test_payout_request_rules(client, admin_headers, buyer, live_mt4):  # noqa: F811
    rs = _ruleset(client, admin_headers, min_trading_days=2)
    _, account_id, _ = _funded_account(client, admin_headers, ruleset_id=rs["id"], payout_period_days=14)
    aid = str(account_id)

    def err():
        res = client.post(REQUEST, headers=buyer, json={"account_id": aid})
        assert res.status_code >= 400, res.text
        return res.json()["error_code"]

    # 출금 주기: 계좌 시작 후 14일
    assert err() == "payout_period_not_reached"
    run_sql("update core.trading_accounts set start_at = now() - interval '15 days' where id = $1", account_id)
    # 최소 거래일: 2일 (진입·청산이 있는 날)
    _trade(account_id, 1, 3)
    assert err() == "not_enough_trading_days"
    _trade(account_id, 2, 5)
    # 최소 출금 금액 (수익 기준)
    client.put(RULES, headers=admin_headers, json={"min_payout_amount": 600})
    assert err() == "below_min_payout"
    client.put(RULES, headers=admin_headers, json={"min_payout_amount": 500})
    # 수익 없음
    live_mt4.balance = 10000
    assert err() == "no_profit"
    assert client.post(CALC, headers=buyer, json={"account_id": aid}).json()["error_code"] == "no_profit"
    # MT4 조회 실패
    live_mt4.fail = True
    assert err() == "broker_unavailable"
    live_mt4.fail = False
    live_mt4.balance = 10500
    assert client.post(REQUEST, headers=buyer, json={"account_id": aid}).status_code == 200

    # 지급 완료 뒤에는 기준이 마지막 지급 시각으로 바뀐다 (주기·거래일을 다시 센다)
    run_sql("update core.payout_requests set status = 'EXECUTED', executed_at = now() - interval '1 day'")
    run_sql("update core.trading_accounts set status = 'ACTIVE' where id = $1", account_id)
    assert err() == "payout_period_not_reached"
    run_sql("update core.payout_requests set executed_at = now() - interval '20 days'")
    run_sql("update core.trading_account_trades set open_time = open_time - interval '30 days',"
            " close_time = close_time - interval '30 days'")
    assert err() == "not_enough_trading_days"

    # 거래할 수 없는 상태
    run_sql("update core.trading_accounts set status = 'INACTIVE' where id = $1", account_id)
    assert err() == "invalid_account_status"


def test_payout_request_needs_funded_account(client, admin_headers, buyer, live_mt4):  # noqa: F811
    _, account_id, _ = _funded_account(client, admin_headers, payout_period_days=0)
    run_sql("update core.trading_accounts set tier = 'CHALLENGE' where id = $1", account_id)
    res = client.post(REQUEST, headers=buyer, json={"account_id": str(account_id)})
    assert res.status_code == 400 and res.json()["error_code"] == "invalid_account_tier"
    assert client.post(REQUEST, headers=buyer, json={"account_id": "not-a-uuid"}).status_code == 422


# ── 3단계: 관리자 승인·거절, Worker 지급 ─────────────────────────

PENDING_LIST = "/api/v1/admin/wallets/requests/pending"
HISTORY_LIST = "/api/v1/admin/wallets/requests/history"


def _work(rounds=1):
    from app import db
    from app.jobs import mt4 as _m, payout as _p  # noqa: F401  처리기 등록
    from app.worker import run_job_queue

    db.get_engine()
    for _ in range(rounds):
        run_sql("update core.jobs set run_at = now() - interval '1 second' where status = 'PENDING'")
        asyncio.run(run_job_queue(db._sessionmaker))


def _requested(client, admin_headers, buyer, live_mt4):  # noqa: F811
    _, account_id, user_id = _funded_account(client, admin_headers, payout_period_days=0)
    res = client.post(REQUEST, headers=buyer, json={"account_id": str(account_id)})
    assert res.status_code == 200, res.text
    _work()  # 거래 잠금 작업
    assert live_mt4.read_only is True
    return account_id, user_id, res.json()["id"]


def _payout(pid):
    return run_sql("select * from core.payout_requests where id = $1", pid)[0]


def _account(account_id):
    return run_sql("select status, is_read_only, balance from core.trading_accounts where id = $1", account_id)[0]


def test_payout_approve_and_execute(client, admin_headers, buyer, live_mt4, sent_emails):  # noqa: F811
    account_id, user_id, pid = _requested(client, admin_headers, buyer, live_mt4)
    # 룰 감시 상태가 있으면 지급 뒤 기준선을 다시 잡는다
    run_sql(
        "insert into core.account_risk_state (account_id, capital, dd_amount, dd_floor, peak_close_equity,"
        " current_trading_date, day_start_balance, day_start_equity, last_equity)"
        " values ($1, 10000, 1000, 9500, 10500, current_date, 10500, 10500, 10500)", account_id,
    )

    # 백오피스 '입출금 승인' 목록에 Payout으로 보인다
    pending = client.get(PENDING_LIST, headers=admin_headers, params={"display_tx_type": "Payout"}).json()
    assert pending["total"] == 1
    item = pending["items"][0]
    assert (item["source"], item["ref_id"], item["display_tx_type"], item["direction"], item["amount"],
            item["status"], item["display_status"], item["source_account"]) == (
        "PAYOUT_REQ", pid, "Payout", "OUT", 400.0, "REQUESTED", "Pending", str(LOGIN)
    )
    assert client.get(PENDING_LIST, headers=admin_headers, params={"display_tx_type": "External Wallet"}).json()[
        "total"
    ] == 0
    summary = client.get("/api/v1/admin/wallets/requests/summary", headers=admin_headers).json()
    assert summary["withdraw_pending_count"] == 1
    assert client.get(PENDING_LIST, headers=admin_headers, params={"keyword": str(LOGIN)}).json()["total"] == 1

    assert client.post(f"/api/v1/admin/payouts/{pid}/approve", headers=buyer).status_code == 403
    wallet_before = _balance(client, buyer)
    res = client.post(f"/api/v1/admin/payouts/{pid}/approve", headers=admin_headers)
    assert res.status_code == 200, res.text
    assert res.json()["status"] == "APPROVED"
    # 지급 중이면 처리 이력에 Processing으로
    hist = client.get(HISTORY_LIST, headers=admin_headers).json()["items"]
    assert [(h["source"], h["display_status"]) for h in hist if h["source"] == "PAYOUT_REQ"] == [("PAYOUT_REQ", "Processing")]
    assert client.post(f"/api/v1/admin/payouts/{pid}/approve", headers=admin_headers).status_code == 409

    _work(rounds=3)  # 지급 → 잠금 해제·메일
    row = _payout(pid)
    assert (row["status"], row["mt4_ticket"], row["mt4_deducted_at"] is not None, row["executed_at"] is not None) == (
        "EXECUTED", 777001, True, True
    )
    assert live_mt4.balance == 10000 and live_mt4.read_only is False
    assert ("POST", f"/api/mt4/accounts/{LOGIN}/balance") in live_mt4.calls
    # 통합 지갑에 트레이더 몫, 원장: 차) 펀디드 지급 비용 / 대) 회원 지갑
    assert _balance(client, buyer) == wallet_before + 400
    ledger = _ledger()
    assert ledger["EXPENSE:FUNDED_PAYOUT"] == -400
    tx = run_sql("select tx_type, direction, amount from core.wallet_transactions where id = $1", row["wallet_tx_id"])[0]
    assert (tx["tx_type"], tx["direction"], float(tx["amount"])) == ("FUNDED_PAYOUT", "IN", 400)
    # 계좌 재개
    acc = _account(account_id)
    assert (acc["status"], acc["is_read_only"], float(acc["balance"])) == ("ACTIVE", False, 10000)
    actions = [r["action"] for r in run_sql(
        "select action from core.trading_account_status_history where account_id = $1 order by id", account_id)]
    assert actions == ["PAYOUT_REQUEST", "PAYOUT_EXECUTED"]
    # 기준선 재설정
    state = run_sql("select dd_floor, peak_close_equity, day_start_balance, day_start_equity from core.account_risk_state")[0]
    assert (float(state["dd_floor"]), state["peak_close_equity"], float(state["day_start_balance"]),
            float(state["day_start_equity"])) == (9000, None, 10000, 10000)
    # 트레이딩 보너스: 회사 몫 100 × 1% → 1 (대기)
    bonus = run_sql("select payout_request_id, company_share, bonus_amount, status from core.trading_bonus_records")
    assert [(b["payout_request_id"], float(b["company_share"]), float(b["bonus_amount"]), b["status"]) for b in bonus] == [
        (pid, 100, 1, "PENDING")
    ]
    # 상태 이력·메일
    assert [r["to_status"] for r in run_sql(
        "select to_status from core.payout_request_history where payout_request_id = $1 order by id", pid)] == [
        "REQUESTED", "APPROVED", "EXECUTED"
    ]
    approved = [m for m in sent_emails if m.get("payout_id") == pid]
    assert [m["purpose"] for m in approved] == ["payout_approved"]
    # 보상 인증서: PNG 첨부 + 본문 이미지
    assert approved[0]["attachments"] == "Altos-Funding-Certificate-of-Reward.png,certificate-preview.jpg"
    assert "cid:payout-certificate" in approved[0]["html"]
    hist = client.get(HISTORY_LIST, headers=admin_headers, params={"display_tx_type": "Payout"}).json()["items"]
    assert [(h["ref_id"], h["display_status"]) for h in hist] == [(pid, "Completed")]
    # 웹: 누적 정산액
    assert client.get(f"/api/v1/accounts/{account_id}", headers=buyer).json()["total_completed_payout"] == 400


def test_payout_reject(client, admin_headers, buyer, live_mt4, sent_emails):  # noqa: F811
    account_id, _, pid = _requested(client, admin_headers, buyer, live_mt4)
    url = f"/api/v1/admin/payouts/{pid}/reject"
    assert client.post(url, headers=admin_headers, json={"note": "  "}).json()["error_code"] == "rejection_reason_required"
    res = client.post(url, headers=admin_headers, json={"note": "거래 패턴 확인 필요", "note_en": "Trading pattern review needed"})
    assert res.status_code == 200, res.text
    assert (res.json()["status"], res.json()["rejected_reason"]) == ("REJECTED", "거래 패턴 확인 필요")
    assert client.post(url, headers=admin_headers, json={"note": "x"}).status_code == 409
    assert client.post(f"/api/v1/admin/payouts/{pid}/approve", headers=admin_headers).status_code == 409
    _work(rounds=2)
    # 계좌는 INACTIVE, MT4 잠금 유지, 잔고 그대로
    acc = _account(account_id)
    assert (acc["status"], acc["is_read_only"]) == ("INACTIVE", True)
    assert live_mt4.balance == 10500 and live_mt4.read_only is True
    assert [m["purpose"] for m in sent_emails if m.get("payout_id") == pid] == ["payout_rejected"]
    # 회원 언어(en)로 거절 사유를 보낸다 (2026-12-09 반려 사유 한국어·영어)
    assert "Trading pattern review needed" in [m for m in sent_emails if m.get("payout_id") == pid][0]["html"]
    hist = client.get(HISTORY_LIST, headers=admin_headers, params={"display_tx_type": "Payout"}).json()["items"]
    assert [(h["display_status"], h["reject_reason"]) for h in hist] == [("Failed", "거래 패턴 확인 필요")]
    assert run_sql("select count(*) n from core.trading_bonus_records")[0]["n"] == 0


def test_payout_balance_changed_fails_then_reapprove(client, admin_headers, buyer, live_mt4):  # noqa: F811
    account_id, _, pid = _requested(client, admin_headers, buyer, live_mt4)
    run_sql("insert into core.platform_config (scope, key, value) values ('REWARD', 'trading_bonus_rate', '0')"
            " on conflict (scope, key) do update set value = '0'")
    live_mt4.balance = 10600  # 신청 뒤 잔고가 바뀜
    client.post(f"/api/v1/admin/payouts/{pid}/approve", headers=admin_headers)
    _work()
    row = _payout(pid)
    assert row["status"] == "FAILED" and "신청 때" in row["last_error"] and row["mt4_deducted_at"] is None
    assert live_mt4.balance == 10600  # 차감하지 않음
    # 승인 대기 목록에 다시 나온다 (다시 승인하거나 거절)
    pending = client.get(PENDING_LIST, headers=admin_headers).json()["items"]
    assert [(p["status"], p["display_status"]) for p in pending if p["source"] == "PAYOUT_REQ"] == [("FAILED", "Pending")]

    # 잔고를 바로잡고 다시 승인 → 지급. 보너스 비율 0이면 보너스를 만들지 않는다
    live_mt4.balance = 10500
    assert client.post(f"/api/v1/admin/payouts/{pid}/approve", headers=admin_headers).status_code == 200
    _work(rounds=2)
    assert _payout(pid)["status"] == "EXECUTED" and live_mt4.balance == 10000
    assert run_sql("select count(*) n from core.trading_bonus_records")[0]["n"] == 0


def test_payout_lost_response_is_not_deducted_twice(client, admin_headers, buyer, live_mt4):  # noqa: F811
    account_id, _, pid = _requested(client, admin_headers, buyer, live_mt4)
    client.post(f"/api/v1/admin/payouts/{pid}/approve", headers=admin_headers)
    live_mt4.balance = 10000  # 지난 시도가 응답 없이 차감된 상태
    _work()
    row = _payout(pid)
    assert row["status"] == "EXECUTED" and row["mt4_ticket"] is None
    assert live_mt4.balance == 10000
    assert ("POST", f"/api/mt4/accounts/{LOGIN}/balance") not in live_mt4.calls


def test_payout_waits_for_read_only(client, admin_headers, buyer, live_mt4):  # noqa: F811
    account_id, _, pid = _requested(client, admin_headers, buyer, live_mt4)
    run_sql("update core.trading_accounts set is_read_only = false where id = $1", account_id)
    client.post(f"/api/v1/admin/payouts/{pid}/approve", headers=admin_headers)
    _work()
    assert _payout(pid)["status"] == "APPROVED" and live_mt4.balance == 10500
    _work(rounds=3)  # 잠금 작업 → 지급 재시도
    assert _payout(pid)["status"] == "EXECUTED" and live_mt4.balance == 10000


# ── 4단계: 펀디드 매출·출금이력·웹 거래 내역·대시보드·거래 재개 ──────────


def _executed(client, admin_headers, buyer, live_mt4):  # noqa: F811
    account_id, user_id, pid = _requested(client, admin_headers, buyer, live_mt4)
    client.post(f"/api/v1/admin/payouts/{pid}/approve", headers=admin_headers)
    _work(rounds=3)
    assert _payout(pid)["status"] == "EXECUTED"
    return account_id, user_id, pid


def test_payout_reports_and_history(client, admin_headers, buyer, live_mt4):  # noqa: F811
    account_id, user_id, pid = _executed(client, admin_headers, buyer, live_mt4)
    # 거절된 신청 하나 더 (매출에는 들어가지 않는다)
    run_sql("update core.trading_accounts set status = 'ACTIVE' where id = $1", account_id)
    live_mt4.balance = 10300
    rejected = client.post(REQUEST, headers=buyer, json={"account_id": str(account_id)}).json()["id"]
    client.post(f"/api/v1/admin/payouts/{rejected}/reject", headers=admin_headers, json={"note": "확인 필요"})

    # 매출 현황 > 펀디드: 지급 완료만, 수익·트레이더·회사 몫
    sales = client.get("/api/v1/admin/reports/sales/funded", headers=admin_headers, params={"period": "daily"}).json()
    assert sales["summary"] == {"request_count": 1, "request_amount": 500.0, "trader_amount": 400.0, "company_amount": 100.0}
    assert len(sales["items"]) == 1 and sales["items"][0]["request_count"] == 1
    assert sales["profit_split"] == {"trader_pct": 80.0, "company_pct": 20.0}
    none = client.get("/api/v1/admin/reports/sales/funded", headers=admin_headers,
                      params={"period": "daily", "start_date": "2020-01-01", "end_date": "2020-01-02"}).json()
    assert none["items"] == [] and none["summary"]["request_count"] == 0

    # 재무/정산 > 펀디드 출금이력
    listed = client.get("/api/v1/admin/payouts", headers=admin_headers).json()
    assert [(i["id"], i["status"]) for i in listed["items"]] == [(rejected, "REJECTED"), (pid, "EXECUTED")]
    first = listed["items"][1]
    assert (first["product_name"], first["company_share"], first["capital"], first["mt4_ticket"]) == (
        "Funded 10K", 100.0, 10000.0, 777001
    )
    assert client.get("/api/v1/admin/payouts", headers=admin_headers, params={"status": "EXECUTED"}).json()["total"] == 1
    assert client.get("/api/v1/admin/payouts", headers=admin_headers, params={"keyword": str(LOGIN)}).json()["total"] == 2
    assert client.get("/api/v1/admin/payouts", headers=admin_headers, params={"keyword": "nobody"}).json()["total"] == 0
    assert client.get("/api/v1/admin/payouts", headers=buyer).status_code == 403
    summary = client.get("/api/v1/admin/payouts/summary", headers=admin_headers).json()
    assert summary == {"total_count": 2, "pending_count": 0, "processing_count": 0, "executed_count": 1,
                       "executed_amount": 400.0, "company_amount": 100.0, "rejected_count": 1, "info_requested_count": 0}
    detail = client.get(f"/api/v1/admin/payouts/{pid}", headers=admin_headers).json()
    assert detail["approved_by_email"] == ADMIN_EMAIL and detail["account_status"] == "INACTIVE"
    assert [(h["to_status"], h["actor_email"]) for h in detail["history"]] == [
        ("REQUESTED", None), ("APPROVED", ADMIN_EMAIL), ("EXECUTED", None)
    ]
    rej = client.get(f"/api/v1/admin/payouts/{rejected}", headers=admin_headers).json()
    assert (rej["rejected_reason"], rej["rejected_by_email"]) == ("확인 필요", ADMIN_EMAIL)
    assert client.get("/api/v1/admin/payouts/999999", headers=admin_headers).status_code == 404

    # 웹 거래 내역: 지급 완료만 입금(Payout)으로
    tx = client.get("/api/v1/wallets/me/transactions", headers=buyer).json()["items"]
    payouts = [i for i in tx if i["display_tx_type"] == "Payout"]
    assert [(p["id"], p["deposit"], p["direction"], p["display_status"], p["reference_type"]) for p in payouts] == [
        (pid, 400.0, "IN", "Completed", "payout_request")
    ]
    deposits = client.get("/api/v1/wallets/me/transactions", headers=buyer, params={"category": "DEPOSIT"}).json()
    assert pid in [i["id"] for i in deposits["items"]]
    withdrawals = client.get("/api/v1/wallets/me/transactions", headers=buyer, params={"category": "WITHDRAW"}).json()
    assert pid not in [i["id"] for i in withdrawals["items"]]

    # 대시보드: 펀디드 정산(회사 몫)과 합산 매출
    dash = client.get("/api/v1/admin/dashboard/summary", headers=admin_headers, params={"range": "today"}).json()
    assert dash["revenue"]["funded"]["amount"] == 100.0 and dash["revenue"]["funded"]["ready"] is True
    assert dash["revenue"]["total"]["amount"] == dash["revenue"]["challenge"]["amount"] + 100.0
    trend = client.get("/api/v1/admin/dashboard/trends", headers=admin_headers, params={"metric": "revenue"}).json()
    assert trend["revenue"]["sum"] == 100.0 and sum(trend["revenue"]["funded"]) == 100.0


def test_payout_pending_in_dashboard_actions(client, admin_headers, buyer, live_mt4):  # noqa: F811
    _requested(client, admin_headers, buyer, live_mt4)
    actions = client.get("/api/v1/admin/dashboard/summary", headers=admin_headers).json()["actions"]
    assert actions["withdraw_pending_count"] == 1 and actions["withdraw_pending_amount"] == 400.0


def test_rejected_account_resumes_trading(client, admin_headers, buyer, live_mt4):  # noqa: F811
    """거절로 비활성이 된 펀디드 계좌는 계좌 관리의 '활성 복귀'로 다시 거래한다."""
    account_id, _, pid = _requested(client, admin_headers, buyer, live_mt4)
    client.post(f"/api/v1/admin/payouts/{pid}/reject", headers=admin_headers, json={"note": "확인 필요"})
    _work()
    res = client.post(f"/api/v1/admin/accounts/{account_id}/unfreeze", headers=admin_headers)
    assert res.status_code == 200, res.text
    _work()
    acc = _account(account_id)
    assert (acc["status"], acc["is_read_only"]) == ("ACTIVE", False) and live_mt4.read_only is False
    # 다시 신청할 수 있다
    assert client.post(REQUEST, headers=buyer, json={"account_id": str(account_id)}).status_code == 200
