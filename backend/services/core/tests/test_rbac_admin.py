"""백오피스 역할별 권한 (RBAC) 2단계: 역할·관리자 계정·감사 로그 API와 권한 상승 방지."""

import pytest

from tests.conftest import run_sql
from tests.test_login import _login, member  # noqa: F401

SUPER_EMAIL = "super@example.com"
PW = "Target123!"


def _role_id(code):
    return str(run_sql("select id from core.admin_roles where code = $1", code)[0]["id"])


def _user_id(email):
    return str(run_sql("select id from core.users where email = $1", email)[0]["id"])


def _headers(client, email, password=PW):
    return {"Authorization": f"Bearer {_login(client, email=email, password=password).json()['access_token']}"}


@pytest.fixture
def sup(client, member):  # noqa: F811
    run_sql("update core.users set role = 'ADMIN', email = $1", SUPER_EMAIL)
    run_sql("insert into core.admin_user_roles (user_id, role_id) select u.id, r.id from core.users u, core.admin_roles r "
            "where u.email = $1 and r.code = 'super_admin'", SUPER_EMAIL)
    from tests.test_login import PASSWORD
    return _headers(client, SUPER_EMAIL, PASSWORD)


def _member(client, sup, email):
    res = client.post("/api/v1/admin/users", headers=sup, json={
        "email": email, "password": PW, "first_name": "M", "grade": "NORMAL", "status": "ACTIVE",
        "kyc_status": "NONE", "role": "USER"})
    assert res.status_code == 200, res.text
    return res.json()["id"]


def _make_admin(client, sup, email, code):
    uid = _member(client, sup, email)
    res = client.post("/api/v1/admin/admins", headers=sup, json={"user_id": uid, "role_id": _role_id(code), "reason": "지정"})
    assert res.status_code == 200, res.text
    return uid, _headers(client, email)


def test_catalog_and_roles(client, sup):
    cat = client.get("/api/v1/admin/permissions", headers=sup).json()
    assert [a["key"] for a in cat["actions"]][:2] == ["view", "create"]
    ib = next(r for r in cat["resources"] if r["key"] == "ib_rate")
    assert ib["section"] == "제휴 프로그램" and {p["action"] for p in ib["permissions"]} == {"view", "update"}
    roles = client.get("/api/v1/admin/roles", headers=sup).json()
    assert roles[0]["code"] == "super_admin" and roles[0]["admin_count"] == 1
    assert {r["name"] for r in roles} >= {"제휴 관리자", "감사(읽기 전용)"}


def test_role_create_copy_save_delete(client, sup):
    res = client.post("/api/v1/admin/roles", headers=sup, json={"name": "정산 보조", "permissions": ["payout.approve"], "reason": "신설"})
    assert res.status_code == 200, res.text
    role = res.json()
    assert role["permissions"] == ["payout.approve", "payout.view"]  # 조회 자동 포함
    dup = client.post("/api/v1/admin/roles", headers=sup, json={"name": "정산 보조", "reason": "r"})
    assert dup.json()["error_code"] == "role_name_exists"

    copy = client.post("/api/v1/admin/roles", headers=sup, json={"name": "CS 복제", "copy_from": _role_id("cs"), "reason": "복제"}).json()
    assert "inquiry.update" in copy["permissions"]

    res = client.put(f"/api/v1/admin/roles/{role['id']}/permissions", headers=sup,
                     json={"permissions": ["payout.view", "revenue.view"], "version": role["version"], "reason": "변경"})
    body = res.json()
    assert body["added"] == ["revenue.view"] and body["removed"] == ["payout.approve"] and body["version"] == 2
    stale = client.put(f"/api/v1/admin/roles/{role['id']}/permissions", headers=sup,
                       json={"permissions": [], "version": 1, "reason": "x"})
    assert stale.status_code == 409 and stale.json()["error_code"] == "role_version_conflict"
    bad = client.put(f"/api/v1/admin/roles/{role['id']}/permissions", headers=sup,
                     json={"permissions": ["nope.view"], "version": 2, "reason": "x"})
    assert bad.json()["error_code"] == "unknown_permission"

    hist = client.get(f"/api/v1/admin/roles/{role['id']}/history", headers=sup).json()
    assert [h["event"] for h in hist["items"]] == ["ROLE_PERMISSIONS", "ROLE_CREATED"]
    assert hist["items"][0]["actor"]["email"] == SUPER_EMAIL and hist["items"][0]["reason"] == "변경"

    res = client.request("DELETE", f"/api/v1/admin/roles/{role['id']}", headers=sup, json={"reason": "정리"})
    assert res.json() == {"ok": True}
    in_use = client.request("DELETE", f"/api/v1/admin/roles/{_role_id('super_admin')}", headers=sup, json={"reason": "x"})
    assert in_use.json()["error_code"] == "system_role_locked"


def test_reason_required(client, sup):
    res = client.post("/api/v1/admin/roles", headers=sup, json={"name": "a", "reason": "   "})
    assert res.json()["error_code"] == "reason_required"


