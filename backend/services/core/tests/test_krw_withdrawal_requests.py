"""원화(KRW) 출금 2단계: 회원 신청·취소, 관리자 승인·반려, 원장·거래 내역."""

from decimal import Decimal

import pytest

from tests.conftest import run_sql
from tests.test_admin_users import _create, admin_headers  # noqa: F401
from tests.test_krw_withdrawal_settings import DEPOSIT_URL, _add_rate, _put
from tests.test_login import _login, member  # noqa: F401
from tests.test_wallets import (  # noqa: F401
    TRADER,
    _balance,
    _deposit,
    _ledger_balanced,
    _user_wallet_liability,
    _withdraw,
    trader,
)

BASE = "/api/v1/wallets/me/krw-withdraw"
ADMIN_W = "/api/v1/admin/wallets/withdrawals"
ACCOUNT = {"bank_name": "국민은행", "account_number": "110-123-456789", "account_holder": "홍길동"}


@pytest.fixture
def krw_on(client, admin_headers):  # noqa: F811
    """수동 기준 환율 1480 (입금 설정과 공유) − 차감 0.5% = 출금 적용 1472.60, 수수료 1%."""
    assert _put(client, admin_headers, url=DEPOSIT_URL, rate_mode="MANUAL", manual_rate=1480).status_code == 200
    res = _put(client, admin_headers, enabled=True, fee_pct=1, notice="본인 명의 계좌로만 보내 드립니다.\n\n평일에 처리합니다.")
    assert res.status_code == 200, res.text
    return admin_headers


@pytest.fixture
def funded(client, admin_headers, trader):  # noqa: F811
    dep = _deposit(client, trader, amount=300).json()["request_id"]
    client.post(f"/api/v1/admin/wallets/deposits/{dep}/approve", headers=admin_headers)
    assert _balance(client, trader) == 300
    return trader


def _request(client, headers, amount=100, **extra):
    return client.post(BASE, headers=headers, json={"amount": amount, **ACCOUNT, **extra})


def test_config_and_availability(client, admin_headers, trader):  # noqa: F811
    cfg = client.get(BASE + "/config", headers=trader).json()
    assert cfg["enabled"] is False and cfg["available"] is False and cfg["unavailable_reason"] == "disabled"
    assert _request(client, trader).json()["error_code"] == "krw_withdrawal_disabled"

    _put(client, admin_headers, enabled=True)
    cfg = client.get(BASE + "/config", headers=trader).json()
    assert cfg["unavailable_reason"] == "rate_unavailable"
    res = client.post(BASE + "/quote", headers=trader, json={"amount": 100})
    assert res.status_code == 503 and res.json()["error_code"] == "fx_rate_unavailable"

    _add_rate(1470)
    cfg = client.get(BASE + "/config", headers=trader).json()
    assert cfg["available"] is True and cfg["applied_rate"] == 1462.65 and cfg["saved_account"] is None
    assert cfg["min_usdt"] == 10 and cfg["daily_remaining_usdt"] is None and cfg["open_requests"] == []
    assert client.get(BASE + "/config").status_code == 401


def test_kyc_only(client, krw_on):
    _create(client, krw_on, email="nokyc@example.com")  # KYC NONE
    run_sql("update core.users set is_email_enabled = false where email = 'nokyc@example.com'")
    headers = {"Authorization": "Bearer " + _login(client, email="nokyc@example.com", password="Target123!").json()["access_token"]}
    # 전체 회원이면 KYC 없이도 이용 가능 (잔고가 없어 신청은 안 됨)
    cfg = client.get(BASE + "/config", headers=headers).json()
    assert cfg["available"] is True and cfg["kyc_required"] is False
    assert _request(client, headers).json()["error_code"] == "insufficient_balance"
    # USDT 출금도 같은 이용 대상 설정을 따른다
    assert _withdraw(client, headers).json()["error_code"] == "insufficient_balance"

    _put(client, krw_on, eligibility="KYC_APPROVED")
    cfg = client.get(BASE + "/config", headers=headers).json()
    assert cfg["available"] is False and cfg["unavailable_reason"] == "kyc_required" and cfg["kyc_required"] is True
    assert _request(client, headers).json()["error_code"] == "kyc_required"
    assert _withdraw(client, headers).json()["error_code"] == "kyc_required"

    # 원화 출금을 꺼도 USDT 출금에는 이용 대상 설정이 그대로 적용된다
    _put(client, krw_on, enabled=False)
    cfg = client.get(BASE + "/config", headers=headers).json()
    assert cfg["unavailable_reason"] == "disabled" and cfg["kyc_required"] is True
    assert _withdraw(client, headers).json()["error_code"] == "kyc_required"


