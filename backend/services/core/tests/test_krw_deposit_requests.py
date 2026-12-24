"""원화(KRW) 입금 2단계: 회원 신청·취소, 송금 기한 만료, 관리자 승인 정산·원장."""

import asyncio
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from app.services import krw_deposit
from tests.conftest import run_sql
from tests.test_admin_users import _create, admin_headers  # noqa: F401
from tests.test_krw_deposit_settings import BANK, _add_rate, _put
from tests.test_login import _login, member  # noqa: F401
from tests.test_wallets import (  # noqa: F401
    _balance,
    _ledger_balanced,
    _user_wallet_liability,
    trader,
)

BASE = "/api/v1/wallets/me/krw-deposit"


@pytest.fixture
def krw_on(client, admin_headers):  # noqa: F811
    """수동 환율 1480 + 가산 0.5% = 적용 1487.40, 수수료 2%."""
    res = _put(
        client, admin_headers, reason="테스트", enabled=True, bank=BANK, rate_mode="MANUAL", manual_rate=1480,
        fee_pct=2, quote_minutes=60, notice="본인 명의 계좌에서 보내 주세요.\n\n송금인 명을 꼭 맞춰 주세요.",
    )
    assert res.status_code == 200, res.text
    return admin_headers


def _request(client, headers, amount=100, sender="홍길동", **extra):
    return client.post(BASE, headers=headers, json={"amount": amount, "sender_name": sender, **extra})


def _approve(client, headers, request_id, **body):
    return client.post(f"/api/v1/admin/wallets/deposits/{request_id}/approve", headers=headers, json=body or None)


def _expire(request_id, minutes_ago=1):
    run_sql(
        "update core.deposit_requests set quote_expires_at = now() - make_interval(mins => $2) where id = $1",
        request_id, minutes_ago,
    )


def test_config_and_availability(client, admin_headers, trader):  # noqa: F811
    cfg = client.get(BASE + "/config", headers=trader).json()
    assert cfg["enabled"] is False and cfg["available"] is False and cfg["unavailable_reason"] == "disabled"
    assert _request(client, trader).json()["error_code"] == "krw_deposit_disabled"

    # 켜도 자동 환율을 아직 못 받았으면 견적 불가
    _put(client, admin_headers, enabled=True, bank=BANK)
    cfg = client.get(BASE + "/config", headers=trader).json()
    assert cfg["unavailable_reason"] == "rate_unavailable"
    res = client.post(BASE + "/quote", headers=trader, json={"amount": 100})
    assert res.status_code == 503 and res.json()["error_code"] == "fx_rate_unavailable"

    _add_rate(1470)
    cfg = client.get(BASE + "/config", headers=trader).json()
    assert cfg["available"] is True and cfg["applied_rate"] == 1477.35 and cfg["open_request"] is None
    assert cfg["min_usdt"] == 10 and cfg["daily_max_usdt"] is None and cfg["daily_remaining_usdt"] is None
    assert "bank" not in cfg  # 계좌는 신청한 뒤에만 보여 준다
    assert client.get(BASE + "/config").status_code == 401


def test_kyc_only(client, krw_on):
    _put(client, krw_on, eligibility="KYC_APPROVED")
    _create(client, krw_on, email="nokyc@example.com")  # KYC NONE
    headers = {"Authorization": "Bearer " + _login(client, email="nokyc@example.com", password="Target123!").json()["access_token"]}
    cfg = client.get(BASE + "/config", headers=headers).json()
    assert cfg["available"] is False and cfg["unavailable_reason"] == "kyc_required"
    assert _request(client, headers).json()["error_code"] == "kyc_required"


