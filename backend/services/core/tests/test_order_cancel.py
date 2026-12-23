"""대회 시작 전 챌린지 주문 취소: 환불·매출 취소·커미션 회수·추천인 리워드·계좌·메일·권한."""

import pytest

from app.config import settings
from tests.conftest import run_sql
from tests.test_admin_users import _create, admin_headers  # noqa: F401
from tests.test_challenge_orders import BUYER, _balance, _join, _ledger, _work, buyer, fake_mt4, round_  # noqa: F401
from tests.test_coupons import _partner_coupon, partner  # noqa: F401
from tests.test_ib_commission import ib_chain  # noqa: F401
from tests.test_login import member  # noqa: F401

ORDERS = "/api/v1/admin/challenges/orders"


def _buy(client, headers, cid, quantity=1, **extra):
    res = _join(client, headers, cid, quantity=quantity, **extra)
    assert res.status_code == 201, res.text
    _work(2)
    return res.json()["order_id"]


def _detail(client, admin_headers, order_id):  # noqa: F811
    return client.get(f"{ORDERS}/{order_id}", headers=admin_headers).json()


def _ids(detail):
    return [a["account_id"] for a in detail["accounts"]]


def _preview(client, admin_headers, order_id, ids):  # noqa: F811
    return client.post(f"{ORDERS}/{order_id}/cancel/preview", headers=admin_headers, json={"account_ids": ids})


def _cancel(client, admin_headers, order_id, ids, reason="회원 요청"):  # noqa: F811
    return client.post(f"{ORDERS}/{order_id}/cancel", headers=admin_headers, json={"account_ids": ids, "reason": reason})


def _rows(sql):
    return [dict(r) for r in run_sql(sql)]


def _wallets():
    return {r["user_id"]: r["balance_usdt"] for r in run_sql("select user_id, balance_usdt from core.wallets")}


def test_partial_then_full_cancel(client, admin_headers, buyer, round_, fake_mt4, sent_emails):  # noqa: F811
    cid = round_["challenge_id"]
    order_id = _buy(client, buyer, cid, quantity=2)
    detail = _detail(client, admin_headers, order_id)
    assert detail["cancel_blocked"] is None and all(a["cancellable"] and a["paid_amount"] == 80 for a in detail["accounts"])
    first, second = _ids(detail)
    calls = len(fake_mt4.calls)
    sent_emails.clear()

    # 미리보기는 아무것도 바꾸지 않는다
    before = _wallets()
    res = _preview(client, admin_headers, order_id, [first])
    assert res.status_code == 200, res.text
    assert res.json()["refund_amount"] == 80
    assert [(w["kind"], w["amount"], w["balance_after"]) for w in res.json()["wallets"]] == [("REFUND", 80, 220)]
    assert _wallets() == before and _detail(client, admin_headers, order_id) == detail

    # 1개만 취소
    res = _cancel(client, admin_headers, order_id, [first])
    assert res.status_code == 200, res.text
    assert _balance(client, buyer) == 220
    detail = _detail(client, admin_headers, order_id)
    assert (detail["status"], detail["issued_quantity"], detail["refunded_quantity"], detail["refunded_amount"]) == ("COMPLETED", 1, 1, 80)
    acc = {a["account_id"]: a for a in detail["accounts"]}
    assert acc[first]["status"] == "CANCELLED" and acc[first]["provision_status"] == "DONE" and not acc[first]["cancellable"]
    assert acc[first]["cancel"]["reason"] == "회원 요청" and acc[first]["cancel"]["cancelled_at"]
    assert acc[second]["cancellable"] and acc[second]["cancel"] is None
    assert run_sql("select current_participants n from core.challenges")[0]["n"] == 1
    assert _ledger()["REVENUE:CHALLENGE_SALES"] == 80
    # 같은 계좌를 다시 취소할 수 없다
    assert _cancel(client, admin_headers, order_id, [first]).json()["error_code"] == "account_already_refunded"
    assert _cancel(client, admin_headers, order_id, [first, second]).status_code == 409
    assert _balance(client, buyer) == 220

    # 회원 화면: 취소 표시, 비밀번호 가림, 요약에서 빠짐
    mine = {a["account_id"]: a for a in client.get("/api/v1/accounts", headers=buyer).json()["items"]}
    assert mine[first]["status"] == "CANCELLED" and mine[first]["mt4_password"] is None and mine[second]["mt4_password"]
    assert client.get("/api/v1/accounts/challenge-summary", headers=buyer).json()["total_challenges"] == 1
    # 취소한 수량은 하루 구매 한도에 다시 들어온다
    assert client.get("/api/v1/challenges/orders/daily-limit", headers=buyer).json()["used"] == 1

    # 나머지 취소 → 주문 REFUNDED
    assert _cancel(client, admin_headers, order_id, [second]).json()["status"] == "REFUNDED"
    assert _balance(client, buyer) == 300
    ledger = _ledger()
    assert ledger["REVENUE:CHALLENGE_SALES"] == 0 and ledger["LIABILITY:ORDER_PENDING"] == 0
    assert _detail(client, admin_headers, order_id)["cancel_blocked"]
    sales = client.get("/api/v1/admin/reports/sales/challenge", headers=admin_headers, params={"period": "daily"}).json()
    assert sales["summary"]["amount"] == 0 and sales["summary"]["quantity"] == 0

    _work()
    mails = [m for m in sent_emails if m["purpose"] == "challenge_order_cancelled"]
    assert len(mails) == 2 and all(m["email"] == BUYER and "80.00 USDT" in m["html"] and "회원 요청" not in m["html"] for m in mails)
    assert not [m for m in sent_emails if m["purpose"] == "challenge_order_refunded"]

    # MT4는 부르지 않고, 대회가 시작돼도 취소한 계좌는 잠긴 채로 남는다
    assert len(fake_mt4.calls) == calls
    assert client.post(f"/api/v1/admin/challenges/{cid}/start", headers=admin_headers).status_code == 200
    _work()
    assert all(a["isReadOnly"] for a in fake_mt4.accounts.values())
    assert _rows("select distinct status from core.trading_accounts") == [{"status": "CANCELLED"}]