def test_quote_and_request(client, krw_on, funded):
    q = client.post(BASE + "/quote", headers=funded, json={"amount": 100}).json()
    # 100 × 1472.60 = 147,260원, 수수료 1% 1,473원 → 받을 원화 145,787원
    assert q == {
        "usdt": 100, "applied_rate": 1472.6, "rate_at": None, "fee_pct": 1, "round_unit": 1,
        "converted_krw": 147260, "fee_krw": 1473, "rounding_krw": 0, "payout_krw": 145787,
    }
    assert client.post(BASE + "/quote", headers=funded, json={"amount": 9.99}).json()["error_code"] == "amount_below_minimum"

    assert _request(client, funded, bank_name=" ").json()["error_code"] == "bank_name_required"
    assert _request(client, funded, account_number="12-34").json()["error_code"] == "invalid_account_number"
    assert _request(client, funded, account_number="1234abcd").json()["error_code"] == "invalid_account_number"
    assert _request(client, funded, account_holder="  ").json()["error_code"] == "account_holder_required"
    assert _request(client, funded, amount=300.01).json()["error_code"] == "insufficient_balance"
    res = _request(client, funded, expected_payout_krw=140000)
    assert res.status_code == 409 and res.json()["error_code"] == "quote_changed"
    assert res.json()["data"]["quote"]["payout_krw"] == 145787
    assert _balance(client, funded) == 300

    res = _request(client, funded, account_holder=" 홍  길동 ", expected_payout_krw=145787)
    assert res.status_code == 200, res.text
    req = res.json()
    assert req["status"] == "REQUESTED" and req["usdt"] == 100 and req["fee_usdt"] == 1
    assert req["payout_krw"] == 145787 and req["fee_krw"] == 1473 and req["applied_rate"] == 1472.6
    assert (req["bank_name"], req["account_number"], req["account_holder"]) == ("국민은행", "110123456789", "홍 길동")
    assert _balance(client, funded) == 200  # 신청 즉시 차감

    # 진행 중 신청 수 제한 없음, 마지막 계좌를 다음 신청 때 채움
    assert _request(client, funded, amount=50, account_number="9999-0000-1111").status_code == 200
    cfg = client.get(BASE + "/config", headers=funded).json()
    assert cfg["saved_account"] == {"bank_name": "국민은행", "account_number": "999900001111", "account_holder": "홍길동"}
    assert client.get(f"{BASE}/{req['request_id']}", headers=funded).json()["account_number"] == "110123456789"

    # 신청 때 고정한 금액은 환율이 바뀌어도 그대로
    _put(client, krw_on, url=DEPOSIT_URL, manual_rate=1500)
    assert client.get(f"{BASE}/{req['request_id']}", headers=funded).json()["payout_krw"] == 145787


def test_round_unit_and_daily_limit(client, krw_on, funded):
    _put(client, krw_on, round_unit=100, daily_max_usdt=150)
    assert client.post(BASE + "/quote", headers=funded, json={"amount": 100}).json()["payout_krw"] == 145700
    first = _request(client, funded, amount=100).json()
    res = _request(client, funded, amount=60)
    assert res.status_code == 400 and res.json()["error_code"] == "daily_limit_exceeded"
    assert res.json()["data"]["daily_remaining_usdt"] == 50
    # 취소한 신청은 한도에서 빠진다
    client.post(f"{BASE}/{first['request_id']}/cancel", headers=funded)
    assert client.get(BASE + "/config", headers=funded).json()["daily_remaining_usdt"] == 150
    assert _request(client, funded, amount=150).status_code == 200


def test_cancel(client, krw_on, funded, admin_headers):  # noqa: F811
    req = _request(client, funded).json()
    opened = client.get(BASE + "/config", headers=funded).json()["open_requests"]
    assert [o["request_id"] for o in opened] == [req["request_id"]] and opened[0]["payout_krw"] == 145787
    _create(client, admin_headers, email="other@example.com")
    other = {"Authorization": "Bearer " + _login(client, email="other@example.com", password="Target123!").json()["access_token"]}
    assert client.post(f"{BASE}/{req['request_id']}/cancel", headers=other).status_code == 404

    res = client.post(f"{BASE}/{req['request_id']}/cancel", headers=funded)
    assert res.status_code == 200 and res.json()["status"] == "CANCELLED" and res.json()["cancelled_at"]
    assert _balance(client, funded) == 300
    assert client.post(f"{BASE}/{req['request_id']}/cancel", headers=funded).json()["error_code"] == "invalid_status"
    assert client.get(BASE + "/config", headers=funded).json()["open_requests"] == []
    # 취소된 건은 승인할 수 없다
    res = client.post(f"{ADMIN_W}/{req['request_id']}/approve", headers=admin_headers, json={})
    assert res.json()["error_code"] == "invalid_status"
    assert _ledger_balanced() and _user_wallet_liability() == Decimal("300.00")

    hist = client.get("/api/v1/wallets/me/transactions", headers=funded).json()["items"][0]
    assert hist["display_status"] == "Failed" and hist["status"] == "CANCELLED"


