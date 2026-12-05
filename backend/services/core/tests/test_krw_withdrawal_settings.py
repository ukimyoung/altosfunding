"""원화(KRW) 출금 1단계: 관리자 설정·출금 환율·원화 계산식."""

from decimal import Decimal

import pytest

from app.services import krw_withdrawal
from tests.conftest import run_sql
from tests.test_admin_users import admin_headers  # noqa: F401
from tests.test_login import _login, member  # noqa: F401

URL = "/api/v1/admin/krw-withdrawal/settings"
DEPOSIT_URL = "/api/v1/admin/krw-deposit/settings"


def _put(client, headers, reason="테스트 변경", url=URL, **changes):
    current = client.get(url, headers=headers).json()["settings"]
    return client.put(url, headers=headers, json={"settings": {**current, **changes}, "reason": reason})


def _add_rate(rate, minutes_ago=0):
    run_sql(
        "insert into core.fx_rates (source, rate, fetched_at) values ('UPBIT', $1, now() - make_interval(mins => $2))",
        Decimal(str(rate)), minutes_ago,
    )


def test_default_settings_disabled(client, admin_headers):  # noqa: F811
    res = client.get(URL, headers=admin_headers)
    assert res.status_code == 200, res.text
    body = res.json()
    s = body["settings"]
    assert s == {
        "enabled": False, "eligibility": "ALL", "markdown_pct": 0.5, "fee_pct": 0.0, "min_usdt": 10.0,
        "max_usdt": None, "daily_max_usdt": None, "round_unit": 1, "notice": "",
    }
    assert body["rate"]["available"] is False and body["example"] is None


def test_admin_only(client, member):  # noqa: F811
    token = _login(client).json()["access_token"]
    assert client.get(URL, headers={"Authorization": f"Bearer {token}"}).status_code == 403
    assert client.get(URL).status_code == 401


def test_update_validation(client, admin_headers):  # noqa: F811
    def err(**changes):
        return _put(client, admin_headers, **changes).json()["error_code"]

    assert _put(client, admin_headers, reason=" ", fee_pct=1).json()["error_code"] == "reason_required"
    assert err() == "no_changes"
    assert err(eligibility="KR_ONLY") == "invalid_krw_settings"
    assert err(markdown_pct=21) == "invalid_krw_settings"
    assert err(markdown_pct=-0.1) == "invalid_krw_settings"
    assert err(fee_pct=1.234) == "invalid_krw_settings"
    assert err(min_usdt=0) == "invalid_krw_settings"
    assert err(min_usdt=100, max_usdt=50) == "invalid_krw_settings"
    assert err(min_usdt=100, daily_max_usdt=50) == "invalid_krw_settings"
    assert err(round_unit=1000) == "invalid_krw_settings"
    assert err(notice="가" * 2001) == "invalid_krw_settings"


def test_update_history_and_shared_rate(client, admin_headers):  # noqa: F811
    # 출금은 은행 계좌 설정 없이도 켤 수 있다 (회사가 보내는 쪽)
    res = _put(
        client, admin_headers, reason="오픈 준비", enabled=True, eligibility="KYC_APPROVED",
        fee_pct=2, max_usdt=5000, daily_max_usdt=10000, notice="본인 명의 계좌로만 보내 드립니다.",
    )
    assert res.status_code == 200, res.text
    s = res.json()["settings"]
    assert s["enabled"] is True and s["eligibility"] == "KYC_APPROVED" and s["fee_pct"] == 2

    # 기준 환율은 원화 입금 설정(수동 1480)을 같이 쓴다: 1480 × (1 − 0.5%) = 1472.60
    assert _put(client, admin_headers, url=DEPOSIT_URL, rate_mode="MANUAL", manual_rate=1480).status_code == 200
    res = _put(client, admin_headers, reason="100원 단위", round_unit=100)
    body = res.json()
    assert body["rate"]["available"] is True and body["rate"]["base_rate"] == 1480 and body["rate"]["applied_rate"] == 1472.6
    # 100 USDT → 147,260원 − 수수료 2% 2,945원 = 144,315 → 100원 단위 내림 144,300 (끝전 15원)
    assert body["example"] == {
        "usdt": 100, "converted_krw": 147260, "fee_krw": 2945, "rounding_krw": 15, "payout_krw": 144300,
    }

    history = client.get(URL + "/history", headers=admin_headers).json()
    assert history["total"] == 2
    latest, first = history["items"]
    assert latest["reason"] == "100원 단위" and latest["changes"] == ["내림 단위"]
    assert set(first["changes"]) == {"사용 여부", "이용 대상", "수수료율", "1회 최대", "하루 최대", "안내 문구"}
    assert first["old_value"]["enabled"] is False and first["admin_email"]
    # 입금 설정 이력과 섞이지 않는다
    assert client.get(DEPOSIT_URL + "/history", headers=admin_headers).json()["total"] == 1


def test_auto_rate_markdown(client, admin_headers):  # noqa: F811
    _add_rate(1470, minutes_ago=1)
    rate = client.get(URL, headers=admin_headers).json()["rate"]
    # 1470 × 0.995 = 1462.65
    assert rate["mode"] == "AUTO" and rate["base_rate"] == 1470 and rate["applied_rate"] == 1462.65
    assert rate["available"] is True

    run_sql("delete from core.fx_rates")
    _add_rate(1470, minutes_ago=41)
    assert client.get(URL, headers=admin_headers).json()["rate"]["available"] is False


@pytest.mark.parametrize(
    ("usdt", "rate", "fee", "unit", "expected"),
    [
        ("1000", "1442.75", 1, 1, {"converted_krw": 1442750, "fee_krw": 14428, "rounding_krw": 0, "payout_krw": 1428322}),
        ("100", "1462.65", 0, 1, {"converted_krw": 146265, "fee_krw": 0, "rounding_krw": 0, "payout_krw": 146265}),
        ("10.01", "1462.65", 1.5, 10, {"converted_krw": 14641, "fee_krw": 220, "rounding_krw": 1, "payout_krw": 14420}),
        ("0.01", "1462.65", 20, 100, {"converted_krw": 14, "fee_krw": 3, "rounding_krw": 0, "payout_krw": 0}),
    ],
)
def test_calc_quote(usdt, rate, fee, unit, expected):
    assert krw_withdrawal.calc_quote(Decimal(usdt), Decimal(rate), fee, unit) == expected


def test_applied_rate_rounds_down():
    assert krw_withdrawal.applied_rate(Decimal("1471.37"), 0.5) == Decimal("1464.01")  # 1464.0131… 내림
    assert krw_withdrawal.fee_usdt(Decimal(1000), 1) == Decimal("10.00")
