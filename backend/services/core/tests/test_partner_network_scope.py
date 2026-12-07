"""제휴 프로그램(파트너) > 파트너(10power)·파트너(xnsoft) > 네트워크 및 조직도 관리 (제휴사 범위)."""

import pytest

from app.config import settings
from tests.conftest import run_sql
from tests.test_admin_users import _create, admin_headers  # noqa: F401
from tests.test_login import _login, member  # noqa: F401
from tests.test_member_relations import _id

API = "/api/v1/admin/partner-network"
AFF = "/api/v1/admin/affiliate"


def _partner(member_id: str, site: str, email: str, *, withdrawn: bool = False):
    run_sql(
        "insert into core.partner_members (member_id, site, name, email, status, joined_at, partner_updated_at)"
        " values ($1, $2, $1, $3, 'active', now(), now())",
        member_id, site, email,
    )
    col = "withdrawn_partner_member_id" if withdrawn else "partner_member_id"
    run_sql(f"update core.users set {col} = $1 where email = $2", member_id, email)
    if withdrawn:
        run_sql("update core.users set status = 'WITHDRAWN' where email = $1", email)


def _place(upper: str, lower: str):
    run_sql(
        "update core.member_relations set placement_parent_id = (select id from core.users where email = $1)"
        " where member_id = (select id from core.users where email = $2)",
        upper, lower,
    )


@pytest.fixture
def forest(client, admin_headers):  # noqa: F811
    """p1(10power IB) ← g(일반 회원) ← p2(10power IB), p1 ← x1(xnsoft IB), p1 ← w(탈퇴한 10power 회원),
    p1 ← n(10power 회원, IB 아님), p3(10power IB, 따로)."""
    names = ("p1", "g", "p2", "x1", "w", "n", "p3")
    for n in names:
        _create(client, admin_headers, email=f"{n}@example.com", first_name=n.upper())
    _partner("tp_p1", "10power", "p1@example.com")
    _partner("tp_p2", "10power", "p2@example.com")
    _partner("tp_p3", "10power", "p3@example.com")
    _partner("xn_x1", "xnsoft", "x1@example.com")
    _partner("tp_w", "10power", "w@example.com", withdrawn=True)
    _partner("tp_n", "10power", "n@example.com")
    _place("p1@example.com", "g@example.com")
    _place("g@example.com", "p2@example.com")
    _place("p1@example.com", "x1@example.com")
    _place("p1@example.com", "w@example.com")
    _place("p1@example.com", "n@example.com")
    for n, level in (("p1", 20), ("g", 15), ("p2", 18), ("x1", 10), ("p3", 12)):
        res = client.post(f"{AFF}/partners", headers=admin_headers, json={"user_id": str(_id(f"{n}@example.com")), "level": level})
        assert res.status_code == 200, res.text
    return names


def test_network_masks_out_of_scope_members(client, admin_headers, forest):  # noqa: F811
    res = client.get(f"{API}/10power/network", headers=admin_headers, params={"keyword": "tp_p1"})
    assert res.status_code == 200, res.text
    body = res.json()
    root = body["root"]
    assert root["email"] == "p1@example.com" and root["partner_member_id"] == "tp_p1" and root["level"] == 20
    kids = {c["name"]: c for c in root["children"]}
    # 일반 회원 g와 xnsoft 회원 x1은 가린다. g 아래 10power 회원 p2는 계속 보인다.
    masked = [c for c in root["children"] if c["masked"]]
    assert len(masked) == 2 and all(c["user_id"] is None and c["uid"] is None and c["email"] is None for c in masked)
    assert all(c["name"] == "범위 밖 회원" for c in masked)
    under_g = [c for c in masked if c["children"]][0]["children"][0]
    assert under_g["partner_member_id"] == "tp_p2" and under_g["masked"] is False
    # 탈퇴한 10power 회원도 범위 안 (탈퇴 전 Member ID)
    assert kids["W"]["partner_member_id"] == "tp_w"
    assert kids["N"]["is_ib"] is False and kids["N"]["partner_member_id"] == "tp_n"
    assert body["total"] == 4  # p1, p2, w, n


def test_network_out_of_scope_root_is_not_found(client, admin_headers, forest):  # noqa: F811
    assert client.get(f"{API}/10power/network", headers=admin_headers, params={"keyword": "xn_x1"}).status_code == 404
    assert client.get(f"{API}/10power/network", headers=admin_headers, params={"keyword": "g@example.com"}).status_code == 404
    res = client.get(f"{API}/10power/network", headers=admin_headers, params={"user_id": str(_id("x1@example.com"))})
    assert res.status_code == 404
    assert client.get(f"{API}/unknown/network", headers=admin_headers).status_code == 404