def test_role_in_use_cannot_be_deleted(client, sup):
    _make_admin(client, sup, "cs@example.com", "cs")
    res = client.request("DELETE", f"/api/v1/admin/roles/{_role_id('cs')}", headers=sup, json={"reason": "x"})
    assert res.json()["error_code"] == "role_in_use"


def test_admin_grant_change_revoke(client, sup, sent_emails):
    uid, cs = _make_admin(client, sup, "cs@example.com", "cs")
    admins = client.get("/api/v1/admin/admins", headers=sup).json()
    row = next(a for a in admins if a["email"] == "cs@example.com")
    assert row["role"]["code"] == "cs" and row["last_login_at"]
    assert client.get("/api/v1/admin/me/permissions", headers=cs).json()["role"]["code"] == "cs"

    # 지정·역할 변경 시 그 관리자의 refresh token은 모두 끊긴다
    tokens = run_sql("select count(*) n from core.refresh_tokens where user_id = $1 and revoked_at is null", uid)
    assert tokens[0]["n"] == 1
    res = client.put(f"/api/v1/admin/admins/{uid}/role", headers=sup, json={"role_id": _role_id("finance"), "reason": "부서 이동"})
    assert res.status_code == 200, res.text
    assert run_sql("select count(*) n from core.refresh_tokens where user_id = $1 and revoked_at is null", uid)[0]["n"] == 0

    res = client.post(f"/api/v1/admin/admins/{uid}/revoke", headers=sup, json={"reason": "퇴사"})
    assert res.status_code == 200
    assert run_sql("select role from core.users where id = $1", uid)[0]["role"] == "USER"
    assert not run_sql("select 1 from core.admin_user_roles where user_id = $1", uid)
    hist = client.get(f"/api/v1/admin/admins/{uid}/history", headers=sup).json()
    assert [h["event"] for h in hist["items"]] == ["ADMIN_REVOKED", "ADMIN_ROLE_CHANGED", "ADMIN_GRANTED"]

    cands = client.get("/api/v1/admin/admins/candidates", headers=sup, params={"keyword": "cs@"}).json()
    assert [c["email"] for c in cands] == ["cs@example.com"]


def test_non_super_cannot_manage_rbac_even_in_shadow(client, sup):
    _, cs = _make_admin(client, sup, "cs@example.com", "cs")
    for method, url in [("GET", "/api/v1/admin/roles"), ("GET", "/api/v1/admin/admins"), ("GET", "/api/v1/admin/audit-logs")]:
        res = client.request(method, url, headers=cs)
        assert res.status_code == 403 and res.json()["error_code"] == "permission_denied", url


def test_escalation_rules(client, sup):
    # 역할·관리자 권한은 있지만 슈퍼관리자가 아닌 '인사 담당' 역할
    role = client.post("/api/v1/admin/roles", headers=sup, json={
        "name": "인사 담당", "reason": "r",
        "permissions": ["admin_role.create", "admin_role.update", "admin_account.create", "admin_account.update",
                        "admin_account.execute", "member.view", "inquiry.update"]}).json()
    hr_id = _member(client, sup, "hr@example.com")
    client.post("/api/v1/admin/admins", headers=sup, json={"user_id": hr_id, "role_id": role["id"], "reason": "r"})
    hr = _headers(client, "hr@example.com")

    # 내가 가진 권한 밖은 줄 수 없다
    res = client.post("/api/v1/admin/roles", headers=hr, json={"name": "a", "permissions": ["wallet_tx.approve"], "reason": "r"})
    assert res.json()["error_code"] == "cannot_grant_beyond_own"
    ok = client.post("/api/v1/admin/roles", headers=hr, json={"name": "문의 담당", "permissions": ["inquiry.update"], "reason": "r"})
    assert ok.status_code == 200
    # 내가 속한 역할은 못 바꾼다
    res = client.put(f"/api/v1/admin/roles/{role['id']}/permissions", headers=hr,
                     json={"permissions": [], "version": role["version"], "reason": "r"})
    assert res.json()["error_code"] == "cannot_edit_own_role"
    # 슈퍼관리자 역할·나보다 큰 역할은 줄 수 없다
    target = _member(client, sup, "t@example.com")
    for code in ("super_admin", "finance"):
        res = client.post("/api/v1/admin/admins", headers=hr, json={"user_id": target, "role_id": _role_id(code), "reason": "r"})
        assert res.json()["error_code"] == "cannot_grant_beyond_own", code
    res = client.post("/api/v1/admin/admins", headers=hr, json={"user_id": target, "role_id": ok.json()["id"], "reason": "r"})
    assert res.status_code == 200
    # 나 자신, 슈퍼관리자는 건드릴 수 없다
    assert client.post(f"/api/v1/admin/admins/{hr_id}/revoke", headers=hr, json={"reason": "r"}).json()["error_code"] == "cannot_manage_self"
    super_id = _user_id(SUPER_EMAIL)
    for url in (f"/api/v1/admin/admins/{super_id}/revoke", f"/api/v1/admin/admins/{super_id}/reset-2fa"):
        assert client.post(url, headers=hr, json={"reason": "r"}).json()["error_code"] == "cannot_manage_higher_admin"
    # 회원 수정 화면으로도 우회할 수 없다
    res = client.patch(f"/api/v1/admin/users/{target}/profile", headers=hr, json={"role": "USER"})
    assert res.json()["error_code"] == "super_admin_required"
    res = client.patch(f"/api/v1/admin/users/{super_id}/profile", headers=hr, json={"first_name": "x"})
    assert res.json()["error_code"] == "cannot_manage_higher_admin"
    res = client.post(f"/api/v1/admin/users/{target}/reset-password", headers=hr, json={"new_password": "Newpass123!"})
    assert res.json()["error_code"] == "super_admin_required"
    res = client.post("/api/v1/admin/users", headers=hr, json={
        "email": "n@example.com", "password": PW, "grade": "NORMAL", "status": "ACTIVE", "kyc_status": "NONE", "role": "ADMIN"})
    assert res.json()["error_code"] == "super_admin_required"


