"""회원 탈퇴 조건 (2026-12-16 사용자 결정): 막는 조건·$50 이하 잔액 포기·본인 확인·관리자 강제 탈퇴."""


from tests.conftest import run_sql
from tests.test_account import _code
from tests.test_admin_users import ADMIN_EMAIL, admin_headers  # noqa: F401
from tests.test_login import _login, member  # noqa: F401
from tests.test_wallets import (  # noqa: F401
    TRADER,
    _deposit,
    _ledger_balanced,
    _user_wallet_liability,
    trader,
)

TRADER_PASSWORD = "Target123!"
CHECK = "/api/v1/auth/account/withdraw/check"
WITHDRAW = "/api/v1/auth/account/withdraw"


def _uid(email=TRADER):
    return run_sql("select id::text from core.users where email = $1", email)[0]["id"]


def _fund(client, trader, admin_headers, amount):  # noqa: F811
    dep = _deposit(client, trader, amount=amount, tx_hash=f"0xfund{amount}").json()["request_id"]
    res = client.post(f"/api/v1/admin/wallets/deposits/{dep}/approve", headers=admin_headers)
    assert res.status_code == 200, res.text


def _product():
    run_sql("insert into core.products (id, name, capital) values ('1999', 'WD Test', 10000) on conflict do nothing")


def _account(email=TRADER, tier="CHALLENGE", status="ACTIVE", source=None):
    _product()
    return run_sql(
        "insert into core.trading_accounts (user_id, product_id, tier, mt4_server, mt4_group, capital, status, "
        "provision_status, source_account_id) select id, '1999', $2, 'demo', 'g', 10000, $3, 'DONE', $4::uuid "
        "from core.users where email = $1 returning id::text",
        email, tier, status, source,
    )[0]["id"]


def _codes(res):
    return [b["code"] for b in res.json()["blockers"]]


def test_check_clean_account_and_password_withdraw(client, trader, sent_emails):  # noqa: F811
    body = client.get(CHECK, headers=trader).json()
    assert body["can_withdraw"] is True and body["blockers"] == [] and body["warnings"] == []
    assert body["verify_method"] == "PASSWORD" and body["forfeit_required"] is False and body["forfeit_limit"] == 50

    # 비밀번호 없이·틀린 비밀번호로는 탈퇴 안 됨
    assert client.post(WITHDRAW, headers=trader).json()["error_code"] == "invalid_password"
    assert client.post(WITHDRAW, headers=trader, json={"password": "wrong"}).json()["error_code"] == "invalid_password"
    res = client.post(WITHDRAW, headers=trader, json={"password": TRADER_PASSWORD})
    assert res.status_code == 200, res.text
    assert run_sql("select status from core.users where id = $1::uuid", _uid_after_withdraw())[0]["status"] == "WITHDRAWN"


def _uid_after_withdraw():
    return run_sql("select id::text from core.users where email like 'withdrawn_%'")[0]["id"]


def test_blockers(client, trader, admin_headers):  # noqa: F811
    uid = _uid()
    challenge = _account(status="ACTIVE")
    passed = _account(status="PASSED")
    _account(tier="FUNDED", status="PENDING_PAYOUT", source=challenge)
    _deposit(client, trader, amount=20, tx_hash="0xpending")
    run_sql("insert into core.reward_records (user_id, amount, status) values ($1::uuid, 10, 'PENDING')", uid)
    run_sql("insert into core.payout_requests (account_id, user_id, mt4_login, capital, balance_at_request, gross_profit, "
            "profit_split_pct, trader_share, amount, status) values ($1::uuid, $2::uuid, 1, 10000, 10500, 500, 80, 400, 400, "
            "'REQUESTED')", passed, uid)

    res = client.get(CHECK, headers=trader)
    assert res.json()["can_withdraw"] is False
    assert set(_codes(res)) == {"CHALLENGE_IN_PROGRESS", "FUNDED_ISSUE_PENDING", "FUNDED_ACTIVE", "DEPOSIT_PENDING",
                                "REWARD_PENDING", "PAYOUT_PENDING"}
    res = client.post(WITHDRAW, headers=trader, json={"password": TRADER_PASSWORD})
    assert res.status_code == 409 and res.json()["error_code"] == "withdraw_blocked"
    # 관리자 화면에서도 같은 조건
    res = client.get(f"/api/v1/admin/users/{uid}/withdraw-check", headers=admin_headers)
    assert set(_codes(res)) >= {"CHALLENGE_IN_PROGRESS", "FUNDED_ACTIVE"}
    res = client.post(f"/api/v1/admin/users/{uid}/withdraw", headers=admin_headers)
    assert res.status_code == 409 and res.json()["error_code"] == "withdraw_blocked"
    assert run_sql("select status from core.users where id = $1::uuid", uid)[0]["status"] == "ACTIVE"


def test_negative_and_over_limit_balance(client, trader, admin_headers):  # noqa: F811
    client.get("/api/v1/wallets/me", headers=trader)  # 지갑 만들기
    run_sql("update core.wallets set balance_usdt = -5")
    assert _codes(client.get(CHECK, headers=trader)) == ["NEGATIVE_BALANCE"]
    run_sql("update core.wallets set balance_usdt = 50.01")
    res = client.get(CHECK, headers=trader).json()
    assert res["blockers"] == [{"code": "BALANCE_OVER_LIMIT", "count": 1, "amount": 50.01, "limit": 50.0}]


