"""백오피스 '운영 관리 > 암호화폐 입출금 설정': 네트워크별 입금 주소·출금 수수료 (2026-12-08)."""

import pytest

from app.config import settings
from tests.conftest import run_sql
from tests.test_admin_users import admin_headers  # noqa: F401
from tests.test_login import PASSWORD, member  # noqa: F401
from tests.test_rbac_admin import _make_admin, sup  # noqa: F401
from tests.test_wallets import _deposit, trader  # noqa: F401

URL = "/api/v1/admin/crypto-settings/networks"
TRC = "TP5BKnip48zb4ohUFkQC3HdbMMFAS2D8Ge"
NEW_TRC = "TQmZ7rK2pVx9nL4sJ8dH3cF6wY1aB5uN1Q"


def _nets(client, headers):
    return client.get(URL, headers=headers).json()


def _with(nets, name, **changes):
    return [{**n, **changes} if n["name"] == name else n for n in nets]


def test_fee_change_needs_no_reason_and_is_logged(client, admin_headers):  # noqa: F811
    nets = _nets(client, admin_headers)
    res = client.put(URL, headers=admin_headers, json={"networks": _with(nets, "ETH", fee=3.5)})
    assert res.status_code == 200, res.text
    assert next(n for n in res.json() if n["name"] == "ETH")["fee"] == 3.5

    # 아무것도 안 바뀌면 이력을 남기지 않는다
    client.put(URL, headers=admin_headers, json={"networks": res.json()})
    hist = client.get(f"{URL}/history", headers=admin_headers).json()
    assert hist["total"] == 1
    assert hist["items"][0]["changes"] == [{"network": "ETH", "field": "FEE", "old": 5.0, "new": 3.5}]
    assert hist["items"][0]["reason"] is None


def test_address_change_requires_reason_and_valid_format(client, admin_headers):  # noqa: F811
    nets = _nets(client, admin_headers)
    bad = client.put(URL, headers=admin_headers, json={"networks": _with(nets, "TRC20", deposit_address="0x1234"), "reason": "x"})
    assert bad.status_code == 422 and bad.json()["error_code"] == "invalid_deposit_address"
    no_reason = client.put(URL, headers=admin_headers, json={"networks": _with(nets, "TRC20", deposit_address=NEW_TRC)})
    assert no_reason.json()["error_code"] == "reason_required"
    ok = client.put(
        URL, headers=admin_headers,
        json={"networks": _with(nets, "TRC20", deposit_address=f"  {NEW_TRC} "), "reason": "지갑 교체"},
    )
    assert ok.status_code == 200, ok.text
    assert ok.json()[0]["deposit_address"] == NEW_TRC

    item = client.get(f"{URL}/history", headers=admin_headers).json()["items"][0]
    assert item["reason"] == "지갑 교체" and item["admin_email"] == "admin@example.com"
    assert item["changes"] == [{"network": "TRC20", "field": "DEPOSIT_ADDRESS", "old": TRC, "new": NEW_TRC}]


def test_add_and_remove_network(client, admin_headers):  # noqa: F811
    nets = _nets(client, admin_headers)
    added = nets + [{"name": "ARB", "desc": "Arbitrum", "fee": 1, "is_active": True, "deposit_address": None}]
    res = client.put(URL, headers=admin_headers, json={"networks": added})
    assert res.status_code == 200 and res.json()[-1]["deposit_address"] is None  # 주소 없이 추가는 사유 불필요
    removed = [n for n in res.json() if n["name"] != "SOL"]
    assert client.put(URL, headers=admin_headers, json={"networks": removed}).json()["error_code"] == "reason_required"
    res = client.put(URL, headers=admin_headers, json={"networks": removed, "reason": "SOL 중단"})
    assert res.status_code == 200 and "SOL" not in [n["name"] for n in res.json()]
    changes = client.get(f"{URL}/history", headers=admin_headers).json()["items"][0]["changes"]
    assert {"network": "SOL", "field": "REMOVED", "old": None, "new": None} in changes
    assert any(c["field"] == "DEPOSIT_ADDRESS" and c["network"] == "SOL" and c["new"] is None for c in changes)