def test_last_super_admin_is_kept(client, sup):
    uid, s2 = _make_admin(client, sup, "s2@example.com", "super_admin")
    me = _user_id(SUPER_EMAIL)
    assert client.post(f"/api/v1/admin/admins/{me}/revoke", headers=s2, json={"reason": "r"}).status_code == 200
    # 이제 s2가 마지막 슈퍼관리자다. 본인은 스스로 해제할 수 없다.
    res = client.post(f"/api/v1/admin/admins/{uid}/revoke", headers=s2, json={"reason": "r"})
    assert res.json()["error_code"] == "cannot_manage_self"
    # 마지막 슈퍼관리자를 없애는 변경은 서비스에서도 막는다 (다른 경로로 들어와도)
    import asyncio

    from app import db
    from app.services import admin_access, rbac

    async def _check():
        db.get_engine()
        async with db._sessionmaker() as session:
            grant = await rbac.load_grant(session, uid)
            try:
                await admin_access.ensure_not_last_super(session, grant, uid)
            finally:
                await db.dispose_engine()

    with pytest.raises(Exception, match="마지막 슈퍼관리자"):
        asyncio.run(_check())


def test_reset_2fa_and_logout(client, sup):
    uid, _ = _make_admin(client, sup, "cs@example.com", "cs")
    run_sql("update core.users set is_2fa_enabled = true, totp_secret_encrypted = 'x' where id = $1", uid)
    assert client.post(f"/api/v1/admin/admins/{uid}/reset-2fa", headers=sup, json={"reason": "폰 분실"}).status_code == 200
    row = run_sql("select is_2fa_enabled, totp_secret_encrypted from core.users where id = $1", uid)[0]
    assert row["is_2fa_enabled"] is False and row["totp_secret_encrypted"] is None
    _headers(client, "cs@example.com")
    assert client.post(f"/api/v1/admin/admins/{uid}/logout", headers=sup, json={"reason": "의심 접속"}).status_code == 200
    assert run_sql("select count(*) n from core.refresh_tokens where user_id = $1 and revoked_at is null", uid)[0]["n"] == 0


def test_member_edit_demote_admin_by_super(client, sup):
    uid, _ = _make_admin(client, sup, "cs@example.com", "cs")
    res = client.patch(f"/api/v1/admin/users/{uid}/profile", headers=sup, json={"role": "USER"})
    assert res.status_code == 200, res.text
    assert not run_sql("select 1 from core.admin_user_roles where user_id = $1", uid)


def test_audit_logs_api_and_archive(client, sup):
    client.post("/api/v1/admin/roles", headers=sup, json={"name": "감사 테스트", "reason": "r"})
    body = client.get("/api/v1/admin/audit-logs", headers=sup, params={"permission": "admin_role"}).json()
    assert body["total"] == 1
    item = body["items"][0]
    assert item["permission_key"] == "admin_role.create" and item["actor"]["email"] == SUPER_EMAIL
    assert item["role_name"] == "슈퍼관리자"

    import asyncio

    from app import db
    from app.services import admin_access

    run_sql("alter table core.admin_audit_logs disable trigger admin_audit_logs_append_only")
    run_sql("update core.admin_audit_logs set created_at = now() - interval '4 months'")
    run_sql("alter table core.admin_audit_logs enable trigger admin_audit_logs_append_only")

    async def _archive():
        db.get_engine()
        result = await admin_access.run_archive(db._sessionmaker)
        await db.dispose_engine()
        return result

    assert asyncio.run(_archive()) == {"moved": 1}
    assert client.get("/api/v1/admin/audit-logs", headers=sup, params={"permission": "admin_role"}).json()["total"] == 0
    archived = client.get("/api/v1/admin/audit-logs", headers=sup, params={"archived": "true"}).json()
    assert archived["items"][0]["permission_key"] == "admin_role.create"
    with pytest.raises(Exception, match="append-only"):
        run_sql("delete from core.admin_audit_logs_archive")
