"""백오피스 '운영 관리 > 입출금 반려 사유 관리' (2026-12-09 사용자 요청): 한국어·영어 사유 목록과 회원 언어 표시."""

from tests.conftest import run_sql
from tests.test_admin_users import admin_headers  # noqa: F401
from tests.test_login import member  # noqa: F401
from tests.test_wallets import TRADER, _deposit, _withdraw, trader  # noqa: F401

URL = "/api/v1/admin/reject-reasons"
OPTIONS = "/api/v1/admin/wallets/reject-reasons"


def _items(client, headers):
    return client.get(URL, headers=headers).json()["items"]


def test_defaults_are_the_old_list(client, admin_headers):  # noqa: F811
    data = client.get(URL, headers=admin_headers).json()
    assert [i["ko"] for i in data["items"]] == ["TXID 불일치", "입금 금액 불일치", "지갑 주소 오류", "지원하지 않는 네트워크", "KYC 미인증"]
    assert all(i["en"] and i["enabled"] and i["applies_to"] == "ALL" for i in data["items"])
    assert data["updated_at"] is None and data["last_reason"] is None
    assert len(client.get(OPTIONS, headers=admin_headers, params={"direction": "IN"}).json()["items"]) == 5


def test_validation(client, admin_headers):  # noqa: F811
    items = _items(client, admin_headers)
    put = lambda body: client.put(URL, headers=admin_headers, json=body).json()["error_code"]  # noqa: E731
    assert put({"items": items, "reason": "x"}) == "no_changes"
    assert put({"items": [{**items[0], "en": " "}], "reason": "x"}) == "reason_text_required"
    assert put({"items": [items[0], {**items[1], "ko": items[0]["ko"]}], "reason": "x"}) == "duplicate_reason"
    assert put({"items": [{"ko": "직접 입력", "en": "Other"}], "reason": "x"}) == "reserved_reason"
    assert put({"items": [{**items[0], "applies_to": "BOTH"}], "reason": "x"}) == "invalid_value"
    assert put({"items": items[:1], "reason": " "}) == "reason_required"


def test_edit_filter_and_history(client, admin_headers):  # noqa: F811
    items = _items(client, admin_headers)
    items[0] = {**items[0], "applies_to": "DEPOSIT", "en": "Transaction ID mismatch"}
    items[2] = {**items[2], "applies_to": "WITHDRAWAL"}
    items[4] = {**items[4], "enabled": False}
    new = items[:4] + [items[4], {"ko": "중복 신청", "en": "Duplicate request", "applies_to": "ALL", "enabled": True}]
    res = client.put(URL, headers=admin_headers, json={"items": new, "reason": "사유 정리"})
    assert res.status_code == 200, res.text
    saved = res.json()
    assert saved["last_reason"] == "사유 정리" and saved["items"][-1]["id"]  # 새 항목은 id가 생긴다

    dep = [i["ko"] for i in client.get(OPTIONS, headers=admin_headers, params={"direction": "IN"}).json()["items"]]
    out = [i["ko"] for i in client.get(OPTIONS, headers=admin_headers, params={"direction": "OUT"}).json()["items"]]
    assert dep == ["TXID 불일치", "입금 금액 불일치", "지원하지 않는 네트워크", "중복 신청"]
    assert out == ["입금 금액 불일치", "지갑 주소 오류", "지원하지 않는 네트워크", "중복 신청"]

    # 삭제·순서 변경
    reordered = [saved["items"][1], saved["items"][0]]
    assert client.put(URL, headers=admin_headers, json={"items": reordered, "reason": "순서"}).status_code == 200
    hist = client.get(f"{URL}/history", headers=admin_headers).json()
    assert hist["total"] == 2
    latest, first = hist["items"]
    assert "순서 변경" in latest["changes"] and "삭제: 중복 신청" in latest["changes"]
    assert "영어 수정(TXID 불일치): TXID mismatch → Transaction ID mismatch" in first["changes"]
    assert "추가: 중복 신청 / Duplicate request" in first["changes"]
    assert "사용 안 함: KYC 미인증" in first["changes"]


def test_reject_saves_both_languages_and_member_sees_own_language(client, admin_headers, trader, sent_emails):  # noqa: F811
    dep = _deposit(client, trader).json()["request_id"]
    res = client.post(f"/api/v1/admin/wallets/deposits/{dep}/reject", headers=admin_headers,
                      json={"reason": "TXID 불일치", "reason_en": "TXID mismatch"})
    assert res.status_code == 200, res.text
    row = run_sql("select reject_reason, reject_reason_en from core.deposit_requests where id = $1", dep)[0]
    assert (row["reject_reason"], row["reject_reason_en"]) == ("TXID 불일치", "TXID mismatch")
    # 회원 언어 기본(en) → 영어 사유 메일
    mail = [m for m in sent_emails if m["purpose"] == "deposit_rejected"][-1]
    assert "TXID mismatch" in mail["html"] and "TXID 불일치" not in mail["html"]
    item = client.get("/api/v1/wallets/me/transactions", headers=trader).json()["items"][0]
    assert (item["reject_reason"], item["reject_reason_en"]) == ("TXID 불일치", "TXID mismatch")

    # 한국어 회원 → 한국어 사유, 영어를 안 보낸 직접 입력 → 한국어 그대로
    run_sql("update core.users set locale = 'ko' where email = $1", TRADER)
    dep2 = _deposit(client, trader, tx_hash="0xdef456").json()["request_id"]
    client.post(f"/api/v1/admin/wallets/deposits/{dep2}/reject", headers=admin_headers,
                json={"reason": "TXID 불일치", "reason_en": "TXID mismatch"})
    mail = [m for m in sent_emails if m["purpose"] == "deposit_rejected"][-1]
    assert "TXID 불일치" in mail["html"]
    dep3 = _deposit(client, trader, tx_hash="0x789aaa").json()["request_id"]
    client.post(f"/api/v1/admin/wallets/deposits/{dep3}/reject", headers=admin_headers, json={"reason": "직접 쓴 사유"})
    row = run_sql("select reject_reason, reject_reason_en from core.deposit_requests where id = $1", dep3)[0]
    assert (row["reject_reason"], row["reject_reason_en"]) == ("직접 쓴 사유", None)


def test_withdraw_reject_english(client, admin_headers, trader, sent_emails):  # noqa: F811
    dep = _deposit(client, trader).json()["request_id"]
    client.post(f"/api/v1/admin/wallets/deposits/{dep}/approve", headers=admin_headers)
    wid = _withdraw(client, trader).json()["request_id"]
    res = client.post(f"/api/v1/admin/wallets/withdrawals/{wid}/reject", headers=admin_headers,
                      json={"note": "지갑 주소 오류", "note_en": "Invalid wallet address"})
    assert res.status_code == 200, res.text
    mail = [m for m in sent_emails if m["purpose"] == "withdrawal_rejected"][-1]
    assert "Invalid wallet address" in mail["html"]
    item = [i for i in client.get("/api/v1/wallets/me/transactions", headers=trader).json()["items"] if i["reject_reason"]][0]
    assert item["reject_reason_en"] == "Invalid wallet address"