def test_default_root(client, admin_headers, forest):  # noqa: F811
    assert client.get(f"{API}/10power/network", headers=admin_headers).json()["root"]["partner_member_id"] == "tp_p1"
    # x1의 Upline p1은 xnsoft 범위 밖 → x1이 xnsoft의 첫 최상위 IB
    xn = client.get(f"{API}/xnsoft/network", headers=admin_headers).json()
    assert xn["root"]["partner_member_id"] == "xn_x1" and xn["total"] == 1


def test_members_search_only_scope_ibs(client, admin_headers, forest):  # noqa: F811
    items = client.get(f"{API}/10power/members", headers=admin_headers).json()["items"]
    assert sorted(i["partner_member_id"] for i in items) == ["tp_p1", "tp_p2", "tp_p3"]
    items = client.get(f"{API}/10power/members", headers=admin_headers, params={"keyword": "tp_p2"}).json()["items"]
    assert [i["partner_member_id"] for i in items] == ["tp_p2"]
    assert client.get(f"{API}/10power/members", headers=admin_headers, params={"keyword": "xn_x1"}).json()["items"] == []
    # 이동 대상 검색(for=member)은 IB가 아닌 제휴 회원도 (IB 먼저). 범위 밖·탈퇴 회원은 빠진다.
    items = client.get(f"{API}/10power/members", headers=admin_headers, params={"for": "member"}).json()["items"]
    assert [i["partner_member_id"] for i in items] == ["tp_p1", "tp_p2", "tp_p3", "tp_n"]
    assert items[-1]["is_ib"] is False and items[-1]["level"] is None


def test_relocate_scope(client, admin_headers, forest):  # noqa: F811
    def move(member, parent, site="10power"):
        return client.post(f"{API}/{site}/relocate", headers=admin_headers, json={
            "member_id": str(_id(f"{member}@example.com")), "new_parent_id": str(_id(f"{parent}@example.com")), "reason": "정리"})

    assert move("x1", "p3").status_code == 404  # 이동 대상이 범위 밖
    assert move("p2", "x1").status_code == 404  # 새 Upline이 범위 밖
    assert move("p2", "g").status_code == 404
    # 일반 제휴 회원도 옮길 수 있다. 새 Upline은 IB여야 한다.
    assert move("p2", "n").status_code == 422
    res = move("n", "p3")
    assert res.status_code == 200, res.text
    # 하위에 범위 밖 회원(g·x1)이 있어도 재배치 허용
    res = move("p1", "p3")
    assert res.status_code == 200, res.text
    assert run_sql("select placement_parent_id from core.member_relations where member_id = $1", _id("p1@example.com"))[0][
        "placement_parent_id"] == _id("p3@example.com")


def test_partner_admin_role_sees_only_its_site(client, admin_headers, forest, monkeypatch):  # noqa: F811
    monkeypatch.setattr(settings, "rbac_mode", "enforce")
    _create(client, admin_headers, email="tp-admin@example.com", role="ADMIN")
    run_sql("insert into core.admin_roles (name) values ('파트너 관리자 (10power)')")
    run_sql(
        "insert into core.admin_role_permissions (role_id, permission_key) select id, k from core.admin_roles,"
        " unnest(array['partner_10power_network.view', 'partner_10power_network.update']) as k"
        " where name = '파트너 관리자 (10power)'"
    )
    run_sql(
        "insert into core.admin_user_roles (user_id, role_id) select u.id, r.id from core.users u, core.admin_roles r"
        " where u.email = 'tp-admin@example.com' and r.name = '파트너 관리자 (10power)'"
    )
    token = _login(client, email="tp-admin@example.com", password="Target123!").json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    res = client.get(f"{API}/10power/network", headers=headers)
    assert res.status_code == 200, res.text
    # 회원 개인정보 권한이 없으면 이메일을 가린다
    assert res.json()["root"]["email"] == "p1***@example.com"
    assert client.get(f"{API}/10power/members", headers=headers).json()["items"][0]["email"].endswith("***@example.com")
    assert client.get(f"{API}/xnsoft/network", headers=headers).status_code == 403
    assert client.get(f"{AFF}/network", headers=headers, params={"keyword": "p1@example.com"}).status_code == 403
    res = client.post(f"{API}/10power/relocate", headers=headers, json={
        "member_id": str(_id("p2@example.com")), "new_parent_id": str(_id("p3@example.com")), "reason": "정리"})
    assert res.status_code == 200, res.text
    res = client.post(f"{API}/xnsoft/relocate", headers=headers, json={
        "member_id": str(_id("x1@example.com")), "new_parent_id": str(_id("x1@example.com")), "reason": "x"})
    assert res.status_code == 403