def test_blocked_cases(client, admin_headers, buyer, round_, fake_mt4):  # noqa: F811
    cid = round_["challenge_id"]
    order_id = _join(client, buyer, cid).json()["order_id"]
    ids = _ids(_detail(client, admin_headers, order_id))
    assert _cancel(client, admin_headers, order_id, ids).json()["error_code"] == "order_provisioning"
    _work()
    assert _cancel(client, admin_headers, order_id, ids, reason="  ").json()["error_code"] == "reason_required"
    assert _cancel(client, admin_headers, order_id, ["00000000-0000-0000-0000-000000000000"]).status_code == 404
    assert _cancel(client, admin_headers, "ORD-NOPE", ids).status_code == 404
    assert client.post(f"{ORDERS}/{order_id}/cancel", headers=buyer, json={"account_ids": ids, "reason": "x"}).status_code == 403

    run_sql("update core.trading_accounts set status = 'INACTIVE'")
    assert _cancel(client, admin_headers, order_id, ids).json()["error_code"] == "account_not_cancellable"
    run_sql("update core.trading_accounts set status = 'PENDING'")

    # 시작 시각이 지났으면 Worker가 아직 시작 처리하지 않았어도 막는다
    run_sql("update core.challenges set start_at = now() - interval '1 second'")
    assert _cancel(client, admin_headers, order_id, ids).json()["error_code"] == "challenge_already_started"
    assert not _detail(client, admin_headers, order_id)["accounts"][0]["cancellable"]
    run_sql("update core.challenges set start_at = now() + interval '1 day'")
    assert client.post(f"/api/v1/admin/challenges/{cid}/start", headers=admin_headers).status_code == 200
    assert _preview(client, admin_headers, order_id, ids).json()["error_code"] == "challenge_already_started"
    assert _balance(client, buyer) == 220


def test_commissions_clawed_back(client, admin_headers, buyer, round_, fake_mt4, partner, ib_chain):  # noqa: F811
    before = _wallets()
    _partner_coupon(client, admin_headers, code="ALTOS10")
    order_id = _buy(client, buyer, round_["challenge_id"], quantity=2, coupon_code="ALTOS10")
    after_buy = _wallets()
    ids = _ids(_detail(client, admin_headers, order_id))
    preview = _preview(client, admin_headers, order_id, ids).json()
    assert {w["kind"] for w in preview["wallets"]} == {"REFUND", "IB_COMMISSION", "COUPON_COMMISSION"}
    assert _wallets() == after_buy
    # 나눠서 취소해도 커미션이 전액 회수되고 모든 지갑이 구매 전으로 돌아온다
    assert _cancel(client, admin_headers, order_id, ids[:1]).status_code == 200
    assert _rows("select status, used_count from core.coupon_usages u join core.coupons c on c.id = u.coupon_id") == [
        {"status": "USED", "used_count": 1}]
    assert _cancel(client, admin_headers, order_id, ids[1:]).status_code == 200
    assert {k: v for k, v in _wallets().items() if v} == {k: v for k, v in before.items() if v}
    assert _rows("select status, used_count from core.coupon_usages u join core.coupons c on c.id = u.coupon_id") == [
        {"status": "REFUNDED", "used_count": 0}]
    ledger = _ledger()
    assert ledger["EXPENSE:IB_COMMISSION"] == 0 and ledger["EXPENSE:COUPON_COMMISSION"] == 0


