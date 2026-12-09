"""백오피스 '운영 관리 > 긴급 점검': 구매·입금·출금 스위치 (2026-12-09 사용자 결정)."""

from app.config import settings
from tests.test_admin_users import admin_headers  # noqa: F401
from tests.test_login import PASSWORD, member  # noqa: F401
from tests.test_rbac_admin import _make_admin, sup  # noqa: F401
from tests.test_wallets import _deposit, _withdraw, trader  # noqa: F401

URL = "/api/v1/admin/emergency-maintenance"
STATUS = "/api/v1/service-status"
ALL_ON = {"purchase_enabled": True, "deposit_enabled": True, "withdraw_enabled": True}


def _save(client, headers, reason="장애 대응", **switches):
    body = {**ALL_ON, **switches, "reason": reason}
    return client.put(URL, headers=headers, json=body)


def _paused(res, feature):
    assert res.status_code == 503, res.text
    body = res.json()
    assert body["error_code"] == "service_paused"
    assert body["data"]["feature"] == feature
    assert body["data"]["message_en"]
    return body


def test_defaults_all_open_without_login(client, admin_headers):  # noqa: F811
    status = client.get(STATUS)  # 로그인 없이 읽는다
    assert status.status_code == 200
    assert status.json() == {
        **ALL_ON,
        "message_ko": "현재 긴급 점검 중으로 일시적으로 이용할 수 없습니다.",
        "message_en": "This service is temporarily unavailable due to emergency maintenance.",
    }
    admin = client.get(URL, headers=admin_headers).json()
    assert admin["purchase_enabled"] is True and admin["updated_at"] is None and admin["last_reason"] is None


def test_reason_required_and_no_changes(client, admin_headers):  # noqa: F811
    assert _save(client, admin_headers, reason=" ", purchase_enabled=False).json()["error_code"] == "reason_required"
    assert _save(client, admin_headers).json()["error_code"] == "no_changes"
    assert client.get(STATUS).json()["purchase_enabled"] is True


def test_purchase_switch_blocks_join(client, admin_headers, trader):  # noqa: F811
    # 켜져 있으면 평소 검사(없는 대회 → 404)까지 간다
    join = "/api/v1/challenges/no-such-challenge/join"
    assert client.post(join, headers=trader, json={"quantity": 1}).status_code == 404

    res = _save(client, admin_headers, purchase_enabled=False)
    assert res.status_code == 200, res.text
    assert res.json()["purchase_enabled"] is False and res.json()["last_reason"] == "장애 대응"
    assert client.get(STATUS).json()["purchase_enabled"] is False
    body = _paused(client.post(join, headers=trader, json={"quantity": 1}), "purchase")
    assert body["message"] == "현재 긴급 점검 중으로 일시적으로 이용할 수 없습니다."
    # 입금·출금은 그대로
    assert _deposit(client, trader).status_code == 200


def test_deposit_switch_blocks_usdt_and_krw(client, admin_headers, trader):  # noqa: F811
    pending = _deposit(client, trader, tx_hash="before-pause").json()["request_id"]
    _save(client, admin_headers, deposit_enabled=False, message_ko="입금 점검 중", message_en="Deposit paused")
    body = _paused(_deposit(client, trader, tx_hash="during-pause"), "deposit")
    assert body["message"] == "입금 점검 중" and body["data"]["message_en"] == "Deposit paused"
    _paused(client.post("/api/v1/wallets/me/krw-deposit/quote", headers=trader, json={"amount": 100}), "deposit")
    _paused(client.post("/api/v1/wallets/me/krw-deposit", headers=trader, json={"amount": 100, "sender_name": "홍길동"}), "deposit")
    # 이미 들어온 신청은 관리자가 그대로 승인한다
    res = client.post(f"/api/v1/admin/wallets/deposits/{pending}/approve", headers=admin_headers)
    assert res.status_code == 200 and res.json()["status"] == "APPROVED"
    # 출금은 막히지 않는다
    assert _withdraw(client, trader, amount=20).status_code == 200


