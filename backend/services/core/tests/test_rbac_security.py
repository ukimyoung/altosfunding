"""백오피스 역할별 권한 (RBAC) 4단계: 관리자 로그인·2FA 필수·재인증·세션 12시간·IP 허용 목록·개인정보 가림."""

import time
from datetime import UTC, datetime

import pyotp
import pytest

from app.config import settings
from tests.conftest import run_sql
from tests.test_login import PASSWORD, _login, member  # noqa: F401
from tests.test_rbac_admin import PW, _make_admin, _member, _role_id, _user_id, sup  # noqa: F401

SUPER_EMAIL = "super@example.com"
BACKOFFICE = {"X-Client-App": "backoffice"}


def _code(secret: str, steps_ahead: int = 0) -> str:
    totp = pyotp.TOTP(secret)
    return totp.at(time.time() + steps_ahead * totp.interval)


def _bo_login(client, email, password=PW):
    return client.post(
        "/api/v1/auth/login", headers=BACKOFFICE,
        json={"email": email, "password": password, "recaptcha_token": "t"},
    )


def _enable_2fa(client, headers):
    setup = client.post("/api/v1/auth/2fa/setup", headers=headers).json()
    res = client.post("/api/v1/auth/2fa/verify", headers=headers, json={"code": _code(setup["secret"])})
    assert res.status_code == 200, res.text
    return setup["secret"]


@pytest.fixture
def secure(monkeypatch):
    monkeypatch.setattr(settings, "admin_web_login_blocked", True)
    monkeypatch.setattr(settings, "admin_reauth_required", True)


def test_admin_login_only_on_backoffice(client, sup, secure):  # noqa: F811
    _member(client, sup, "plain@example.com")
    # 관리자 계정은 웹에서 로그인할 수 없다
    web = _login(client, email=SUPER_EMAIL, password=PASSWORD)
    assert web.status_code == 403 and web.json()["error_code"] == "admin_web_login_blocked"
    # 백오피스에서는 된다. 일반 회원은 백오피스에 로그인할 수 없다
    bo = _bo_login(client, SUPER_EMAIL, PASSWORD)
    assert bo.status_code == 200, bo.text
    plain = _bo_login(client, "plain@example.com")
    assert plain.status_code == 403 and plain.json()["error_code"] == "not_admin"
    assert _login(client, email="plain@example.com", password=PW).status_code == 200

    # 웹 쿠키로 남은 관리자 세션도 갱신할 수 없다 (백오피스 헤더가 없으면)
    assert client.post("/api/v1/auth/refresh").status_code == 200  # 마지막 쿠키는 일반 회원 → 그대로 갱신
    bo = _bo_login(client, SUPER_EMAIL, PASSWORD)
    res = client.post("/api/v1/auth/refresh")
    assert res.status_code == 401 and res.json()["error_code"] == "admin_web_login_blocked"


def test_admin_session_is_12_hours_fixed(client, sup):  # noqa: F811
    res = _bo_login(client, SUPER_EMAIL, PASSWORD)
    assert res.status_code == 200
    cookie = res.headers["set-cookie"]
    max_age = int(cookie.split("Max-Age=")[1].split(";")[0])
    assert 12 * 3600 - 60 <= max_age <= 12 * 3600
    first = run_sql("select expires_at from core.refresh_tokens where revoked_at is null")[0]["expires_at"]
    hours = (first - datetime.now(UTC)).total_seconds() / 3600
    assert 11.9 < hours <= 12
    # 갱신해도 만료 시각은 처음 로그인 기준 그대로
    assert client.post("/api/v1/auth/refresh", headers=BACKOFFICE).status_code == 200
    again = run_sql("select expires_at from core.refresh_tokens where revoked_at is null")[0]["expires_at"]
    assert again == first


def test_reauth_required_for_sensitive_actions(client, sup, secure):  # noqa: F811
    uid = _member(client, sup, "cand@example.com")
    body = {"user_id": uid, "role_id": _role_id("cs"), "reason": "지정"}
    res = client.post("/api/v1/admin/admins", headers=sup, json=body)
    assert res.status_code == 403 and res.json()["error_code"] == "reauth_required"
    # 조회는 재인증 없이 된다
    assert client.get("/api/v1/admin/roles", headers=sup).status_code == 200

    # 2FA를 안 켠 관리자는 비밀번호로 재인증
    me = client.get("/api/v1/admin/me/permissions", headers=sup).json()
    assert me["reauth_method"] == "password" and me["reauth_required"] is True
    bad = client.post("/api/v1/admin/me/reauth", headers=sup, json={"password": "wrong"})
    assert bad.status_code == 400
    ok = client.post("/api/v1/admin/me/reauth", headers=sup, json={"password": PASSWORD})
    assert ok.status_code == 200, ok.text
    token = ok.json()["reauth_token"]
    res = client.post("/api/v1/admin/admins", headers={**sup, "X-Reauth-Token": token}, json=body)
    assert res.status_code == 200, res.text

    # 다른 관리자의 재인증 토큰은 쓸 수 없다
    ops_id = _member(client, sup, "ops@example.com")
    client.post("/api/v1/admin/admins", headers={**sup, "X-Reauth-Token": token},
                json={"user_id": ops_id, "role_id": _role_id("operations"), "reason": "지정"})
    ops = {"Authorization": f"Bearer {_bo_login(client, 'ops@example.com').json()['access_token']}"}
    other = client.post("/api/v1/admin/me/reauth", headers=ops, json={"password": PW}).json()["reauth_token"]
    res = client.put(f"/api/v1/admin/admins/{uid}/role", headers={**sup, "X-Reauth-Token": other},
                     json={"role_id": _role_id("finance"), "reason": "변경"})
    assert res.json()["error_code"] == "reauth_required"

    # 2FA를 켠 관리자는 OTP로만 재인증
    secret = _enable_2fa(client, sup)
    assert client.post("/api/v1/admin/me/reauth", headers=sup, json={"password": PASSWORD}).json()["error_code"] == "reauth_code_required"
    ok = client.post("/api/v1/admin/me/reauth", headers=sup, json={"code": _code(secret, 1)})
    assert ok.status_code == 200, ok.text

    # 거부된 요청은 감사 로그에 DENIED로 남는다
    denied = run_sql("select count(*) as n from core.admin_audit_logs where result = 'DENIED' and permission_key = 'admin_account.create'")
    assert denied[0]["n"] >= 1


