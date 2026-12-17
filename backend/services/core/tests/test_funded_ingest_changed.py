"""펀디드 계좌 누적 대비 (2026-12-17 사용자 결정): 1분 수집은 잔고 값이 바뀐 계좌만 거래 내역(orders/all)을 받는다.

- 잔고·평가금액·증거금·크레딧이 지난번 거래 내역을 받을 때와 같으면 잔고만 저장하고 last_synced_at을 지금으로 남긴다.
- 거래일 마감(MT4 서버 자정) 뒤 첫 수집은 모든 계좌를 받는다.
- 잔고 일괄 조회가 실패하면 예전처럼 전부 받는다.
"""

from datetime import UTC, datetime, timedelta

import pytest

from app.config import settings
from app.services import mt4_ingest
from tests.conftest import run_sql
from tests.test_admin_users import admin_headers  # noqa: F401
from tests.test_challenge_orders import POOL_START, buyer, fake_mt4, round_  # noqa: F401
from tests.test_login import member  # noqa: F401
from tests.test_mt4_ingest import _bal, _ingest, _order, _sync, active, broker  # noqa: F401

A, B = POOL_START, POOL_START + 1


@pytest.fixture
def funded(active, monkeypatch):  # noqa: F811
    monkeypatch.setattr(settings, "mt4_ingest_changed_only", True)
    run_sql("update core.trading_accounts set tier = 'FUNDED'")
    return active


def _orders_calls(broker, login=None):  # noqa: F811
    return [p for p in broker.paths if p.endswith("/orders/all") and (login is None or f"/{login}/" in p)]


def test_only_changed_accounts_fetch_orders(funded, broker):  # noqa: F811
    broker.orders[A] = [_order(1, "Buy", close=None, profit=5)]
    broker.balances[A] = _bal(A, 100000, 100005)
    broker.balances[B] = _bal(B, 100000, 100000)

    assert _ingest()["ok"] == 2  # 처음: 모두 받는다
    assert len(_orders_calls(broker)) == 2
    assert _sync(funded[A])["last_balance_key"]

    broker.paths.clear()
    result = _ingest()
    assert result["unchanged"] == 2 and result["ok"] == 0
    assert not _orders_calls(broker)  # 거래 없음: orders/all 안 부름
    assert broker.paths.count("/api/mt4/accounts/balances") == 1
    before = _sync(funded[B])["last_synced_at"]

    broker.paths.clear()
    broker.balances[A] = _bal(A, 100000, 100011)  # 열린 포지션 손익 변화
    result = _ingest()
    assert result["ok"] == 1 and result["unchanged"] == 1
    assert len(_orders_calls(broker, A)) == 1 and not _orders_calls(broker, B)
    # 거래가 없던 계좌도 '지금까지 받음'으로 남는다 (출금 점검이 기다리지 않게), 잔고는 저장
    assert _sync(funded[B])["last_synced_at"] > before
    assert float(run_sql("select equity from core.trading_accounts where mt4_login = $1", A)[0]["equity"]) == 100011


def test_first_ingest_after_day_close_fetches_everyone(funded, broker):  # noqa: F811
    broker.balances[A] = _bal(A, 100000, 100000)
    broker.balances[B] = _bal(B, 100000, 100000)
    _ingest()
    # 마지막 수집이 전 거래일 → 마감 뒤 첫 수집: 잔고가 그대로여도 전체
    run_sql("update core.trading_account_sync set last_synced_at = now() - interval '2 days'")
    broker.paths.clear()
    assert _ingest()["ok"] == 2
    assert len(_orders_calls(broker)) == 2
    broker.paths.clear()
    assert _ingest().get("unchanged") == 2


def test_bulk_failure_fetches_everyone(funded, broker):  # noqa: F811
    broker.balances[A] = _bal(A, 100000, 100000)
    broker.balances[B] = _bal(B, 100000, 100000)
    _ingest()
    broker.bulk_fails = True
    broker.paths.clear()
    assert _ingest()["ok"] == 2
    assert len(_orders_calls(broker)) == 2


def test_last_close_point_is_server_midnight():
    now = datetime(2026, 12, 17, 21, 59, tzinfo=UTC)  # Athens 23:59 (겨울 UTC+2)
    assert mt4_ingest.last_close_point(now) == datetime(2026, 12, 16, 22, 0, tzinfo=UTC)
    assert mt4_ingest.last_close_point(now + timedelta(minutes=2)) == datetime(2026, 12, 17, 22, 0, tzinfo=UTC)


def test_balance_key_ignores_number_format():
    assert mt4_ingest.balance_key({"balance": 100, "equity": "100.0", "margin": 0, "credit": None}) == \
        mt4_ingest.balance_key({"balance": "100.00", "equity": 100, "margin": "0.0"})
    assert mt4_ingest.balance_key({"balance": 100}) is None