def test_withdraw_switch_blocks_usdt_and_krw(client, admin_headers, trader):  # noqa: F811
    _deposit(client, trader, tx_hash="fund")
    _save(client, admin_headers, withdraw_enabled=False)
    _paused(_withdraw(client, trader, amount=20), "withdraw")
    _paused(client.post("/api/v1/wallets/me/krw-withdraw/quote", headers=trader, json={"amount": 20, "bank_name": "KB", "account_number": "123456", "account_holder": "Tar"}), "withdraw")
    _paused(client.post("/api/v1/wallets/me/krw-withdraw", headers=trader, json={"amount": 20, "bank_name": "KB", "account_number": "123456", "account_holder": "Tar"}), "withdraw")
    assert client.get(STATUS).json() == {
        **ALL_ON, "withdraw_enabled": False,
        "message_ko": "현재 긴급 점검 중으로 일시적으로 이용할 수 없습니다.",
        "message_en": "This service is temporarily unavailable due to emergency maintenance.",
    }


def test_pause_without_reauth_resume_needs_reauth(client, sup, monkeypatch):  # noqa: F811
    monkeypatch.setattr(settings, "admin_reauth_required", True)
    # 끄기는 사유만으로 바로
    assert _save(client, sup, deposit_enabled=False, withdraw_enabled=False).status_code == 200
    # 안내 문구만 바꾸는 것도 재인증 없이
    res = client.put(URL, headers=sup, json={
        **ALL_ON, "deposit_enabled": False, "withdraw_enabled": False, "message_ko": "곧 재개합니다", "reason": "문구"})
    assert res.status_code == 200 and res.json()["message_ko"] == "곧 재개합니다"
    # 다시 켜기는 재인증
    res = _save(client, sup, reason="복구 완료", withdraw_enabled=False)
    assert res.status_code == 403 and res.json()["error_code"] == "reauth_required"
    assert client.get(STATUS).json()["deposit_enabled"] is False
    token = client.post("/api/v1/admin/me/reauth", headers=sup, json={"password": PASSWORD}).json()["reauth_token"]
    res = client.put(URL, headers={**sup, "X-Reauth-Token": token},
                     json={**ALL_ON, "withdraw_enabled": False, "reason": "복구 완료"})
    assert res.status_code == 200, res.text
    status = client.get(STATUS).json()
    assert status["deposit_enabled"] is True and status["withdraw_enabled"] is False
    # 문구를 비우면 기본 문구로 돌아간다
    assert status["message_ko"] == "현재 긴급 점검 중으로 일시적으로 이용할 수 없습니다."

    hist = client.get(f"{URL}/history", headers=sup).json()
    assert hist["total"] == 3
    latest = hist["items"][0]
    assert latest["reason"] == "복구 완료" and latest["admin_email"]
    assert {"field": "deposit_enabled", "label": "입금", "old": False, "new": True} in latest["changes"]
    assert any(c["field"] == "message_ko" and c["old"] == "곧 재개합니다" for c in latest["changes"])
    first = hist["items"][-1]
    assert {c["field"] for c in first["changes"]} == {"deposit_enabled", "withdraw_enabled"}


def test_message_too_long(client, admin_headers):  # noqa: F811
    res = client.put(URL, headers=admin_headers, json={**ALL_ON, "purchase_enabled": False, "message_en": "x" * 301, "reason": "r"})
    assert res.status_code == 422 and res.json()["error_code"] == "message_too_long"


def test_permissions_by_role(client, sup, monkeypatch):  # noqa: F811
    monkeypatch.setattr(settings, "rbac_mode", "enforce")
    _, ops = _make_admin(client, sup, "ops@example.com", "operations")
    _, auditor = _make_admin(client, sup, "aud@example.com", "auditor")
    _, finance = _make_admin(client, sup, "fin@example.com", "finance")
    assert _save(client, ops, purchase_enabled=False).status_code == 200
    assert client.get(URL, headers=auditor).status_code == 200
    assert client.get(f"{URL}/history", headers=auditor).status_code == 200
    assert _save(client, auditor, deposit_enabled=False).status_code == 403
    assert client.get(URL, headers=finance).status_code == 403


def test_generic_platform_config_cannot_touch_switches(client, admin_headers):  # noqa: F811
    res = client.get("/api/v1/admin/platform-config/SERVICE_CONTROL", headers=admin_headers)
    assert res.status_code == 422
