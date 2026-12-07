"""제휴 프로그램(파트너) > 파트너(10power)·파트너(xnsoft) > IB 파트너 관리 (제휴사 범위)."""

from app.config import settings
from tests.conftest import run_sql
from tests.test_admin_users import _create, admin_headers  # noqa: F401
from tests.test_login import _login, member  # noqa: F401
from tests.test_member_relations import _id
from tests.test_partner_network_scope import forest  # noqa: F401

API = "/api/v1/admin/partner-ib"
AFF = "/api/v1/admin/affiliate"


def test_list_only_site_ibs_with_member_id(client, admin_headers, forest):  # noqa: F811
    res = client.get(f"{API}/10power/partners", headers=admin_headers)
    assert res.status_code == 200, res.text
    body = res.json()
    # 10power IB: p1, p2, p3 (일반 회원 IB g·xnsoft IB x1은 빠짐)
    by_mid = {i["partner_member_id"]: i for i in body["items"]}
    assert set(by_mid) == {"tp_p1", "tp_p2", "tp_p3"}
    assert body["total"] == 3 and body["summary"]["total"] == 3 and body["summary"]["active"] == 3
    p2 = by_mid["tp_p2"]
    assert p2["email"] is None and "phone" not in p2
    # p2의 Upline은 일반 회원 g → 가림
    assert p2["upline"]["masked"] is True and p2["upline"]["user_id"] is None and p2["upline"]["name"] == "범위 밖 회원"
    p1 = by_mid["tp_p1"]
    # p1 아래 하위 IB g·x1은 범위 밖 → 가림, 숫자는 그대로
    assert p1["downline_ib_count"] == 2 and all(d["masked"] for d in p1["downline_ibs"])
    assert p1["downline_count"] >= 5

    res = client.get(f"{API}/xnsoft/partners", headers=admin_headers).json()
    assert [i["partner_member_id"] for i in res["items"]] == ["xn_x1"]
    assert res["items"][0]["upline"]["masked"] is True


def test_list_search_within_site(client, admin_headers, forest):  # noqa: F811
    def mids(keyword):
        res = client.get(f"{API}/10power/partners", headers=admin_headers, params={"keyword": keyword})
        assert res.status_code == 200, res.text
        return {i["partner_member_id"] for i in res.json()["items"]}

    assert mids("tp_p2") == {"tp_p2"}
    assert mids("P3") == {"tp_p3"}
    assert mids("p1@example.com") == {"tp_p1"}
    assert mids("xn_x1") == set()
    assert mids("g@example.com") == set()
    # 범위 밖 Upline(g)의 UID로는 찾을 수 없다
    g_uid = run_sql("select uid from core.users where email = 'g@example.com'")[0]["uid"]
    assert mids(g_uid) == set()


def test_detail_and_update_scope(client, admin_headers, forest):  # noqa: F811
    p2, x1 = _id("p2@example.com"), _id("x1@example.com")
    res = client.get(f"{API}/10power/partners/{p2}", headers=admin_headers)
    assert res.status_code == 200, res.text
    assert res.json()["partner_member_id"] == "tp_p2" and res.json()["history"]
    assert client.get(f"{API}/10power/partners/{x1}", headers=admin_headers).status_code == 404
    res = client.patch(f"{API}/10power/partners/{p2}", headers=admin_headers, json={"level": 5, "reason": "조정"})
    assert res.status_code == 200 and res.json()["level"] == 5
    assert client.patch(f"{API}/10power/partners/{x1}", headers=admin_headers, json={"level": 5}).status_code == 404


def test_candidates_and_add_scope(client, admin_headers, forest):  # noqa: F811
    res = client.get(f"{API}/10power/partners/candidates", headers=admin_headers, params={"keyword": "example.com"})
    assert res.status_code == 200, res.text
    items = {i["partner_member_id"]: i for i in res.json()["items"]}
    # 10power 회원만, 탈퇴(w) 제외
    assert set(items) == {"tp_p1", "tp_p2", "tp_p3", "tp_n"}
    assert items["tp_n"]["is_ib"] is False and items["tp_n"]["email"] is None
    assert items["tp_n"]["upline"]["partner_member_id"] == "tp_p1"
    assert items["tp_p2"]["upline"]["masked"] is True
    res = client.get(f"{API}/10power/partners/candidates", headers=admin_headers, params={"keyword": "tp_n"})
    assert [i["partner_member_id"] for i in res.json()["items"]] == ["tp_n"]

    n, x1 = _id("n@example.com"), _id("x1@example.com")
    res = client.post(f"{API}/10power/partners", headers=admin_headers, json={"user_id": str(n), "level": 3})
    assert res.status_code == 200, res.text
    assert res.json()["partner_member_id"] == "tp_n" and res.json()["level"] == 3
    res = client.post(f"{API}/10power/partners", headers=admin_headers, json={"user_id": str(_id("g@example.com")), "level": 3})
    assert res.status_code == 404
    res = client.post(f"{API}/10power/partners", headers=admin_headers, json={"user_id": str(_id("w@example.com")), "level": 3})
    assert res.status_code == 404
    assert client.post(f"{API}/xnsoft/partners", headers=admin_headers, json={"user_id": str(x1), "level": 3}).status_code == 409
    assert client.get(f"{API}/other/partners", headers=admin_headers).status_code == 404


def test_partner_admin_role_ib_menu(client, admin_headers, forest, monkeypatch):  # noqa: F811
    monkeypatch.setattr(settings, "rbac_mode", "enforce")
    _create(client, admin_headers, email="xn-admin@example.com", role="ADMIN")
    run_sql(
        "insert into core.admin_user_roles (user_id, role_id) select u.id, r.id from core.users u, core.admin_roles r"
        " where u.email = 'xn-admin@example.com' and r.code = 'partner_xnsoft'"
    )
    token = _login(client, email="xn-admin@example.com", password="Target123!").json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    assert client.get(f"{API}/xnsoft/partners", headers=headers).status_code == 200
    assert client.get(f"{API}/xnsoft/partners/candidates", headers=headers, params={"keyword": "x"}).status_code == 200
    assert client.get(f"{API}/10power/partners", headers=headers).status_code == 403
    assert client.get(f"{AFF}/partners", headers=headers).status_code == 403