def test_quote_and_request(client, krw_on, trader):  # noqa: F811
    q = client.post(BASE + "/quote", headers=trader, json={"amount": 100}).json()
    assert q == {
        "usdt": 100, "applied_rate": 1487.4, "rate_at": q["rate_at"], "fee_pct": 2,
        "converted_krw": 148740, "fee_krw": 2975, "total_krw": 151715, "quote_minutes": 60,
    }
    assert client.post(BASE + "/quote", headers=trader, json={"amount": 9.99}).json()["error_code"] == "amount_below_minimum"
    assert client.post(BASE + "/quote", headers=trader, json={"amount": 10.001}).json()["error_code"] == "invalid_amount"

    assert _request(client, trader, sender="  ").json()["error_code"] == "sender_name_required"
    assert _request(client, trader, sender="가" * 21).json()["error_code"] == "invalid_sender_name"
    # 화면에 보여 준 금액과 지금 계산이 다르면 새 견적을 돌려준다
    res = _request(client, trader, expected_total_krw=150000)
    assert res.status_code == 409 and res.json()["error_code"] == "quote_changed"
    assert res.json()["data"]["quote"]["total_krw"] == 151715

    res = _request(client, trader, sender=" 홍  길동 ", expected_total_krw=151715)
    assert res.status_code == 200, res.text
    req = res.json()
    assert req["status"] == "PENDING" and req["usdt"] == 100 and req["credited_usdt"] is None
    assert req["total_krw"] == 151715 and req["fee_krw"] == 2975 and req["applied_rate"] == 1487.4
    assert req["sender_name"] == "홍 길동" and req["bank"] == BANK

    # 진행 중 신청은 하나만, 설정 화면 계좌가 바뀌어도 신청 때 계좌를 그대로 보여 준다
    dup = _request(client, trader)
    assert dup.status_code == 409 and dup.json()["error_code"] == "krw_deposit_in_progress"
    assert dup.json()["data"]["request_id"] == req["request_id"]
    _put(client, krw_on, bank={**BANK, "account_number": "999-999"})
    detail = client.get(f"{BASE}/{req['request_id']}", headers=trader).json()
    assert detail["bank"] == BANK
    cfg = client.get(BASE + "/config", headers=trader).json()
    assert cfg["open_request"]["request_id"] == req["request_id"]

    # 웹 거래 내역·백오피스 승인 대기에 원화 정보와 함께 나온다
    item = client.get("/api/v1/wallets/me/transactions", headers=trader).json()["items"][0]
    assert item["method"] == "KRW" and item["krw_amount"] == 151715 and item["display_status"] == "Pending"
    assert item["description"] == "원화 입금 요청" and item["deposit"] == 100 and item["txid"] is None
    pending = client.get("/api/v1/admin/wallets/requests/pending", headers=krw_on, params={"keyword": "홍 길"}).json()
    assert pending["total"] == 1 and pending["items"][0]["sender_name"] == "홍 길동"


def test_limits(client, krw_on, trader):  # noqa: F811
    _put(client, krw_on, max_usdt=500, daily_max_usdt=600)
    assert _request(client, trader, amount=501).json()["error_code"] == "amount_above_maximum"
    first = _request(client, trader, amount=400).json()["request_id"]
    client.post(f"{BASE}/{first}/cancel", headers=trader)  # 취소한 신청은 한도에 넣지 않는다
    first = _request(client, trader, amount=400).json()["request_id"]
    _expire(first)
    asyncio.run(_expire_due())
    # 만료된 신청은 한도에서 빠진다 → 다시 400 가능, 그 뒤 승인되면 한도에 들어간다
    second = _request(client, trader, amount=400).json()["request_id"]
    assert _approve(client, krw_on, second, received_krw=606_860).status_code == 200
    cfg = client.get(BASE + "/config", headers=trader).json()
    assert cfg["daily_remaining_usdt"] == 200
    res = _request(client, trader, amount=201)
    assert res.json()["error_code"] == "daily_limit_exceeded" and res.json()["data"]["daily_remaining_usdt"] == 200
    assert _request(client, trader, amount=200).status_code == 200


async def _expire_due():
    from app import db as app_db

    app_db.get_engine()
    try:
        async with app_db._sessionmaker() as session:
            return await krw_deposit.expire_due(session)
    finally:
        await app_db.dispose_engine()