def test_reauth_routes():
    """역할·권한 변경, 관리자 지정·해제, 입출금·펀디드 출금 승인, 주문 취소만 재인증을 요구한다."""
    from tests.test_rbac import _admin_routes

    got = {f"{m} {p}" for m, p, perms, _ in _admin_routes() if perms and getattr(perms[0], "reauth", False)}
    assert got == {
        "POST /api/v1/admin/roles",
        "PATCH /api/v1/admin/roles/{role_id}",
        "PUT /api/v1/admin/roles/{role_id}/permissions",
        "DELETE /api/v1/admin/roles/{role_id}",
        "POST /api/v1/admin/admins",
        "PUT /api/v1/admin/admins/{user_id}/role",
        "POST /api/v1/admin/admins/{user_id}/revoke",
        "POST /api/v1/admin/admins/{user_id}/reset-2fa",
        "PATCH /api/v1/admin/users/{user_id}/security",
        "POST /api/v1/admin/admins/{user_id}/logout",
        "POST /api/v1/admin/wallets/deposits/{request_id}/approve",
        "POST /api/v1/admin/wallets/withdrawals/{request_id}/approve",
        "POST /api/v1/admin/payouts/{payout_id}/approve",
        "POST /api/v1/admin/challenges/orders/{order_id}/cancel",
    }


def test_admin_2fa_required(client, sup, monkeypatch):  # noqa: F811
    monkeypatch.setattr(settings, "admin_2fa_required", True)
    res = client.get("/api/v1/admin/users", headers=sup)
    assert res.status_code == 403 and res.json()["error_code"] == "admin_2fa_required"
    me = client.get("/api/v1/admin/me/permissions", headers=sup)
    assert me.status_code == 200 and me.json()["two_factor_required"] is True and me.json()["two_factor_enabled"] is False
    secret = _enable_2fa(client, sup)
    assert client.get("/api/v1/admin/users", headers=sup).status_code == 200
    # 2FA 필수일 때 관리자는 스스로 끌 수 없다
    res = client.post("/api/v1/auth/2fa/disable", headers=sup, json={"code": _code(secret, 1)})
    assert res.json()["error_code"] == "admin_2fa_cannot_disable"


def test_ip_allowlist(client, sup, monkeypatch):  # noqa: F811
    monkeypatch.setattr(settings, "admin_ip_allowlist", "198.51.100.0/24, 203.0.113.9")
    blocked = client.get("/api/v1/admin/users", headers={**sup, "X-Forwarded-For": "192.0.2.1"})
    assert blocked.status_code == 403 and blocked.json()["error_code"] == "admin_ip_not_allowed"
    assert client.get("/api/v1/admin/users", headers={**sup, "X-Forwarded-For": "198.51.100.20"}).status_code == 200
    assert client.get("/api/v1/admin/me/permissions", headers={**sup, "X-Forwarded-For": "203.0.113.9"}).status_code == 200
    res = client.post("/api/v1/auth/login", headers={**BACKOFFICE, "X-Forwarded-For": "192.0.2.1"},
                      json={"email": SUPER_EMAIL, "password": PASSWORD, "recaptcha_token": "t"})
    assert res.json()["error_code"] == "admin_ip_not_allowed"


def test_member_pii_masked_without_permission(client, sup):  # noqa: F811
    uid = _member(client, sup, "hong.gildong@example.com")
    run_sql("update core.users set phone = '+82-10-1234-5678', address_line1 = '서울시 강남구 테헤란로 1', zip_code = '06234' "
            "where id = $1", uid)
    full = client.get(f"/api/v1/admin/users/{uid}", headers=sup).json()
    assert full["email"] == "hong.gildong@example.com" and full["pii_masked"] is False

    # CS 역할에서 개인정보 보기 권한을 빼면 가려서 보인다
    run_sql("delete from core.admin_role_permissions where permission_key = 'member_pii.view' "
            "and role_id = (select id from core.admin_roles where code = 'cs')")
    _, cs = _make_admin(client, sup, "cs@example.com", "cs")
    masked = client.get(f"/api/v1/admin/users/{uid}", headers=cs).json()
    assert masked["pii_masked"] is True
    assert masked["email"] == "ho***@example.com"
    assert masked["phone"] == "+82-10-****-**78"
    assert masked["address_line1"].startswith("서울") and "강남" not in masked["address_line1"]
    page = client.get("/api/v1/admin/users", headers=cs, params={"keyword": "hong"}).json()
    assert page["items"][0]["email"] == "ho***@example.com"

    # 가린 값을 그대로 저장해도 원래 값이 바뀌지 않는다
    res = client.patch(f"/api/v1/admin/users/{uid}/profile", headers=cs,
                       json={"phone": masked["phone"], "zip_code": masked["zip_code"], "first_name": "길동"})
    assert res.status_code == 200, res.text
    row = run_sql("select phone, zip_code, first_name from core.users where id = $1", uid)[0]
    assert row["phone"] == "+82-10-1234-5678" and row["zip_code"] == "06234" and row["first_name"] == "길동"
    assert _user_id("cs@example.com")
