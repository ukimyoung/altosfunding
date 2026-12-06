"""백오피스 회원 상세 '보안' > 정보수정: KYC·이메일 인증·2단계 인증 관리자 변경."""

from tests.conftest import run_sql
from tests.test_admin_users import _create, admin_headers  # noqa: F401
from tests.test_login import PASSWORD, _login, member  # noqa: F401


def _patch(client, headers, user_id, **body):
    return client.patch(f"/api/v1/admin/users/{user_id}/security", headers=headers, json=body)


def test_kyc_change_records_history_and_mails(client, admin_headers, sent_emails):  # noqa: F811
    target = _create(client, admin_headers)
    uid = target["id"]

    # 사유는 필수
    assert _patch(client, admin_headers, uid, kyc_status="APPROVED").status_code == 422
    assert _patch(client, admin_headers, uid, kyc_status="APPROVED", reason=" ").json()["error_code"] == "reason_required"
    # 반려는 반려 사유가 있어야 한다
    res = _patch(client, admin_headers, uid, kyc_status="REJECTED", reason="서류 불일치")
    assert res.json()["error_code"] == "kyc_reject_reason_required"

    res = _patch(client, admin_headers, uid, kyc_status="REJECTED", kyc_reject_reason="사진 흐림", reason="서류 불일치")
    assert res.status_code == 200, res.text
    assert res.json()["kyc_status"] == "REJECTED" and res.json()["kyc_reject_reason"] == "사진 흐림"

    res = _patch(client, admin_headers, uid, kyc_status="APPROVED", reason="직접 확인")
    assert res.json()["kyc_status"] == "APPROVED" and res.json()["kyc_reject_reason"] is None

    # 같은 값이면 바뀐 것 없음
    assert _patch(client, admin_headers, uid, kyc_status="APPROVED", reason="x").json()["error_code"] == "nothing_changed"

    hist = client.get(f"/api/v1/admin/users/{uid}/security-history", headers=admin_headers).json()
    assert hist["total"] == 2
    assert [(h["item"], h["from_value"], h["to_value"], h["reason"]) for h in hist["items"]] == [
        ("KYC", "REJECTED", "APPROVED", "직접 확인"),
        ("KYC", "NONE", "REJECTED", "서류 불일치"),
    ]
    assert hist["items"][0]["changed_by_email"] == "admin@example.com"
    # 반려·승인 안내 메일 (기존 KYC 메일과 같음)
    assert [m["purpose"] for m in sent_emails if m["purpose"].startswith("kyc_")] == ["kyc_rejected", "kyc_approved"]


def test_email_verify_only_forward(client, admin_headers):  # noqa: F811
    target = _create(client, admin_headers)
    uid = target["id"]
    run_sql("update core.users set email_verified_at = null where id = $1::uuid", uid)
    assert _login(client, email="target@example.com", password="Target123!").json()["error_code"] == "email_not_verified"

    res = _patch(client, admin_headers, uid, email_verified=True, reason="본인 확인 완료")
    assert res.status_code == 200, res.text
    assert res.json()["email_verified"] is True and res.json()["email_verified_at"]
    assert _login(client, email="target@example.com", password="Target123!").status_code == 200

    res = _patch(client, admin_headers, uid, email_verified=False, reason="되돌리기")
    assert res.json()["error_code"] == "email_unverify_not_allowed"


def test_disable_2fa(client, admin_headers):  # noqa: F811
    target = _create(client, admin_headers)
    uid = target["id"]
    run_sql(
        "update core.users set is_2fa_enabled = true, totp_secret_encrypted = 'x', two_factor_failed_count = 3 where id = $1::uuid",
        uid,
    )
    run_sql("insert into core.user_backup_codes (user_id, code_hash) values ($1::uuid, 'h')", uid)
    login = _login(client, email="target@example.com", password="Target123!").json()
    assert login.get("requires_2fa") is True

    res = _patch(client, admin_headers, uid, disable_2fa=True, reason="휴대폰 분실")
    assert res.status_code == 200, res.text
    assert res.json()["is_2fa_enabled"] is False
    row = run_sql("select totp_secret_encrypted, two_factor_failed_count from core.users where id = $1::uuid", uid)[0]
    assert row["totp_secret_encrypted"] is None and row["two_factor_failed_count"] == 0
    assert run_sql("select count(*) as n from core.user_backup_codes where user_id = $1::uuid", uid)[0]["n"] == 0
    assert "access_token" in _login(client, email="target@example.com", password="Target123!").json()

    # 이미 꺼져 있으면 바뀐 것 없음
    assert _patch(client, admin_headers, uid, disable_2fa=True, reason="x").json()["error_code"] == "nothing_changed"


def test_admin_target_2fa_goes_to_admin_screen(client, admin_headers):  # noqa: F811
    admin_id = run_sql("select id::text as id from core.users where email = 'admin@example.com'")[0]["id"]
    other = _create(client, admin_headers, email="other@example.com")
    run_sql("update core.users set role = 'ADMIN', is_2fa_enabled = true where id = $1::uuid", other["id"])
    run_sql("insert into core.admin_user_roles (user_id, role_id) select $1::uuid, id from core.admin_roles where code = 'cs'", other["id"])
    res = _patch(client, admin_headers, other["id"], disable_2fa=True, reason="x")
    assert res.json()["error_code"] == "use_admin_2fa_reset"
    assert admin_id