@pytest.mark.parametrize("approved", [False, True])
def test_referral_reward_reverted_and_recreated(client, admin_headers, buyer, round_, fake_mt4, approved):  # noqa: F811
    _create(client, admin_headers, email="sponsor@example.com", first_name="추", last_name="천인")
    run_sql("update core.member_relations set (sponsor_id, placement_parent_id) = (select id, id from core.users where email = 'sponsor@example.com') "
            f"where member_id = (select id from core.users where email = '{BUYER}')")
    cid = round_["challenge_id"]
    first, second = _buy(client, buyer, cid), _buy(client, buyer, cid)
    reward = run_sql("select id, status, amount from core.reward_records")
    assert len(reward) == 1 and reward[0]["status"] == "PENDING"
    if approved:
        res = client.post(f"/api/v1/admin/rewards/referrals/{reward[0]['id']}/approve", headers=admin_headers)
        assert res.status_code == 200, res.text

    # 다른 정상 구매가 남아 있으면 리워드는 그대로
    res = _cancel(client, admin_headers, first, _ids(_detail(client, admin_headers, first))).json()
    assert res["referral_reward"] is None
    assert run_sql("select status from core.reward_records")[0]["status"] == ("APPROVED" if approved else "PENDING")

    res = _cancel(client, admin_headers, second, _ids(_detail(client, admin_headers, second))).json()
    assert res["referral_reward"] == ("CLAWED_BACK" if approved else "REJECTED")
    row = run_sql("select status, source_user_id from core.reward_records")[0]
    assert row["status"] == "REJECTED" and row["source_user_id"] is None
    assert _ledger().get("EXPENSE:REFERRAL_REWARD", 0) == 0
    sponsor_balance = run_sql("select balance_usdt b from core.wallets w join core.users u on u.id = w.user_id "
                              "where u.email = 'sponsor@example.com'")
    assert not sponsor_balance or sponsor_balance[0]["b"] == 0

    # 다시 사면 첫 구매 리워드가 새로 생긴다
    _buy(client, buyer, cid)
    assert [r["status"] for r in run_sql("select status from core.reward_records order by id")] == ["REJECTED", "PENDING"]


def test_cancel_before_mails_go_out(client, admin_headers, buyer, round_, fake_mt4, sent_emails):  # noqa: F811
    """발급 메일이 나가기 전에 취소하면 계좌 정보·발급 실패 메일은 보내지 않는다."""
    order_id = _join(client, buyer, round_["challenge_id"]).json()["order_id"]
    _work()
    run_sql("update core.jobs set status = 'PENDING', finished_at = null where kind like 'notify.%'")
    sent_emails.clear()
    assert _cancel(client, admin_headers, order_id, _ids(_detail(client, admin_headers, order_id))).status_code == 200
    _work(2)
    assert [m["purpose"] for m in sent_emails] == ["challenge_order_cancelled"]


def test_permission_and_reauth(client, admin_headers, buyer, round_, fake_mt4, monkeypatch):  # noqa: F811
    order_id = _buy(client, buyer, round_["challenge_id"])
    ids = _ids(_detail(client, admin_headers, order_id))
    monkeypatch.setattr(settings, "rbac_mode", "enforce")
    monkeypatch.setattr(settings, "admin_reauth_required", True)

    def role(code):
        run_sql("delete from core.admin_user_roles")
        run_sql("insert into core.admin_user_roles (user_id, role_id) select u.id, r.id from core.users u, core.admin_roles r "
                "where u.role = 'ADMIN' and r.code = $1", code)

    role("cs")
    assert _preview(client, admin_headers, order_id, ids).json()["error_code"] == "permission_denied"
    role("finance")
    assert _preview(client, admin_headers, order_id, ids).status_code == 200
    assert _cancel(client, admin_headers, order_id, ids).json()["error_code"] == "reauth_required"
    assert _balance(client, buyer) == 220