def test_cancel_and_expire(client, krw_on, trader):  # noqa: F811
    rid = _request(client, trader).json()["request_id"]
    res = client.post(f"{BASE}/{rid}/cancel", headers=trader)
    assert res.status_code == 200 and res.json()["status"] == "CANCELLED"
    assert client.post(f"{BASE}/{rid}/cancel", headers=trader).json()["error_code"] == "invalid_status"
    assert _approve(client, krw_on, rid, received_krw=151715).json()["error_code"] == "invalid_status"

    rid = _request(client, trader).json()["request_id"]
    assert asyncio.run(_expire_due()) == {}
    _expire(rid)
    assert asyncio.run(_expire_due()) == {"expired": 1}
    assert client.get(f"{BASE}/{rid}", headers=trader).json()["status"] == "EXPIRED"
    assert client.post(f"{BASE}/{rid}/cancel", headers=trader).json()["error_code"] == "invalid_status"
    # 회원 화면은 실패로, 백오피스는 늦은 입금을 승인할 수 있게 72시간 동안 승인 대기에 남긴다
    item = client.get("/api/v1/wallets/me/transactions", headers=trader).json()["items"][0]
    assert item["id"] == rid and item["display_status"] == "Failed"
    pending = client.get("/api/v1/admin/wallets/requests/pending", headers=krw_on).json()
    assert [i["id"] for i in pending["items"]] == [rid] and pending["items"][0]["status"] == "EXPIRED"
    _expire(rid, minutes_ago=73 * 60)
    assert client.get("/api/v1/admin/wallets/requests/pending", headers=krw_on).json()["total"] == 0

    # 만료된 신청도 반려할 수 있다
    res = client.post(f"/api/v1/admin/wallets/deposits/{rid}/reject", headers=krw_on, json={"reason": "입금 없음"})
    assert res.status_code == 200 and res.json()["status"] == "REJECTED"


def test_approve_exact_amount(client, krw_on, trader, sent_emails):  # noqa: F811
    rid = _request(client, trader).json()["request_id"]
    assert _approve(client, krw_on, rid).json()["error_code"] == "invalid_received_krw"

    preview = client.post(f"/api/v1/admin/krw-deposit/requests/{rid}/preview", headers=krw_on, json={"received_krw": 151715})
    assert preview.status_code == 200, preview.text
    p = preview.json()
    assert p["on_time"] is True and p["rate_basis"] == "QUOTE" and p["rate"] == 1487.4
    assert p["credited_usdt"] == 100 and p["fee_usdt"] == 2 and p["difference_krw"] == 0

    res = _approve(client, krw_on, rid, received_krw=151715)
    assert res.status_code == 200, res.text
    assert res.json()["status"] == "APPROVED" and res.json()["amount"] == 100
    assert _balance(client, trader) == 100
    row = run_sql("select * from core.deposit_requests where id = $1", rid)[0]
    assert row["received_krw"] == 151715 and row["settled_rate_basis"] == "QUOTE" and row["fee_usdt"] == Decimal("2.00")
    lines = {
        r["account_code"]: (r["debit"], r["credit"])
        for r in run_sql(
            "select account_code, sum(debit) debit, sum(credit) credit from core.journal_lines group by 1"
        )
    }
    assert lines["ASSET:BANK_KRW"] == (Decimal("102.00"), Decimal("0"))
    assert lines["LIABILITY:USER_WALLET"][1] == Decimal("100.00")
    assert lines["REVENUE:KRW_DEPOSIT_FEE"] == (Decimal("0"), Decimal("2.00"))
    assert _ledger_balanced() and _user_wallet_liability() == Decimal("100.00")
    assert _approve(client, krw_on, rid, received_krw=151715).json()["error_code"] == "invalid_status"
    assert client.get(f"{BASE}/{rid}", headers=trader).json()["credited_usdt"] == 100


def test_approve_different_amount(client, krw_on, trader):  # noqa: F811
    rid = _request(client, trader).json()["request_id"]
    # 150,000원만 들어옴 → 신청 환율로 150000 ÷ (1487.40 × 1.02) = 98.86 USDT (내림)
    res = _approve(client, krw_on, rid, received_krw=150000)
    assert res.status_code == 200, res.text
    assert res.json()["amount"] == 98.86
    row = run_sql("select amount, requested_usdt, fee_usdt, settled_rate from core.deposit_requests where id = $1", rid)[0]
    assert row["amount"] == Decimal("98.86") and row["requested_usdt"] == Decimal("100.00")
    assert row["fee_usdt"] == Decimal("1.98") and row["settled_rate"] == Decimal("1487.40")
    assert _balance(client, trader) == 98.86 and _ledger_balanced()