def test_small_balance_forfeit(client, trader, admin_headers, sent_emails):  # noqa: F811
    _fund(client, trader, admin_headers, 30)
    body = client.get(CHECK, headers=trader).json()
    assert body["can_withdraw"] is True and body["forfeit_required"] is True and body["balance"] == 30

    res = client.post(WITHDRAW, headers=trader, json={"password": TRADER_PASSWORD})
    assert res.status_code == 400 and res.json()["error_code"] == "balance_forfeit_required"
    res = client.post(WITHDRAW, headers=trader, json={"password": TRADER_PASSWORD, "forfeit_balance": True})
    assert res.status_code == 200, res.text

    assert run_sql("select balance_usdt from core.wallets")[0]["balance_usdt"] == 0
    assert _user_wallet_liability() == 0 and _ledger_balanced()
    row = run_sql("select coalesce(sum(credit - debit), 0) v from core.journal_lines "
                  "where account_code = 'REVENUE:FORFEITED_BALANCE'")[0]
    assert row["v"] == 30
    assert run_sql("select count(*) n from core.wallet_transactions where tx_type = 'BALANCE_FORFEIT'")[0]["n"] == 1


def test_two_factor_verify(client, trader):  # noqa: F811
    setup = client.post("/api/v1/auth/2fa/setup", headers=trader).json()
    assert client.post("/api/v1/auth/2fa/verify", headers=trader, json={"code": _code(setup["secret"])}).status_code == 200
    assert client.get(CHECK, headers=trader).json()["verify_method"] == "2FA"
    # 2FA를 켜면 비밀번호로는 안 되고 OTP가 필요하다
    res = client.post(WITHDRAW, headers=trader, json={"password": TRADER_PASSWORD})
    assert res.json()["error_code"] == "totp_required"
    res = client.post(WITHDRAW, headers=trader, json={"code": _code(setup["secret"], 1)})
    assert res.status_code == 200, res.text


def test_email_code_for_account_without_password(client, trader, sent_emails):  # noqa: F811
    run_sql("update core.users set password_hash = null where email = $1", TRADER)
    assert client.get(CHECK, headers=trader).json()["verify_method"] == "EMAIL_CODE"
    assert client.post(WITHDRAW, headers=trader).json()["error_code"] == "verification_code_required"
    res = client.post("/api/v1/auth/account/withdraw/send-code", headers=trader)
    assert res.status_code == 200, res.text
    assert sent_emails[-1]["email"] == TRADER
    code = sent_emails[-1]["code"]
    wrong = "000000" if code != "000000" else "111111"
    assert client.post(WITHDRAW, headers=trader, json={"code": wrong}).status_code == 400
    res = client.post(WITHDRAW, headers=trader, json={"code": code})
    assert res.status_code == 200, res.text


def test_send_code_not_needed_with_password(client, trader):  # noqa: F811
    res = client.post("/api/v1/auth/account/withdraw/send-code", headers=trader)
    assert res.json()["error_code"] == "withdraw_code_not_needed"


def test_admin_withdraw_with_forfeit_and_force(client, trader, admin_headers):  # noqa: F811
    uid = _uid()
    _fund(client, trader, admin_headers, 20)
    url = f"/api/v1/admin/users/{uid}/withdraw"
    assert client.post(url, headers=admin_headers).json()["error_code"] == "balance_forfeit_required"

    _account(status="ACTIVE")
    # 강제 탈퇴: 사유 필수, 슈퍼관리자만
    assert client.post(url, headers=admin_headers, json={"force": True}).json()["error_code"] == "reason_required"
    run_sql("delete from core.admin_user_roles")
    run_sql("insert into core.admin_user_roles (user_id, role_id) select u.id, r.id from core.users u, core.admin_roles r "
            "where u.email = $1 and r.code = 'operations'", ADMIN_EMAIL)
    res = client.post(url, headers=admin_headers, json={"force": True, "reason": "본인 요청"})
    assert res.status_code == 403 and res.json()["error_code"] == "super_admin_required"
    run_sql("delete from core.admin_user_roles")
    run_sql("insert into core.admin_user_roles (user_id, role_id) select u.id, r.id from core.users u, core.admin_roles r "
            "where u.email = $1 and r.code = 'super_admin'", ADMIN_EMAIL)
    res = client.post(url, headers=admin_headers, json={"force": True, "reason": "본인 요청"})
    assert res.status_code == 200, res.text
    # 강제 탈퇴는 잔액을 건드리지 않는다
    assert run_sql("select balance_usdt from core.wallets w join core.users u on u.id = w.user_id "
                   "where u.id = $1::uuid", uid)[0]["balance_usdt"] == 20
    reason = run_sql("select reason from core.user_status_history where user_id = $1::uuid order by id desc limit 1", uid)
    assert reason[0]["reason"] == "관리자 강제 탈퇴: 본인 요청"


def test_warnings_do_not_block(client, trader, member):  # noqa: F811
    uid = _uid()
    run_sql("update core.member_relations set sponsor_id = $1::uuid, placement_parent_id = $1::uuid "
            "where member_id <> $1::uuid", uid)
    body = client.get(CHECK, headers=trader).json()
    assert body["can_withdraw"] is True
    assert {w["code"] for w in body["warnings"]} == {"HAS_REFERRALS", "HAS_DOWNLINE"}