def test_approve_and_reject(client, krw_on, funded, admin_headers, sent_emails):  # noqa: F811
    w1 = _request(client, funded).json()
    w2 = _request(client, funded, amount=50).json()

    pend = client.get("/api/v1/admin/wallets/requests/pending", headers=admin_headers).json()["items"]
    item = next(i for i in pend if i["id"] == w1["request_id"])
    assert item["method"] == "KRW" and item["krw_amount"] == 145787 and item["description"] == "원화 출금 요청"
    assert item["account_number"] == "110123456789" and item["account_holder"] == "홍길동" and item["wallet_address"] is None
    found = client.get("/api/v1/admin/wallets/requests/pending", headers=admin_headers, params={"keyword": "홍길동"}).json()
    assert found["total"] == 2
    detail = item["krw_withdrawal"]
    assert detail["converted_krw"] == 147260 and detail["fee_krw"] == 1473 and detail["payout_krw"] == 145787
    assert detail["applied_rate"] == 1472.6 and detail["fee_pct"] == 1.0 and detail["rounding_krw"] == 0
    assert detail["holder_matches"] is False and detail["sent_at"] is None  # 회원 이름 'Tar' ≠ 예금주 '홍길동'
    run_sql("update core.users set first_name = '길동', last_name = '홍' where email = $1", TRADER)
    pend = client.get("/api/v1/admin/wallets/requests/pending", headers=admin_headers).json()["items"]
    detail = next(i for i in pend if i["id"] == w1["request_id"])["krw_withdrawal"]
    assert detail["holder_matches"] is True and detail["member_name"] == "홍 길동"

    url = f"{ADMIN_W}/{w1['request_id']}/approve"
    assert client.post(url, headers=admin_headers, json={"sent_at": "2099-01-01T00:00:00+09:00"}).json()["error_code"] == "invalid_sent_at"
    assert client.post(url, headers=admin_headers, json={"sent_at": "2000-01-01T00:00:00+09:00"}).json()["error_code"] == "invalid_sent_at"
    run_sql("update core.users set locale = 'ko' where email = $1", TRADER)
    sent_emails.clear()
    res = client.post(url, headers=admin_headers, json={"memo": "국민 이체 #A1"})
    assert res.status_code == 200, res.text
    assert res.json()["status"] == "APPROVED" and res.json()["tx_hash"] is None
    row = run_sql("select sent_at, admin_memo, processed_at from core.withdrawal_requests where id = $1", w1["request_id"])[0]
    assert row["sent_at"] and row["admin_memo"] == "국민 이체 #A1" and row["processed_at"]
    (mail,) = sent_emails
    assert mail["purpose"] == "krw_withdrawal_confirmed"
    assert mail["subject"] == "[Altos Funding] 원화 출금 145,787원 송금이 완료되었습니다"
    assert "********6789" in mail["html"] and "110123456789" not in mail["html"] and "1,472.60원" in mail["html"]
    assert "1,473원" in mail["html"] and "100.00 USDT" in mail["html"]
    hist = client.get("/api/v1/admin/wallets/requests/history", headers=admin_headers).json()["items"]
    assert next(i for i in hist if i["id"] == w1["request_id"])["krw_withdrawal"]["admin_memo"] == "국민 이체 #A1"
    sent_emails.clear()

    res = client.post(f"{ADMIN_W}/{w2['request_id']}/reject", headers=admin_headers, json={"note": "예금주가 회원 이름과 다릅니다"})
    assert res.json()["status"] == "REJECTED"
    assert _balance(client, funded) == 200  # 300 − 100 (승인) − 50 + 50 (반려 되돌림)
    (mail,) = sent_emails
    assert mail["purpose"] == "krw_withdrawal_rejected" and "예금주가 회원 이름과 다릅니다" in mail["html"]
    assert "50.00 USDT" in mail["html"] and "72,894원" in mail["html"]

    assert _ledger_balanced() and _user_wallet_liability() == Decimal("200.00")
    rows = run_sql("select account_code, sum(credit - debit) v from core.journal_lines group by 1 order by 1")
    by = {r["account_code"]: r["v"] for r in rows}
    assert by["ASSET:BANK_KRW"] == Decimal("99.00")  # 원화 통장에서 나간 돈 (USDT 환산, 수수료 뺀 금액)
    assert by["REVENUE:KRW_WITHDRAWAL_FEE"] == Decimal("1.00")
    assert by["LIABILITY:WITHDRAWAL_PENDING"] == Decimal("0.00")

    totals = client.get("/api/v1/admin/wallets/requests/history/totals", headers=admin_headers).json()
    assert totals["total_withdraw_amount"] == 100.0

    # 웹 거래 내역: 원화 금액·계좌 끝 4자리
    items = client.get("/api/v1/wallets/me/transactions", headers=funded, params={"category": "WITHDRAW"}).json()["items"]
    assert [(i["display_status"], i["withdraw"]) for i in items] == [("Failed", 50.0), ("Completed", 100.0)]
    done = items[1]
    assert done["method"] == "KRW" and done["krw_amount"] == 145787 and done["fee"] == 1.0
    assert done["account_number"] == "********6789" and done["bank_name"] == "국민은행" and done["address"] is None
    assert items[0]["reject_reason"] == "예금주가 회원 이름과 다릅니다"