def test_approve_late_uses_current_rate(client, krw_on, trader):  # noqa: F811
    rid = _request(client, trader).json()["request_id"]
    _expire(rid, minutes_ago=30)
    asyncio.run(_expire_due())
    _put(client, krw_on, manual_rate=1500)  # 적용 1507.50

    # 기한 안 입금 시각을 넣으면 신청 환율 그대로
    on_time = run_sql("select quote_expires_at - interval '5 minutes' t from core.deposit_requests where id = $1", rid)[0]["t"]
    p = client.post(
        f"/api/v1/admin/krw-deposit/requests/{rid}/preview", headers=krw_on,
        json={"received_krw": 151715, "received_at": on_time.isoformat()},
    ).json()
    assert p["on_time"] is True and p["credited_usdt"] == 100

    # 기한 뒤 입금 → 지금 환율로: 151715 ÷ (1507.50 × 1.02) = 98.66
    res = _approve(client, krw_on, rid, received_krw=151715)
    assert res.status_code == 200, res.text
    assert res.json()["amount"] == 98.66
    row = run_sql("select settled_rate, settled_rate_basis, fee_usdt from core.deposit_requests where id = $1", rid)[0]
    assert row["settled_rate"] == Decimal("1507.50") and row["settled_rate_basis"] == "CURRENT"
    assert row["fee_usdt"] == Decimal("1.98") and _ledger_balanced()


def test_received_at_in_admin_history(client, krw_on, trader):  # noqa: F811
    """승인 때 넣은 통장 입금 시각은 저장되어 백오피스 내역에만 나온다."""
    rid = _request(client, trader).json()["request_id"]
    pending = client.get("/api/v1/admin/wallets/requests/pending", headers=krw_on).json()["items"][0]
    assert pending["received_at"] is None

    at = datetime.now(UTC).replace(microsecond=0) - timedelta(minutes=10)
    assert _approve(client, krw_on, rid, received_krw=151715, received_at=at.isoformat()).status_code == 200
    assert run_sql("select received_at from core.deposit_requests where id = $1", rid)[0]["received_at"] == at
    item = client.get("/api/v1/admin/wallets/requests/history", headers=krw_on).json()["items"][0]
    assert item["display_status"] == "Completed" and datetime.fromisoformat(item["received_at"]) == at
    mine = client.get("/api/v1/wallets/me/transactions", headers=trader).json()["items"][0]
    assert mine["id"] == rid and "received_at" not in mine


def test_usdt_deposit_unchanged(client, admin_headers, trader):  # noqa: F811
    res = client.post("/api/v1/wallets/me/deposit", headers=trader, json={"amount": 50, "tx_hash": "0xkrwtest", "network": "TRC20"})
    rid = res.json()["request_id"]
    item = client.get("/api/v1/admin/wallets/requests/pending", headers=admin_headers).json()["items"][0]
    assert item["method"] == "USDT" and "krw_amount" not in item
    assert _approve(client, admin_headers, rid).json()["amount"] == 50
    assert client.post("/api/v1/admin/krw-deposit/requests/%d/preview" % rid, headers=admin_headers,
                       json={"received_krw": 1}).json()["error_code"] == "request_not_found"


def test_krw_mails(client, krw_on, trader, sent_emails):  # noqa: F811
    run_sql("update core.users set locale = 'ko' where email = 'target@example.com'")
    rid = _request(client, trader).json()["request_id"]
    sent_emails.clear()
    assert _approve(client, krw_on, rid, received_krw=150000).status_code == 200
    (mail,) = sent_emails
    assert mail["purpose"] == "krw_deposit_confirmed"
    assert mail["subject"] == "[Altos Funding] 원화 입금 98.86 USDT 충전이 완료되었습니다"
    assert "150,000원" in mail["html"] and "1,487.40원" in mail["html"] and "1.98 USDT" in mail["html"]

    rid = _request(client, trader, amount=50).json()["request_id"]
    sent_emails.clear()
    client.post(f"/api/v1/admin/wallets/deposits/{rid}/reject", headers=krw_on, json={"reason": "입금 확인 안 됨"})
    (mail,) = sent_emails
    assert mail["purpose"] == "krw_deposit_rejected" and "입금 확인 안 됨" in mail["html"]
    assert "75,858원" in mail["html"] and "50.00 USDT" in mail["html"]
