"""백오피스 역할별 권한 (RBAC) 1단계: 권한 키·검사·감사 로그."""

import re
from pathlib import Path

import pytest
from fastapi.routing import APIRoute

from app.config import settings
from app.permissions import ALL_PERMISSIONS, RESOURCE_BY_KEY, split
from tests.conftest import MIGRATIONS_DIR, run_sql
from tests.test_login import _login, member  # noqa: F401

ADMIN_EMAIL = "admin@example.com"

# 권한 키 없이 '관리자인지'만 보는 API (모든 관리자가 써야 하는 것)
ADMIN_ONLY_ROUTES = {("GET", "/api/v1/admin/me/permissions"), ("POST", "/api/v1/admin/me/reauth")}


def _dependency_calls(dependant):
    for dep in dependant.dependencies:
        yield dep.call
        yield from _dependency_calls(dep)


def _admin_routes():
    from app.main import app

    for route in app.routes:
        if not isinstance(route, APIRoute):
            continue
        calls = list(_dependency_calls(route.dependant))
        perm_calls = [c for c in calls if hasattr(c, "permission")]
        is_admin = "/admin" in route.path or any(getattr(c, "__name__", "") == "require_admin" for c in calls)
        if is_admin or perm_calls:
            for method in route.methods:
                yield method, route.path, perm_calls, calls


def test_every_admin_route_has_one_permission():
    """새 관리자 API에 권한 키를 빠뜨리면 여기서 실패한다."""
    missing, invalid, count = [], [], 0
    for method, path, perm_calls, calls in _admin_routes():
        if (method, path) in ADMIN_ONLY_ROUTES:
            assert any(getattr(c, "__name__", "") == "require_admin" for c in calls)
            continue
        if "/internal/" in path:
            continue
        count += 1
        if len(perm_calls) != 1:
            missing.append(f"{method} {path}")
            continue
        perms = perm_calls[0].permission
        for key in perms if isinstance(perms, tuple) else (perms,):
            if key.value not in ALL_PERMISSIONS:
                invalid.append(f"{method} {path}: {key}")
    assert not missing, f"권한 키가 없는 관리자 API: {missing}"
    assert not invalid, invalid
    assert count >= 187


def test_permission_keys_have_a_resource():
    for key in ALL_PERMISSIONS:
        resource, action = split(key)
        assert resource in RESOURCE_BY_KEY, key
        assert action in ("view", "create", "update", "delete", "approve", "execute", "export"), key


NAVIGATION_TS = Path(__file__).resolve().parents[4] / "frontend/backoffice/src/app/config/navigation.ts"


@pytest.mark.skipif(not NAVIGATION_TS.exists(), reason="백오피스 소스가 없음")
def test_backoffice_page_permissions_match_resources():
    """백오피스 메뉴 → 권한 표(PAGE_PERMISSION)가 RESOURCES.menu_ids와 같아야 메뉴 숨김과 서버 검사가 맞는다."""
    text = NAVIGATION_TS.read_text(encoding="utf-8")
    block = text.split("export const PAGE_PERMISSION", 1)[1].split("};", 1)[0]
    pages = dict(re.findall(r"'([a-z0-9-]+)':\s*'([a-z0-9_]+\.view)'", block))
    expected = {menu: f"{r.key}.view" for r in RESOURCE_BY_KEY.values() for menu in r.menu_ids}
    assert pages == expected


def test_migration_permissions_match_code(db):
    rows = run_sql("select key from core.admin_permissions")
    assert {r["key"] for r in rows} == set(ALL_PERMISSIONS)


