"""펀디드 수익 출금(Payout) 1단계: 테이블 제약·설정값·펀디드 상품 출금 주기."""

import asyncpg
import pytest

from tests.conftest import run_sql
from tests.test_admin_users import ADMIN_EMAIL, admin_headers  # noqa: F401
from tests.test_catalog import _product
from tests.test_challenge_orders import BUYER, buyer  # noqa: F401
from tests.test_login import member  # noqa: F401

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