def test_address_change_needs_reauth(client, sup, monkeypatch):  # noqa: F811
    monkeypatch.setattr(settings, "admin_reauth_required", True)
    nets = _nets(client, sup)
    # 수수료만 바꾸면 재인증 없이 저장
    assert client.put(URL, headers=sup, json={"networks": _with(nets, "TRC20", fee=2)}).status_code == 200
    body = {"networks": _with(_nets(client, sup), "TRC20", deposit_address=NEW_TRC), "reason": "교체"}
    res = client.put(URL, headers=sup, json=body)
    assert res.status_code == 403 and res.json()["error_code"] == "reauth_required"
    assert _nets(client, sup)[0]["deposit_address"] == TRC
    token = client.post("/api/v1/admin/me/reauth", headers=sup, json={"password": PASSWORD}).json()["reauth_token"]
    res = client.put(URL, headers={**sup, "X-Reauth-Token": token}, json=body)
    assert res.status_code == 200, res.text
    assert res.json()[0]["deposit_address"] == NEW_TRC


def test_permissions_by_role(client, sup, monkeypatch):  # noqa: F811
    monkeypatch.setattr(settings, "rbac_mode", "enforce")
    _, finance = _make_admin(client, sup, "fin@example.com", "finance")
    _, auditor = _make_admin(client, sup, "aud@example.com", "auditor")
    _, cs = _make_admin(client, sup, "cs@example.com", "cs")
    nets = _nets(client, sup)
    assert client.get(URL, headers=finance).status_code == 200
    assert client.put(URL, headers=finance, json={"networks": _with(nets, "ETH", fee=4)}).status_code == 200
    assert client.get(URL, headers=auditor).status_code == 200
    assert client.put(URL, headers=auditor, json={"networks": nets}).status_code == 403
    assert client.get(URL, headers=cs).status_code == 403


def test_deposit_keeps_shown_address_and_flags_old_one(client, admin_headers, trader):  # noqa: F811
    assert _deposit(client, trader, tx_hash="0xold1").status_code == 200
    rows = run_sql("select deposit_address from core.deposit_requests order by id")
    assert rows[0]["deposit_address"] == TRC

    # 주소를 바꾼 뒤 예전 주소를 보고 있던 회원이 신청
    nets = _nets(client, admin_headers)
    client.put(URL, headers=admin_headers, json={"networks": _with(nets, "TRC20", deposit_address=NEW_TRC), "reason": "교체"})
    res = client.post("/api/v1/wallets/me/deposit", headers=trader,
                      json={"amount": 50, "tx_hash": "0xold2", "network": "TRC20", "deposit_address": TRC})
    assert res.status_code == 200, res.text
    assert _deposit(client, trader, tx_hash="0xnew1").status_code == 200

    items = client.get("/api/v1/admin/wallets/requests/pending", headers=admin_headers).json()["items"]
    by_hash = {i["tx_hash"]: i for i in items}
    assert by_hash["0xold1"]["deposit_address"] == TRC and by_hash["0xold1"]["deposit_address_is_current"] is False
    assert by_hash["0xold2"]["deposit_address_is_current"] is False
    assert by_hash["0xnew1"]["deposit_address"] == NEW_TRC and by_hash["0xnew1"]["deposit_address_is_current"] is True


def test_network_without_address_rejects_deposit(client, admin_headers, trader):  # noqa: F811
    nets = _nets(client, admin_headers)
    client.put(URL, headers=admin_headers, json={"networks": _with(nets, "SOL", deposit_address=None), "reason": "중단"})
    user_nets = client.get("/api/v1/payouts/config/networks", headers=trader).json()
    assert next(n for n in user_nets if n["name"] == "SOL")["deposit_address"] is None
    res = _deposit(client, trader, network="SOL")
    assert res.status_code == 400 and res.json()["error_code"] == "deposit_address_unavailable"