def test_default_roles(db):
    rows = run_sql("select code, name, is_system from core.admin_roles order by code")
    codes = {r["code"]: r for r in rows}
    assert set(codes) == {
        "super_admin", "operations", "finance", "risk", "cs", "marketing", "affiliate", "auditor",
        "partner_10power", "partner_xnsoft",
    }
    assert codes["partner_10power"]["name"] == "파트너 관리자 (10power)"
    for site in ("10power", "xnsoft"):
        keys = {r["permission_key"] for r in run_sql(
            "select permission_key from core.admin_role_permissions p join core.admin_roles r on r.id = p.role_id "
            "where r.code = $1", f"partner_{site}")}
        assert keys == {
            f"partner_{site}_network.view", f"partner_{site}_network.update",
            f"partner_{site}_ib.view", f"partner_{site}_ib.create", f"partner_{site}_ib.update",
        }
    assert codes["super_admin"]["is_system"] is True
    assert codes["affiliate"]["name"] == "제휴 관리자"
    keys = {r["permission_key"] for r in run_sql(
        "select permission_key from core.admin_role_permissions p join core.admin_roles r on r.id = p.role_id "
        "where r.code = 'affiliate'")}
    assert {"ib_partner.create", "ib_network.update", "ib_rate.update", "partner_member.execute"} <= keys
    assert not keys & {"wallet_tx.approve", "payout.approve", "member.execute", "admin_role.update"}
    auditor = {r["permission_key"] for r in run_sql(
        "select permission_key from core.admin_role_permissions p join core.admin_roles r on r.id = p.role_id "
        "where r.code = 'auditor'")}
    assert all(k.endswith(".view") for k in auditor) and "audit_log.view" in auditor


def _admin(client, role_code: str | None):
    run_sql("update core.users set role = 'ADMIN', email = $1", ADMIN_EMAIL)
    if role_code:
        run_sql(
            "insert into core.admin_user_roles (user_id, role_id) "
            "select u.id, r.id from core.users u, core.admin_roles r where u.email = $1 and r.code = $2",
            ADMIN_EMAIL, role_code,
        )
    token = _login(client, email=ADMIN_EMAIL).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def enforce(monkeypatch):
    monkeypatch.setattr(settings, "rbac_mode", "enforce")


def _audit():
    return run_sql("select * from core.admin_audit_logs order by id")


def test_migration_moves_existing_admins_to_super_admin(client, member):  # noqa: F811
    run_sql("update core.users set role = 'ADMIN'")
    sql = next(MIGRATIONS_DIR.glob("*_core_admin_rbac.sql")).read_text(encoding="utf-8")
    run_sql(sql[sql.rindex("insert into core.admin_user_roles"):])
    rows = run_sql("select r.code from core.admin_user_roles ur join core.admin_roles r on r.id = ur.role_id")
    assert [r["code"] for r in rows] == ["super_admin"]


def test_me_permissions(client, member):  # noqa: F811
    headers = _admin(client, "super_admin")
    body = client.get("/api/v1/admin/me/permissions", headers=headers).json()
    assert body["is_super"] is True and body["role"]["code"] == "super_admin"
    assert set(body["permissions"]) == set(ALL_PERMISSIONS)
    assert body["mode"] == "shadow"


def test_me_permissions_role_and_no_role(client, member):  # noqa: F811
    headers = _admin(client, "cs")
    body = client.get("/api/v1/admin/me/permissions", headers=headers).json()
    assert body["role"]["name"] == "CS 담당" and body["is_super"] is False
    assert "member.view" in body["permissions"] and "wallet_tx.approve" not in body["permissions"]

    run_sql("delete from core.admin_user_roles")
    body = client.get("/api/v1/admin/me/permissions", headers=headers).json()
    assert body["role"] is None and body["permissions"] == []


def test_non_admin_is_still_forbidden(client, member):  # noqa: F811
    token = _login(client).json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    assert client.get("/api/v1/admin/users", headers=headers).json()["error_code"] == "forbidden"
    assert client.get("/api/v1/admin/me/permissions", headers=headers).status_code == 403
    [row] = _audit()
    assert row["result"] == "DENIED" and row["permission_key"] == "member.view"


