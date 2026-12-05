"""원화(KRW) 입금 1단계: 관리자 설정·기준 환율·원화 계산식."""

import asyncio
from decimal import Decimal

import httpx
import pytest

from app.services import krw_deposit
from tests.conftest import run_sql
from tests.test_admin_users import admin_headers  # noqa: F401
from tests.test_login import _login, member  # noqa: F401

URL = "/api/v1/admin/krw-deposit/settings"

BANK = {"bank_name": "국민은행", "account_number": "123-456-789012", "account_holder": "(주)알토스"}


def _put(client, headers, reason="테스트 변경", **changes):
    current = client.get(URL, headers=headers).json()["settings"]
    return client.put(URL, headers=headers, json={"settings": {**current, **changes}, "reason": reason})


def _add_rate(rate, minutes_ago=0, source="UPBIT"):
    run_sql(
        "insert into core.fx_rates (source, rate, fetched_at) values ($1, $2, now() - make_interval(mins => $3))",
        source, Decimal(str(rate)), minutes_ago,
    )


@pytest.fixture
def upbit(monkeypatch):
    """업비트 API 대신 정해진 값을 돌려준다."""
    state = {"price": 1470.5, "status": 200, "calls": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        state["calls"] += 1
        assert request.url.path == "/v1/ticker" and request.url.params["markets"] == "KRW-USDT"
        if state["status"] != 200:
            return httpx.Response(state["status"], json={"error": "x"})
        return httpx.Response(200, json=[{"market": "KRW-USDT", "trade_price": state["price"]}])

    real_client = httpx.AsyncClient
    monkeypatch.setattr(
        krw_deposit.httpx, "AsyncClient", lambda **kw: real_client(transport=httpx.MockTransport(handler), **kw)
    )
    return state


def test_default_settings_disabled(client, admin_headers):  # noqa: F811
    res = client.get(URL, headers=admin_headers)
    assert res.status_code == 200, res.text
    body = res.json()
    s = body["settings"]
    assert s["enabled"] is False and s["eligibility"] == "ALL" and s["rate_mode"] == "AUTO"
    assert s["markup_pct"] == 0.5 and s["quote_minutes"] == 60 and s["min_usdt"] == 10 and s["round_unit"] == 1
    # 아직 받은 환율이 없으면 견적을 낼 수 없다
    assert body["rate"]["available"] is False and body["rate"]["auto"]["stale"] is True
    assert body["example"] is None


def test_admin_only(client, member):  # noqa: F811
    token = _login(client).json()["access_token"]
    assert client.get(URL, headers={"Authorization": f"Bearer {token}"}).status_code == 403
    assert client.get(URL).status_code == 401


def test_update_validation(client, admin_headers):  # noqa: F811
    def err(**changes):
        return _put(client, admin_headers, **changes).json()["error_code"]

    assert _put(client, admin_headers, reason=" ", fee_pct=1).json()["error_code"] == "reason_required"
    assert err() == "no_changes"
    assert err(enabled=True) == "invalid_krw_settings"  # 계좌 정보 없이 켤 수 없음
    assert err(eligibility="KR_ONLY") == "invalid_krw_settings"
    assert err(rate_mode="MANUAL") == "invalid_krw_settings"  # 수동인데 환율 없음
    assert err(markup_pct=21) == "invalid_krw_settings"
    assert err(fee_pct=-1) == "invalid_krw_settings"
    assert err(fee_pct=1.234) == "invalid_krw_settings"
    assert err(quote_minutes=4) == "invalid_krw_settings"
    assert err(quote_minutes=30.5) == "invalid_krw_settings"
    assert err(max_usdt=5) == "invalid_krw_settings"  # 최소(10)보다 작음
    assert err(daily_max_usdt=5) == "invalid_krw_settings"
    assert err(round_unit=1000) == "invalid_krw_settings"


def test_update_and_history(client, admin_headers):  # noqa: F811
    res = _put(
        client, admin_headers, reason="오픈 준비", enabled=True, bank=BANK, eligibility="KYC_APPROVED",
        fee_pct=2, quote_minutes=60, max_usdt=5000, daily_max_usdt=10000, notice="본인 명의 계좌에서만 보내 주세요.",
    )
    assert res.status_code == 200, res.text
    s = res.json()["settings"]
    assert s["enabled"] is True and s["bank"] == BANK and s["eligibility"] == "KYC_APPROVED"
    assert s["fee_pct"] == 2 and s["max_usdt"] == 5000 and s["daily_max_usdt"] == 10000

    res = _put(client, admin_headers, reason="수동 환율로 전환", rate_mode="MANUAL", manual_rate=1480)
    assert res.status_code == 200, res.text
    body = res.json()
    # 수동 환율은 받은 자동 환율이 없어도 바로 견적 가능: 1480 × 1.005 = 1487.40
    assert body["rate"]["available"] is True and body["rate"]["base_rate"] == 1480 and body["rate"]["applied_rate"] == 1487.4
    # 100 USDT → 148,740원 + 수수료 2% 2,975원 → 입금 151,715원 (올림)
    assert body["example"] == {"usdt": 100, "converted_krw": 148740, "fee_krw": 2975, "total_krw": 151715}

    history = client.get(URL + "/history", headers=admin_headers).json()
    assert history["total"] == 2
    latest, first = history["items"]
    assert latest["reason"] == "수동 환율로 전환" and latest["changes"] == ["환율 방식", "수동 환율"]
    assert latest["old_value"]["rate_mode"] == "AUTO" and latest["new_value"]["manual_rate"] == 1480
    assert set(first["changes"]) >= {"사용 여부", "이용 대상", "입금 계좌", "수수료율", "1회 최대", "하루 최대", "안내 문구"}
    assert first["admin_email"]


def test_auto_rate_status(client, admin_headers):  # noqa: F811
    _add_rate(1460, minutes_ago=50)
    _add_rate(1470, minutes_ago=1)
    rate = client.get(URL, headers=admin_headers).json()["rate"]
    assert rate["mode"] == "AUTO" and rate["base_rate"] == 1470 and rate["applied_rate"] == 1477.35
    assert rate["available"] is True and rate["auto"]["stale"] is False

    # 30분 주기라 35분 전 값은 아직 쓴다
    run_sql("delete from core.fx_rates")
    _add_rate(1470, minutes_ago=35)
    assert client.get(URL, headers=admin_headers).json()["rate"]["available"] is True

    # 40분 넘게 갱신되지 않으면 견적을 막는다
    run_sql("delete from core.fx_rates")
    _add_rate(1470, minutes_ago=41)
    rate = client.get(URL, headers=admin_headers).json()["rate"]
    assert rate["available"] is False and rate["auto"]["stale"] is True and rate["base_rate"] == 1470


def test_refresh_rate_now(client, admin_headers, upbit):  # noqa: F811
    res = client.post("/api/v1/admin/krw-deposit/rate/refresh", headers=admin_headers)
    assert res.status_code == 200, res.text
    assert res.json()["rate"]["base_rate"] == 1470.5 and res.json()["rate"]["available"] is True
    assert upbit["calls"] == 1

    upbit["status"] = 500
    res = client.post("/api/v1/admin/krw-deposit/rate/refresh", headers=admin_headers)
    assert res.status_code == 502 and res.json()["error_code"] == "fx_rate_unavailable"
    assert run_sql("select count(*) n from core.fx_rates")[0]["n"] == 1


def test_worker_collect_saves_and_prunes(db, upbit):
    from app import db as app_db

    run_sql("insert into core.fx_rates (source, rate, fetched_at) values ('UPBIT', 1400, now() - interval '40 days')")

    async def go():
        app_db.get_engine()
        try:
            return await krw_deposit.collect(app_db._sessionmaker)
        finally:
            await app_db.dispose_engine()

    result = asyncio.run(go())
    assert result == {"rate": 1470.5, "deleted": 1}
    rows = run_sql("select rate from core.fx_rates")
    assert [r["rate"] for r in rows] == [Decimal("1470.5000")]


@pytest.mark.parametrize(
    ("usdt", "rate", "fee", "unit", "expected"),
    [
        ("100", "1477.35", 0, 1, {"converted_krw": 147735, "fee_krw": 0, "total_krw": 147735}),
        ("100", "1477.35", 2, 1, {"converted_krw": 147735, "fee_krw": 2955, "total_krw": 150690}),
        ("10.01", "1477.35", 1.5, 1, {"converted_krw": 14789, "fee_krw": 222, "total_krw": 15011}),
        ("10.01", "1477.35", 1.5, 100, {"converted_krw": 14878, "fee_krw": 222, "total_krw": 15100}),
    ],
)
def test_calc_quote(usdt, rate, fee, unit, expected):
    assert krw_deposit.calc_quote(Decimal(usdt), Decimal(rate), fee, unit) == expected

