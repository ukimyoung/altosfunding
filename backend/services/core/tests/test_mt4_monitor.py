"""Worker MT4 연결 확인: 실패 즉시 알림, 장애 지속 중 중복 억제·재알림, 복구 알림."""

import asyncio
import json
from datetime import UTC, datetime, timedelta

import pytest

from app.config import settings
from app.services import mt4, mt4_monitor
from tests.conftest import run_sql

T0 = datetime(2026, 12, 3, 14, 0, tzinfo=UTC)
TO = ["ukimyoung@naver.com", "ukimyoung@gmail.com", "support@altosfunding.com"]


@pytest.fixture
def setup(db, monkeypatch, sent_emails):
    run_sql("delete from core.platform_config where scope = 'MONITOR'")
    monkeypatch.setattr(settings, "mt4_demo_base_url", "https://demo.example.com")
    monkeypatch.setattr(settings, "mt4_demo_api_key", "k")
    monkeypatch.setattr(settings, "mt4_live_base_url", "https://live.example.com")
    monkeypatch.setattr(settings, "mt4_live_api_key", "k")
    monkeypatch.setattr(settings, "mt4_alert_emails", ", ".join(TO))
    monkeypatch.setattr(settings, "mt4_alert_repeat_minutes", 60)
    return sent_emails


def _check(now, demo=None, live=None):
    from app import db

    db.get_engine()

    async def go():
        return await mt4_monitor.check(db._sessionmaker, now=now, results={mt4.DEMO: demo, mt4.LIVE: live})

    return asyncio.run(go())


def _down(status=None):
    return mt4.Mt4Error("server_time", "ConnectTimeout" if status is None else "Unauthorized", status)


def test_failure_alerts_once_repeats_hourly_and_recovers(setup):
    sent = setup
    run_sql("delete from core.email_logs where template_id like 'mt4_connection_%'")
    assert _check(T0) == {"demo": "OK", "live": "OK"}
    assert sent == []

    # 1회 실패 즉시 3개 주소로 한국어 메일
    assert _check(T0 + timedelta(minutes=1), live=_down()) == {"demo": "OK", "live": "실패 응답 없음"}
    assert sorted(m["email"] for m in sent) == sorted(TO)
    assert all(m["purpose"] == "mt4_connection_failed" for m in sent)
    assert "[장애] MT4 연결 실패: 펀디드 서버 (MT4 live) (발생)" in sent[0]["subject"]

    # 장애가 이어져도 1시간 안에는 다시 보내지 않는다
    sent.clear()
    for m in range(2, 61):
        _check(T0 + timedelta(minutes=m), live=_down(503))
    assert sent == []

    # 1시간이 지나면 '지속' 메일 한 번
    _check(T0 + timedelta(minutes=61), live=_down(503))
    assert len(sent) == 3 and "(1시간 지속)" in sent[0]["subject"]

    # 복구 메일 한 번, 이후 정상에는 메일 없음
    sent.clear()
    _check(T0 + timedelta(minutes=75))
    assert len(sent) == 3 and all(m["purpose"] == "mt4_connection_recovered" for m in sent)
    assert "[복구] MT4 연결 복구: 펀디드 서버 (MT4 live) (장애 1시간 14분)" in sent[0]["subject"]
    sent.clear()
    _check(T0 + timedelta(minutes=76))
    assert sent == []

    logs = run_sql("select count(*) as n from core.email_logs where template_id like 'mt4_connection_%'")
    assert logs[0]["n"] == 9


def test_no_recipients_records_state_only(setup, monkeypatch):
    sent = setup
    monkeypatch.setattr(settings, "mt4_alert_emails", "")
    _check(T0, demo=_down(401))
    _check(T0 + timedelta(minutes=5))
    assert sent == []
    state = run_sql("select value from core.platform_config where scope = 'MONITOR' and key = 'mt4_connection'")
    assert json.loads(state[0]["value"])["demo"]["status"] == "OK"


def test_unconfigured_server_skipped(setup, monkeypatch):
    monkeypatch.setattr(settings, "mt4_live_api_key", "")
    from app import db

    db.get_engine()

    async def go():
        return await mt4_monitor.check(db._sessionmaker, now=T0, results={mt4.DEMO: None})

    assert asyncio.run(go()) == {"demo": "OK", "live": "미설정"}


def test_failed_mail_renders_details():
    from app.services import email_templates

    mail = email_templates.render_default(
        "mt4_connection_failed", "ko",
        {"server": "펀디드 서버 (MT4 live)", "base_url": "https://live.example.com", "environment": "운영",
         "status_text": "발생", "failed_at": "2026-12-03 23:01:00 KST", "checked_at": "2026-12-03 23:01:00 KST",
         "duration": "1분 미만", "error_message": "MT4 server_time 실패 (HTTP -): ConnectTimeout", "repeat_minutes": 60},
    )
    assert "ConnectTimeout" in mail.html and "https://live.example.com" in mail.html and "60분마다" in mail.text