def test_shadow_mode_allows_but_records(client, member):  # noqa: F811
    headers = _admin(client, "cs")
    res = client.post("/api/v1/admin/announcements/categories", headers=headers, json={"name": "새 분류"})
    assert res.status_code < 400, res.text  # cs 역할은 notice.create가 있다
    res = client.get("/api/v1/admin/system/worker", headers=headers)
    assert res.status_code == 200  # 권한 없지만 shadow라 통과
    rows = _audit()
    assert [(r["permission_key"], r["result"], r["method"]) for r in rows] == [
        ("notice.create", "ALLOWED", "POST"),
        ("system.view", "WOULD_DENY", "GET"),
    ]
    assert rows[0]["path"] == "/api/v1/admin/announcements/categories"
    assert rows[1]["mode"] == "shadow"


def test_enforce_mode_blocks(client, member, enforce):  # noqa: F811
    headers = _admin(client, "cs")
    assert client.get("/api/v1/admin/users", headers=headers).status_code == 200
    res = client.post("/api/v1/admin/wallets/deposits/1/approve", headers=headers, json={})
    assert res.status_code == 403
    assert res.json()["error_code"] == "permission_denied"
    assert res.json()["data"]["permission"] == "wallet_tx.approve"
    # 데모 설정은 데모 계정 관리 권한, 다른 scope는 시스템 설정 권한
    assert client.get("/api/v1/admin/platform-config/DEMO", headers=headers).status_code == 403
    [*_, denied, demo] = _audit()
    assert (denied["result"], denied["status_code"], denied["target_type"], denied["target_id"]) == (
        "DENIED", 403, "request", "1")
    assert demo["permission_key"] == "demo_option.view"


def test_enforce_mode_super_admin_and_platform_config(client, member, enforce):  # noqa: F811
    headers = _admin(client, "operations")
    assert client.get("/api/v1/admin/platform-config/DEMO", headers=headers).status_code == 200
    body = {"value": "x", "value_type": "string"}
    res = client.put("/api/v1/admin/platform-config/REWARD/memo", headers=headers, json=body)
    assert res.status_code == 403 and res.json()["data"]["permission"] == "system.update"

    run_sql("update core.admin_user_roles set role_id = (select id from core.admin_roles where code = 'super_admin')")
    res = client.put("/api/v1/admin/platform-config/REWARD/memo", headers=headers, json=body)
    assert res.status_code != 403, res.text
    assert client.get("/api/v1/admin/system/worker", headers=headers).status_code == 200


def test_inactive_role_has_no_permissions(client, member, enforce):  # noqa: F811
    headers = _admin(client, "finance")
    run_sql("update core.admin_roles set is_active = false where code = 'finance'")
    try:
        assert client.get("/api/v1/admin/payouts", headers=headers).status_code == 403
    finally:
        run_sql("update core.admin_roles set is_active = true where code = 'finance'")


def test_member_detail_read_is_audited(client, member):  # noqa: F811
    headers = _admin(client, "super_admin")
    user_id = run_sql("select id from core.users where email = $1", ADMIN_EMAIL)[0]["id"]
    client.get("/api/v1/admin/users", headers=headers, params={"keyword": "x"})
    client.get(f"/api/v1/admin/users/{user_id}", headers=headers)
    [row] = _audit()  # 목록 조회는 남기지 않고 상세만
    assert (row["permission_key"], row["target_type"], row["target_id"]) == ("member.view", "user", str(user_id))


def test_audit_logs_are_append_only(client, member):  # noqa: F811
    headers = _admin(client, None)
    client.get("/api/v1/admin/users", headers=headers)
    [row] = _audit()
    assert row["result"] == "WOULD_DENY" and row["role_id"] is None
    with pytest.raises(Exception, match="append-only"):
        run_sql("update core.admin_audit_logs set result = 'ALLOWED'")
    with pytest.raises(Exception, match="append-only"):
        run_sql("delete from core.admin_audit_logs")


def test_rbac_mode_defaults_to_enforce():
    """5단계(2026-12-06)부터 기본은 enforce. 테스트 환경만 conftest에서 shadow로 둔다."""
    from app.config import Settings

    assert Settings.model_fields["rbac_mode"].default == "enforce"