def test_usdt_withdraw_still_needs_tx_hash(client, krw_on, funded, admin_headers):  # noqa: F811
    from tests.test_wallets import _withdraw

    w = _withdraw(client, funded, amount=20).json()
    res = client.post(f"{ADMIN_W}/{w['request_id']}/approve", headers=admin_headers, json={})
    assert res.status_code == 422 and res.json()["error_code"] == "tx_hash_required"
    hist = client.get("/api/v1/wallets/me/transactions", headers=funded).json()["items"][0]
    assert hist["method"] == "USDT" and "krw_amount" not in hist


def test_email_code_required(client, krw_on, funded, sent_emails):
    run_sql("update core.users set is_email_enabled = true where email = $1", TRADER)
    assert _request(client, funded).json()["error_code"] == "verification_code_required"
    send = "/api/v1/auth/email/send-verification"
    assert client.post(send, headers=funded, json={"email": TRADER, "purpose": "WITHDRAW_REQUEST"}).status_code == 201
    code = sent_emails[-1]["code"]
    # 계좌번호가 틀리면 코드를 쓰지 않는다
    assert _request(client, funded, account_number="1", verification_code=code).json()["error_code"] == "invalid_account_number"
    assert _request(client, funded, verification_code=code).status_code == 200
    assert _balance(client, funded) == 200


def test_admin_history_type_and_direction_filters(client, krw_on, funded, admin_headers):  # noqa: F811
    """입출금 내역 필터: Bank=원화 입출금만, External Wallet=USDT 입출금만, direction IN/OUT. 합계 카드도 같은 조건."""
    from tests.test_wallets import _withdraw

    krw = _request(client, funded).json()
    assert client.post(f"{ADMIN_W}/{krw['request_id']}/approve", headers=admin_headers, json={}).status_code == 200
    usdt = _withdraw(client, funded, amount=20).json()
    res = client.post(f"{ADMIN_W}/{usdt['request_id']}/approve", headers=admin_headers, json={"tx_hash": "0x" + "a" * 64})
    assert res.status_code == 200, res.text

    hist_url = "/api/v1/admin/wallets/requests/history"
    totals_url = hist_url + "/totals"

    def items(**params):
        rows = client.get(hist_url, headers=admin_headers, params=params).json()["items"]
        return sorted((r["tx_type"], r["method"]) for r in rows)

    assert items() == [("DEPOSIT", "USDT"), ("WITHDRAW", "KRW"), ("WITHDRAW", "USDT")]
    assert items(display_tx_type="Bank") == [("WITHDRAW", "KRW")]
    assert items(display_tx_type="External Wallet") == [("DEPOSIT", "USDT"), ("WITHDRAW", "USDT")]
    assert items(direction="IN") == [("DEPOSIT", "USDT")]
    assert items(direction="OUT", display_tx_type="External Wallet") == [("WITHDRAW", "USDT")]

    def totals(**params):
        t = client.get(totals_url, headers=admin_headers, params=params).json()
        return t["total_deposit_amount"], t["total_withdraw_amount"]

    assert totals() == (300.0, 120.0)
    assert totals(display_tx_type="Bank") == (0.0, 100.0)
    assert totals(display_tx_type="External Wallet") == (300.0, 20.0)
    assert totals(direction="IN") == (300.0, 0.0)
    assert totals(direction="OUT") == (0.0, 120.0)
    assert totals(display_tx_type="Payout") == (0.0, 0.0)
