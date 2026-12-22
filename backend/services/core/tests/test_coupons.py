"""할인 쿠폰: 발행·관리, 결제 창 확인, 결제 할인, 담당 파트너 커미션, 환불 회수."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from app.services import coupon as svc
from tests.conftest import run_sql
from tests.test_admin_users import _create, admin_headers  # noqa: F401
from tests.test_challenge_orders import (  # noqa: F401
    BUYER,
    _balance,
    _join,
    _ledger,
    _work,
    buyer,
    fake_mt4,
    round_,
)
from tests.test_ib_commission import _email, _headers, ib_chain  # noqa: F401
from tests.test_login import _login, member  # noqa: F401
from tests.test_member_relations import _id

API = "/api/v1/admin/coupons"
PARTNER = "partner@example.com"
FAIL = (400, {"code": "ValidationError", "errors": [{"message": "Invalid name"}]})


def _day(offset=0):
    return (svc.today_kst() + timedelta(days=offset)).isoformat()


def _issue(client, admin_headers, **over):  # noqa: F811
    body = {
        "code": "ALTOS10", "name": "신년 프로모션", "issuer_type": "COMPANY", "discount_rate": 0.1,
        "applicable_tiers": [], "max_uses": 100, "valid_from": _day(-1), "valid_until": _day(1), **over,
    }
    return client.post(API, headers=admin_headers, json=body)


@pytest.fixture
def partner(client, admin_headers):  # noqa: F811
    _create(client, admin_headers, email=PARTNER, first_name="John", last_name="Trader", kyc_status="APPROVED")
    token = _login(client, email=PARTNER, password="Target123!").json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def _partner_coupon(client, admin_headers, **over):  # noqa: F811
    res = _issue(client, admin_headers, **{
        "code": "JOHNTRADER10", "name": "존트레이더 유튜브", "issuer_type": "PARTNER",
        "partner_id": str(_id(PARTNER)), "commission_rate": 0.05, **over,
    })
    assert res.status_code == 201, res.text
    return res.json()


def _check(client, headers, cid, code="ALTOS10", quantity=1):
    return client.post("/api/v1/coupons/validate", headers=headers,
                       json={"coupon_code": code, "challenge_id": cid, "quantity": quantity})


def _err(res):
    return res.status_code, res.json()["error_code"]


# ── 순수 계산 ───────────────────────────────────────────────


def test_split_amount_sums_exactly():
    assert svc.split_amount(Decimal("100.00"), 3) == [Decimal("33.34"), Decimal("33.33"), Decimal("33.33")]
    assert svc.split_amount(Decimal("0"), 2) == [Decimal("0"), Decimal("0")]
    for q in range(1, 11):
        assert sum(svc.split_amount(Decimal("214.17"), q)) == Decimal("214.17")


@pytest.mark.parametrize(("name", "tier"), [
    ("Challenge Starter", "STARTER"), ("Professional", "PROFESSIONAL"), ("Challenge Pro 100K", "PROFESSIONAL"),
    ("challenge ELITE", "ELITE"), ("Challenge Prime", "PRIME"), ("Challenge 10K", None), (None, None),
])
def test_tier_of(name, tier):
    assert svc.tier_of(name) == tier


def test_today_is_korean_date():
    assert svc.today_kst(datetime(2026, 12, 31, 14, 59, tzinfo=UTC)).isoformat() == "2026-12-31"
    assert svc.today_kst(datetime(2026, 12, 31, 15, 0, tzinfo=UTC)).isoformat() == "2027-01-01"


# ── 발행·관리 ───────────────────────────────────────────────


def test_issue_company_and_partner(client, admin_headers, partner):  # noqa: F811
    company = _issue(client, admin_headers, code=" altos10 ", partner_id=str(_id(PARTNER)), commission_rate=0.05,
                     applicable_tiers=["prime", "ELITE"], note="메모")
    assert company.status_code == 201, company.text
    out = company.json()
    # 회사 발행은 파트너·커미션을 보내도 저장하지 않는다
    assert (out["code"], out["partner_id"], out["commission_rate"], out["status"]) == ("ALTOS10", None, 0, "ACTIVE")
    assert out["applicable_tiers"] == ["ELITE", "PRIME"] and out["note"] == "메모"
    both = _partner_coupon(client, admin_headers, applicable_tiers=["STARTER", "PROFESSIONAL", "ELITE", "PRIME"])
    assert (both["partner_name"], both["commission_rate"], both["applicable_tiers"]) == ("John Trader", 0.05, [])

    assert _err(_issue(client, admin_headers)) == (409, "duplicate_coupon_code")
    assert _err(_issue(client, admin_headers, code="A 1")) == (422, "invalid_coupon_code")
    assert _err(_issue(client, admin_headers, code="NEW1", issuer_type="PARTNER", commission_rate=0.1)) == (422, "partner_required")
    assert _err(_issue(client, admin_headers, code="NEW1", issuer_type="PARTNER", partner_id=str(_id(PARTNER)))) == (422, "invalid_rate")
    assert _err(_issue(client, admin_headers, code="NEW1", discount_rate=1.1)) == (422, "invalid_rate")
    assert _err(_issue(client, admin_headers, code="NEW1", applicable_tiers=["GOLD"])) == (422, "invalid_tier")
    assert _err(_issue(client, admin_headers, code="NEW1", valid_from=_day(2))) == (422, "invalid_period")
    assert client.get(f"{API}/stats", headers=admin_headers).json() == {
        "total_coupons": 2, "active_coupons": 2, "total_usage_count": 0, "total_discount_amount": 0,
    }


def test_list_search_update_delete(client, admin_headers, partner):  # noqa: F811
    a = _issue(client, admin_headers).json()
    b = _partner_coupon(client, admin_headers)
    old = _issue(client, admin_headers, code="OLD10", name="지난 행사", valid_from=_day(-9), valid_until=_day(-1)).json()

    def codes(**params):
        res = client.get(API, headers=admin_headers, params=params)
        assert res.status_code == 200, res.text
        assert res.json()["total"] == len(res.json()["items"])
        return {c["code"] for c in res.json()["items"]}

    assert codes(keyword="altos") == {"ALTOS10"}
    assert codes(keyword="유튜브") == {"JOHNTRADER10"}
    assert codes(keyword="John Tr") == {"JOHNTRADER10"}
    assert codes(status="EXPIRED") == {"OLD10"}
    assert codes(status="ACTIVE") == {"ALTOS10", "JOHNTRADER10"}

    off = client.patch(f"{API}/{a['id']}", headers=admin_headers, json={"is_active": False})
    assert off.status_code == 200 and off.json()["status"] == "INACTIVE" and off.json()["name"] == "신년 프로모션"
    assert codes(status="INACTIVE") == {"ALTOS10"}
    # 담당 파트너 → 회사 발행으로 바꾸면 파트너·커미션이 비워진다
    company = client.patch(f"{API}/{b['id']}", headers=admin_headers, json={"issuer_type": "COMPANY"}).json()
    assert (company["partner_id"], company["commission_rate"]) == (None, 0)
    assert _err(client.patch(f"{API}/{a['id']}", headers=admin_headers, json={"valid_until": _day(-5)})) == (422, "invalid_period")

    assert client.delete(f"{API}/{old['id']}", headers=admin_headers).status_code == 204
    assert _err(client.get(f"{API}/{old['id']}", headers=admin_headers)) == (404, "coupon_not_found")


def test_admin_api_requires_admin(client, buyer):  # noqa: F811
    assert client.get(API, headers=buyer).status_code == 403
    assert client.get(API).status_code == 401


# ── 결제 ────────────────────────────────────────────────────


def test_validate_errors(client, admin_headers, buyer, round_):  # noqa: F811
    cid = round_["challenge_id"]
    assert _err(_check(client, buyer, cid)) == (404, "coupon_not_found")
    cases = {
        "SOON10": ({"valid_from": _day(1), "valid_until": _day(2)}, "coupon_not_started"),
        "LATE10": ({"valid_from": _day(-3), "valid_until": _day(-1)}, "coupon_expired"),
        "OFF10": ({"is_active": False}, "coupon_inactive"),
        "PRIME10": ({"applicable_tiers": ["PRIME"]}, "coupon_not_applicable"),
    }
    for code, (over, error) in cases.items():
        assert _issue(client, admin_headers, code=code, **over).status_code == 201
        assert _check(client, buyer, cid, code).json()["error_code"] == error
        assert _join(client, buyer, cid, coupon_code=code).json()["error_code"] == error
    assert run_sql("select count(*) n from core.challenge_orders")[0]["n"] == 0
    # 종료일 당일까지 쓸 수 있다
    _issue(client, admin_headers, code="TODAY10", valid_from=_day(), valid_until=_day())
    assert _check(client, buyer, cid, "TODAY10").status_code == 200


def test_company_coupon_discounts_payment(client, admin_headers, buyer, round_, fake_mt4):  # noqa: F811
    cid = round_["challenge_id"]
    coupon = _issue(client, admin_headers, applicable_tiers=["STARTER"], max_uses=1).json()
    preview = _check(client, buyer, cid, " altos10 ", quantity=2)
    assert preview.status_code == 200, preview.text
    # 상품 할인가 80 × 2 = 160에서 10%
    assert preview.json() == {
        "valid": True, "coupon_code": "ALTOS10", "discount_rate": 0.1, "unit_price": 80, "quantity": 2,
        "total_price": 160, "discount_amount": 16, "final_amount": 144,
    }
    res = _join(client, buyer, cid, quantity=2, coupon_code="altos10", expected_total=144)
    assert res.status_code == 201, res.text
    order = res.json()
    assert (order["total_price"], order["discount_amount"], order["coupon_discount_amount"], order["coupon_code"]) == (144, 40, 16, "ALTOS10")
    assert order["total_asset"] == 156
    assert "EXPENSE:COUPON_COMMISSION" not in _ledger()
    # 1인당 1회
    assert _err(_join(client, buyer, cid, coupon_code="ALTOS10")) == (400, "coupon_exhausted")
    client.patch(f"{API}/{coupon['id']}", headers=admin_headers, json={"max_uses": 5})
    assert _err(_join(client, buyer, cid, coupon_code="ALTOS10")) == (400, "coupon_already_used")

    _work()
    assert _ledger()["REVENUE:CHALLENGE_SALES"] == 144 and _ledger()["LIABILITY:ORDER_PENDING"] == 0
    detail = client.get(f"{API}/{coupon['id']}", headers=admin_headers).json()
    assert detail["used_count"] == 1 and detail["summary"] == {
        "history_count": 1, "refunded_count": 0, "total_final_amount": 144, "total_discount_amount": 16, "total_commission_amount": 0,
    }
    usage = client.get(f"{API}/{coupon['id']}/usages", headers=admin_headers, params={"keyword": "buyer"}).json()
    assert usage["total"] == 1 and usage["items"][0]["status"] == "USED" and usage["items"][0]["product_name"] == "Challenge Starter"
    assert client.get(f"{API}/{coupon['id']}/usages", headers=admin_headers, params={"status": "REFUNDED"}).json()["total"] == 0
    assert _err(client.delete(f"{API}/{coupon['id']}", headers=admin_headers)) == (409, "coupon_in_use")


def test_changed_discount_is_not_charged(client, admin_headers, buyer, round_):  # noqa: F811
    cid = round_["challenge_id"]
    coupon = _issue(client, admin_headers).json()
    assert _check(client, buyer, cid).json()["final_amount"] == 72
    client.patch(f"{API}/{coupon['id']}", headers=admin_headers, json={"discount_rate": 0.05})
    res = _join(client, buyer, cid, coupon_code="ALTOS10", expected_total=72)
    assert _err(res) == (409, "coupon_changed") and res.json()["data"] == {"total_price": 76}
    assert _balance(client, buyer) == 300


def test_free_coupon(client, admin_headers, buyer, round_, fake_mt4):  # noqa: F811
    coupon = _issue(client, admin_headers, discount_rate=1).json()
    res = _join(client, buyer, round_["challenge_id"], quantity=2, coupon_code="ALTOS10")
    assert res.status_code == 201 and res.json()["total_price"] == 0 and res.json()["total_asset"] == 300
    fake_mt4.create_errors = [FAIL, FAIL]
    _work()
    detail = client.get(f"{API}/{coupon['id']}", headers=admin_headers).json()
    assert detail["used_count"] == 0 and detail["summary"]["total_discount_amount"] == 0


def test_partner_and_ib_commission_paid_together(client, admin_headers, buyer, round_, fake_mt4, partner, ib_chain):  # noqa: F811
    _partner_coupon(client, admin_headers)
    res = _join(client, buyer, round_["challenge_id"], coupon_code="JOHNTRADER10")
    assert res.status_code == 201, res.text
    # 실제 결제 72: 담당 파트너 5% = 3.6, IB 20% = 14.4
    assert _balance(client, partner) == 3.6
    assert {n: _balance(client, h) for n, h in ib_chain.items()} == {
        "kim": 7.2, "chul": 4.32, "lee": 1.44, "hong": 1.44, "top": 0, "plain": 0,
    }
    ledger = _ledger()
    assert ledger["EXPENSE:COUPON_COMMISSION"] == -3.6 and ledger["EXPENSE:IB_COMMISSION"] == -14.4


def test_partner_who_is_also_ib_gets_both(client, admin_headers, buyer, round_, ib_chain):  # noqa: F811
    _issue(client, admin_headers, code="KIM10", issuer_type="PARTNER", partner_id=str(_id(_email("kim"))), commission_rate=0.05)
    assert _join(client, buyer, round_["challenge_id"], coupon_code="KIM10").status_code == 201
    assert _balance(client, ib_chain["kim"]) == 10.8  # 7.2 + 3.6


def test_inactive_partner_gets_no_commission(client, admin_headers, buyer, round_, partner):  # noqa: F811
    _partner_coupon(client, admin_headers)
    run_sql("update core.users set status = 'BANNED' where email = $1", PARTNER)
    res = _join(client, buyer, round_["challenge_id"], coupon_code="JOHNTRADER10")
    assert res.status_code == 201 and res.json()["total_price"] == 72
    assert run_sql("select partner_id, commission_amount from core.coupon_usages")[0]["commission_amount"] == 0


def test_refund_claws_back_and_restores_use(client, admin_headers, buyer, round_, fake_mt4, partner):  # noqa: F811
    cid = round_["challenge_id"]
    coupon = _partner_coupon(client, admin_headers, discount_rate=0.07)
    order_id = _join(client, buyer, cid, quantity=3, coupon_code="JOHNTRADER10").json()["order_id"]
    # 240 × 7% = 16.8 → 223.2, 커미션 5% = 11.16
    assert _balance(client, partner) == 11.16 and _balance(client, buyer) == 76.8

    # 3개 중 1개 발급 실패: 74.4 환불, 커미션 1/3 회수, 사용 횟수는 그대로
    fake_mt4.create_errors = [FAIL]
    _work()
    order = client.get(f"/api/v1/challenges/orders/{order_id}", headers=buyer).json()
    assert (order["issued_quantity"], order["refunded_quantity"], order["refunded_amount"]) == (2, 1, 74.4)
    assert _balance(client, buyer) == 151.2 and _balance(client, partner) == 7.44
    detail = client.get(f"{API}/{coupon['id']}", headers=admin_headers).json()
    assert detail["used_count"] == 1
    assert detail["summary"] == {
        "history_count": 1, "refunded_count": 0, "total_final_amount": 148.8, "total_discount_amount": 11.2, "total_commission_amount": 7.44,
    }
    usage = client.get(f"{API}/{coupon['id']}/usages", headers=admin_headers).json()["items"][0]
    assert (usage["status"], usage["clawed_back_amount"]) == ("PARTIAL_REFUND", 3.72)
    stats = client.get(f"/api/v1/admin/users/{_id(PARTNER)}/partner-stats", headers=admin_headers).json()
    assert stats["summary"] == {
        "total_usage_count": 1, "total_original_amount": 160, "total_discount_amount": 11.2,
        "total_final_amount": 148.8, "total_commission_amount": 7.44,
    }
    assert stats["coupons"][0]["code"] == "JOHNTRADER10" and stats["coupons"][0]["usage_count"] == 1


def test_full_refund_frees_the_coupon(client, admin_headers, buyer, round_, fake_mt4, partner):  # noqa: F811
    cid = round_["challenge_id"]
    coupon = _partner_coupon(client, admin_headers, max_uses=1)
    assert _join(client, buyer, cid, quantity=2, coupon_code="JOHNTRADER10").status_code == 201
    fake_mt4.create_errors = [FAIL, FAIL]
    _work()
    assert _balance(client, buyer) == 300 and _balance(client, partner) == 0
    assert _ledger()["EXPENSE:COUPON_COMMISSION"] == 0
    detail = client.get(f"{API}/{coupon['id']}", headers=admin_headers).json()
    assert (detail["used_count"], detail["status"]) == (0, "ACTIVE")
    assert detail["summary"]["refunded_count"] == 1 and detail["summary"]["total_final_amount"] == 0
    # 다시 쓸 수 있다
    again = _join(client, buyer, cid, coupon_code="JOHNTRADER10")
    assert again.status_code == 201, again.text
    assert client.get(f"{API}/{coupon['id']}/usages", headers=admin_headers).json()["total"] == 2
