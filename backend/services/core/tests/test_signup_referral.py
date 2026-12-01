"""가입 추천 코드 필수 검사 (이메일 가입·코드 확인 API·관리자 회원 추가)."""

import pytest

from app.api.v1 import auth as auth_api
from app.config import settings
from tests.conftest import run_sql
from tests.test_login import _login
from tests.test_signup import EMAIL, _payload, _send, _verify

SPONSOR = "sponsor@example.com"


@pytest.fixture
def sponsor_code(client, sent_emails):
    """추천 코드 필수 검사를 끈 채로 첫 회원(회사 계정 역할)을 만든다."""
    assert _send(client, SPONSOR).status_code == 201
    assert _verify(client, sent_emails[-1]["code"], SPONSOR).status_code == 200
    res = client.post("/api/v1/auth/register", json=_payload(email=SPONSOR))
    assert res.status_code == 201, res.text
    return res.json()["referral_code"]


@pytest.fixture
def required(monkeypatch, sponsor_code):
    monkeypatch.setattr(settings, "signup_referral_required", True)
    auth_api._referral_checks.clear()
    return sponsor_code


def _sponsor_email(email):
    rows = run_sql(
        "select s.email from core.users u join core.member_relations r on r.member_id = u.id"
        " left join core.users s on s.id = r.sponsor_id where u.email = $1",
        email,
    )
    return rows[0]["email"] if rows else None


def _send_with(client, code, email=EMAIL):
    return client.post(
        "/api/v1/auth/email/send-verification",
        json={"email": email, "purpose": "SIGNUP", "recaptcha_token": "t", "referral_code": code},
    )


def test_check_referral_code(client, required):
    res = client.get(f"/api/v1/auth/referral-codes/{required.lower()}")
    assert res.status_code == 200
    assert res.json() == {"valid": True}  # 추천인 정보는 주지 않는다

    res = client.get("/api/v1/auth/referral-codes/NOSUCH99")
    assert (res.status_code, res.json()["error_code"]) == (404, "invalid_referrer_code")

    for status in ("BANNED", "INACTIVE", "WITHDRAWN"):
        run_sql("update core.users set status = $1 where email = $2", status, SPONSOR)
        assert client.get(f"/api/v1/auth/referral-codes/{required}").status_code == 404


def test_check_referral_code_rate_limit(client, required):
    for _ in range(auth_api.REFERRAL_CHECK_LIMIT_PER_MINUTE):
        client.get("/api/v1/auth/referral-codes/NOSUCH99")
    res = client.get(f"/api/v1/auth/referral-codes/{required}")
    assert (res.status_code, res.json()["error_code"]) == (429, "rate_limit_exceeded")


def test_send_verification_requires_valid_code(client, sent_emails, required):
    before = len(sent_emails)
    res = _send_with(client, "")
    assert (res.status_code, res.json()["error_code"]) == (400, "referral_code_required")
    res = _send_with(client, "NOSUCH99")
    assert (res.status_code, res.json()["error_code"]) == (400, "invalid_referrer_code")
    assert len(sent_emails) == before  # 인증 메일을 보내지 않았다

    assert _send_with(client, required).status_code == 201


def test_register_requires_valid_code(client, sent_emails, required):
    assert _send_with(client, required).status_code == 201
    assert _verify(client, sent_emails[-1]["code"]).status_code == 200

    res = client.post("/api/v1/auth/register", json=_payload(referral_code=""))
    assert (res.status_code, res.json()["error_code"]) == (400, "referral_code_required")
    res = client.post("/api/v1/auth/register", json=_payload(referral_code="NOSUCH99"))
    assert (res.status_code, res.json()["error_code"]) == (400, "invalid_referrer_code")

    res = client.post("/api/v1/auth/register", json=_payload(referral_code=f" {required.lower()} "))
    assert res.status_code == 201, res.text
    assert res.json()["referrer_code"] == required
    assert _sponsor_email(EMAIL.lower()) == SPONSOR


def test_admin_create_user_with_optional_referrer_code(client, required):
    run_sql("update core.users set role = 'ADMIN' where email = $1", SPONSOR)
    token = _login(client, email=SPONSOR).json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    body = {"email": "a@example.com", "password": "Target123!", "first_name": "A"}

    # 추천 코드 없이도 만들 수 있다.
    res = client.post("/api/v1/admin/users", headers=headers, json=body)
    assert res.status_code == 200, res.text
    assert _sponsor_email("a@example.com") is None

    res = client.post("/api/v1/admin/users", headers=headers, json={**body, "email": "b@example.com", "referrer_code": "NOSUCH99"})
    assert (res.status_code, res.json()["error_code"]) == (400, "invalid_referrer_code")
    assert run_sql("select count(*) n from core.users where email = 'b@example.com'")[0]["n"] == 0

    res = client.post("/api/v1/admin/users", headers=headers, json={**body, "email": "b@example.com", "referrer_code": required})
    assert res.status_code == 200, res.text
    assert res.json()["referrer_code"] == required
    assert _sponsor_email("b@example.com") == SPONSOR
