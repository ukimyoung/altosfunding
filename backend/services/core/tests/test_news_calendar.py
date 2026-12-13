"""펀디드 뉴스 거래 점검 1단계: 뉴스 발표 일정 (2026-12-14 사용자 결정).

Forex Factory 주간 내보내기 파일(JSON·XML)을 관리자가 올리고, 매주 확인한다.
아래 JSON 행은 2026-12-13 주 실제 내보내기(nfs.faireconomy.media/ff_calendar_thisweek.json)에서 골랐다.
"""

import json

from app.services.news_calendar import symbol_base, week_start_of
from tests.conftest import run_sql
from tests.test_admin_users import admin_headers  # noqa: F401
from tests.test_login import member  # noqa: F401

BASE = "/api/v1/admin/news"

ROWS = [
    {"title": "BusinessNZ Services Index", "country": "NZD", "date": "2026-12-13T16:30:00-05:00", "impact": "Low"},
    {"title": "CPI m/m", "country": "CAD", "date": "2026-12-14T08:30:00-05:00", "impact": "High"},
    {"title": "Median CPI y/y", "country": "CAD", "date": "2026-12-14T08:30:00-05:00", "impact": "High"},
    {"title": "Common CPI y/y", "country": "CAD", "date": "2026-12-14T08:30:00-05:00", "impact": "Medium"},
    {"title": "Unemployment Rate", "country": "CNY", "date": "2026-12-14T21:00:00-05:00", "impact": "Low"},
    {"title": "Unemployment Rate", "country": "GBP", "date": "2026-12-15T02:00:00-05:00", "impact": "High"},
    {"title": "CPI y/y", "country": "GBP", "date": "2026-12-16T02:00:00-05:00", "impact": "High"},
    {"title": "Retail Sales m/m", "country": "USD", "date": "2026-12-16T08:30:00-05:00", "impact": "High"},
    {"title": "Crude Oil Inventories", "country": "USD", "date": "2026-12-16T10:30:00-05:00", "impact": "Low"},
    {"title": "GDP q/q", "country": "NZD", "date": "2026-12-16T16:45:00-05:00", "impact": "High"},
    {"title": "Employment Change", "country": "AUD", "date": "2026-12-16T19:30:00-05:00", "impact": "High"},
    {"title": "Unemployment Rate", "country": "AUD", "date": "2026-12-16T19:30:00-05:00", "impact": "High"},
    {"title": "MPC Official Bank Rate Votes", "country": "GBP", "date": "2026-12-17T07:00:00-05:00", "impact": "High"},
    {"title": "Official Bank Rate", "country": "GBP", "date": "2026-12-17T07:00:00-05:00", "impact": "High"},
    {"title": "Main Refinancing Rate", "country": "EUR", "date": "2026-12-17T08:15:00-05:00", "impact": "High"},
]
RESTRICTED = 9  # CAD CPI m/m, GBP CPI y/y, 원유 재고, NZD GDP, AUD 고용·실업률, BOE 금리·투표, ECB 금리
REFERENCE = 3  # 대상 아닌 High: CAD Median CPI, GBP 실업률, 미국 소매판매

XML = """<?xml version="1.0" encoding="windows-1252"?>
<weeklyevents>
<event><title>CPI m/m</title><country>CAD</country><date><![CDATA[12-14-2026]]></date><time><![CDATA[1:30pm]]></time>
<impact><![CDATA[High]]></impact><forecast/><previous/><url><![CDATA[https://www.forexfactory.com/calendar/1-ca-cpi]]></url></event>
<event><title>Official Bank Rate</title><country>GBP</country><date><![CDATA[12-17-2026]]></date><time><![CDATA[Tentative]]></time>
<impact><![CDATA[High]]></impact></event>
<event><title>Tankan Manufacturing Index</title><country>JPY</country><date><![CDATA[12-13-2026]]></date><time><![CDATA[11:50pm]]></time>
<impact><![CDATA[Low]]></impact></event>
</weeklyevents>"""


def _upload(client, headers, rows=None, *, dry_run=False, raw: bytes | None = None, name="ff_calendar_thisweek.json"):
    content = raw if raw is not None else json.dumps(rows if rows is not None else ROWS).encode()
    return client.post(
        f"{BASE}/imports", headers=headers, files={"file": (name, content, "application/json")},
        data={"dry_run": "true" if dry_run else "false"},
    )


def test_helpers():
    from datetime import UTC, date, datetime

    assert symbol_base("XAUUSD.ao") == "XAUUSD"
    assert symbol_base("hk50.f.ao") == "HK50"
    assert symbol_base("BTCUSD") == "BTCUSD"
    # 뉴욕 시간 일요일 시작: 일요일 오후 4시 30분(뉴욕) = 월요일 06:30 KST
    assert week_start_of(datetime(2026, 12, 13, 21, 30, tzinfo=UTC)) == date(2026, 12, 13)
    # 토요일 23시(뉴욕) = 일요일 04시 UTC → 아직 지난주
    assert week_start_of(datetime(2026, 12, 20, 4, 0, tzinfo=UTC)) == date(2026, 12, 13)
    assert week_start_of(datetime(2026, 12, 20, 5, 0, tzinfo=UTC)) == date(2026, 12, 20)


def test_seed_lists(client, admin_headers):  # noqa: F811
    scopes = client.get(f"{BASE}/scopes", headers=admin_headers).json()
    assert [s["code"] for s in scopes] == ["USD", "EUR", "GBP", "CAD", "AUD", "NZD", "CHF", "OIL"]
    types = client.get(f"{BASE}/event-types", headers=admin_headers).json()
    assert len(types) == 32 and all(t["is_active"] and t["aliases"] for t in types)
    nfp = next(t for t in types if t["code"] == "US_NFP")
    assert nfp["aliases"][0]["title"] == "Non-Farm Employment Change"
    symbols = client.get(f"{BASE}/symbols", headers=admin_headers).json()
    mapped = {s["symbol_base"]: s["scope_codes"] for s in symbols["items"]}
    assert mapped["EURUSD"] == ["EUR", "USD"] and mapped["XAUUSD"] == ["USD"] and mapped["WTI_OIL"] == ["OIL"]
    assert mapped["XAGUSD"] == [] and mapped["USCASH1"] == ["USD"]
    assert symbols["unmapped"] == []
    assert client.get(f"{BASE}/settings", headers=admin_headers).json() == {"before_seconds": 300, "after_seconds": 300}


def test_preview_then_apply(client, admin_headers):  # noqa: F811
    preview = _upload(client, admin_headers, dry_run=True)
    assert preview.status_code == 200, preview.text
    body = preview.json()
    assert body["dry_run"] and body["import_id"] is None
    assert body["week_start"] == "2026-12-13" and body["week_end"] == "2026-12-19"
    assert body["restricted_rows"] == RESTRICTED and body["reference_rows"] == REFERENCE
    assert body["counts"]["NEW"] == RESTRICTED + REFERENCE
    assert body["items"][0]["restricted"] and body["items"][-1]["restricted"] is False
    assert run_sql("select count(*) from core.news_events")[0]["count"] == 0

    res = _upload(client, admin_headers)
    assert res.status_code == 200, res.text
    assert res.json()["import_id"]
    events = client.get(
        f"{BASE}/events", headers=admin_headers,
        params={"date_from": "2026-12-13T00:00:00Z", "date_to": "2026-12-21T00:00:00Z"},
    ).json()
    assert events["total"] == RESTRICTED
    cpi = next(e for e in events["items"] if e["event_type_code"] == "CA_CPI_MM")
    assert cpi["scheduled_at"].startswith("2026-12-14T13:30:00")  # 08:30 뉴욕(EST) = 13:30 UTC
    assert cpi["scope_code"] == "CAD" and cpi["source"] == "FOREX_FACTORY" and not cpi["manual_override"]
    oil = next(e for e in events["items"] if e["event_type_code"] == "US_CRUDE_INVENTORIES")
    assert oil["impact"] == "Low" and oil["scope_code"] == "OIL"  # 중요도와 상관없이 대상 지표면 제한
    all_events = client.get(
        f"{BASE}/events", headers=admin_headers,
        params={"date_from": "2026-12-13T00:00:00Z", "date_to": "2026-12-21T00:00:00Z", "restricted_only": "false"},
    ).json()
    assert all_events["total"] == RESTRICTED + REFERENCE

    weeks = client.get(f"{BASE}/weeks", headers=admin_headers, params={"date_from": "2026-12-13", "date_to": "2026-12-19"}).json()
    assert weeks == [{**weeks[0], "week_start": "2026-12-13", "restricted_events": RESTRICTED, "confirmed_at": None}]
    assert weeks[0]["last_import_id"] == res.json()["import_id"]

    # 같은 파일을 다시 올리면 바뀐 것 없음
    again = _upload(client, admin_headers).json()
    assert again["counts"]["UNCHANGED"] == RESTRICTED + REFERENCE and again["counts"]["NEW"] == 0
    assert client.get(f"{BASE}/imports", headers=admin_headers).json()["total"] == 2


def test_reupload_changes_and_confirmation(client, admin_headers):  # noqa: F811
    assert _upload(client, admin_headers).status_code == 200
    ok = client.post(f"{BASE}/weeks/2026-12-13/confirm", headers=admin_headers, json={"note": "공식 일정과 대조함"})
    assert ok.status_code == 200, ok.text
    assert ok.json()["confirmed_at"] and ok.json()["note"] == "공식 일정과 대조함"

    rows = [dict(r) for r in ROWS if r["title"] != "Main Refinancing Rate"]
    for r in rows:
        if r["title"] == "CPI m/m":
            r["date"] = "2026-12-14T09:30:00-05:00"
    preview = _upload(client, admin_headers, rows, dry_run=True).json()
    assert preview["counts"]["TIME_CHANGED"] == 1 and preview["counts"]["CANCELLED"] == 1
    assert preview["unconfirms_week"] is True
    changed = next(i for i in preview["items"] if i["action"] == "TIME_CHANGED")
    assert changed["previous_scheduled_at"].startswith("2026-12-14T13:30") and changed["scheduled_at"].startswith("2026-12-14T14:30")

    assert _upload(client, admin_headers, rows).status_code == 200
    week = client.get(f"{BASE}/weeks", headers=admin_headers, params={"date_from": "2026-12-13", "date_to": "2026-12-13"}).json()[0]
    assert week["confirmed_at"] is None and week["restricted_events"] == RESTRICTED - 1
    ecb = run_sql("select id, status from core.news_events where title = 'Main Refinancing Rate'")[0]
    assert ecb["status"] == "CANCELLED"
    history = client.get(f"{BASE}/events/{ecb['id']}/history", headers=admin_headers).json()
    assert [h["action"] for h in history] == ["CANCELLED", "CREATED"] and history[0]["reason"] == "올린 파일에 없음"

    # 다시 나타나면 RESTORED
    restored = _upload(client, admin_headers).json()
    assert restored["counts"]["RESTORED"] == 1 and restored["counts"]["TIME_CHANGED"] == 1


def test_manual_edit_is_kept_on_reupload(client, admin_headers):  # noqa: F811
    assert _upload(client, admin_headers).status_code == 200
    cpi_id = run_sql("select id from core.news_events where title = 'CPI m/m' and country = 'CAD'")[0]["id"]
    no_reason = client.patch(f"{BASE}/events/{cpi_id}", headers=admin_headers, json={"scheduled_at": "2026-12-14T13:45:00Z", "reason": " "})
    assert no_reason.json()["error_code"] == "reason_required"
    res = client.patch(f"{BASE}/events/{cpi_id}", headers=admin_headers, json={"scheduled_at": "2026-12-14T13:45:00Z", "reason": "통계청 공지로 변경"})
    assert res.status_code == 200, res.text
    assert res.json()["manual_override"] and res.json()["scheduled_at"].startswith("2026-12-14T13:45")

    again = _upload(client, admin_headers).json()
    assert again["counts"]["KEPT_MANUAL"] == 1
    assert run_sql("select scheduled_at from core.news_events where id = $1", cpi_id)[0]["scheduled_at"].minute == 45
    history = client.get(f"{BASE}/events/{cpi_id}/history", headers=admin_headers).json()
    assert history[0]["action"] == "TIME_CHANGED" and history[0]["reason"] == "통계청 공지로 변경"

    # 취소·직접 추가
    cancel = client.patch(f"{BASE}/events/{cpi_id}", headers=admin_headers, json={"status": "CANCELLED", "reason": "발표 연기"})
    assert cancel.json()["status"] == "CANCELLED"
    types = {t["code"]: t["id"] for t in client.get(f"{BASE}/event-types", headers=admin_headers).json()}
    created = client.post(
        f"{BASE}/events", headers=admin_headers,
        json={"event_type_id": types["CA_CPI_MM"], "scheduled_at": "2026-12-15T13:30:00Z", "reason": "연기된 일정"},
    )
    assert created.status_code == 201, created.text
    assert created.json()["source"] == "ADMIN" and created.json()["week_start"] == "2026-12-13"
    naive = client.post(
        f"{BASE}/events", headers=admin_headers,
        json={"event_type_id": types["CA_CPI_MM"], "scheduled_at": "2026-12-15T13:30:00", "reason": "x"},
    )
    assert naive.json()["error_code"] == "timezone_required"


def test_xml_file(client, admin_headers):  # noqa: F811
    res = _upload(client, admin_headers, raw=XML.encode(), name="ff_calendar_thisweek.xml")
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["file_format"] == "XML" and body["restricted_rows"] == 2 and body["reference_rows"] == 0
    rows = {r["title"]: r for r in run_sql("select title, scheduled_at, time_unknown from core.news_events")}
    assert rows["CPI m/m"]["scheduled_at"].hour == 13 and not rows["CPI m/m"]["time_unknown"]  # XML 시각은 GMT
    assert rows["Official Bank Rate"]["time_unknown"]  # Tentative


def test_bad_files(client, admin_headers):  # noqa: F811
    assert _upload(client, admin_headers, raw=b"hello").json()["error_code"] == "invalid_file"
    assert _upload(client, admin_headers, raw=b"[]").json()["error_code"] == "empty_file"
    two_weeks = ROWS + [{"title": "CPI y/y", "country": "USD", "date": "2026-12-22T08:30:00-05:00", "impact": "High"}]
    assert _upload(client, admin_headers, two_weeks).json()["error_code"] == "multiple_weeks"
    entity = b'<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "b">]><weeklyevents/>'
    assert _upload(client, admin_headers, raw=entity).json()["error_code"] == "invalid_file"
    assert client.post(f"{BASE}/weeks/2026-12-20/confirm", headers=admin_headers, json={}).json()["error_code"] == "week_empty"
    assert client.post(f"{BASE}/weeks/2026-12-14/confirm", headers=admin_headers, json={}).json()["error_code"] == "invalid_week"


def test_event_types_and_symbols(client, admin_headers):  # noqa: F811
    created = client.post(
        f"{BASE}/event-types", headers=admin_headers,
        json={"code": "us_ppi", "scope_code": "USD", "name_ko": "미국 생산자물가지수", "name_en": "PPI m/m",
              "category": "INFLATION", "aliases": [{"country": "usd", "title": "PPI m/m"}]},
    )
    assert created.status_code == 201, created.text
    ppi = created.json()
    assert ppi["code"] == "US_PPI" and ppi["aliases"][0]["country"] == "USD"
    dup = client.post(
        f"{BASE}/event-types", headers=admin_headers,
        json={"code": "US_PPI2", "scope_code": "USD", "name_ko": "x", "name_en": "x", "aliases": [{"country": "USD", "title": "ppi M/M"}]},
    )
    assert dup.json()["error_code"] == "alias_in_use"

    # 새 지표에 연결된 이벤트는 제한 대상이 되고, 지표를 끄면 다시 참고용
    rows = ROWS + [{"title": "PPI m/m", "country": "USD", "date": "2026-12-15T08:30:00-05:00", "impact": "High"}]
    assert _upload(client, admin_headers, rows).json()["restricted_rows"] == RESTRICTED + 1
    off = client.patch(f"{BASE}/event-types/{ppi['id']}", headers=admin_headers, json={"is_active": False})
    assert off.status_code == 200 and off.json()["is_active"] is False
    week = client.get(f"{BASE}/weeks", headers=admin_headers, params={"date_from": "2026-12-13", "date_to": "2026-12-13"}).json()[0]
    assert week["restricted_events"] == RESTRICTED

    saved = client.put(f"{BASE}/symbols/xagusd.ao", headers=admin_headers, json={"scope_codes": ["usd"], "note": "은도 미국 달러 발표에 제한"})
    assert saved.status_code == 200, saved.text
    assert saved.json()["symbol_base"] == "XAGUSD" and saved.json()["scope_codes"] == ["USD"]
    assert client.put(f"{BASE}/symbols/GER40", headers=admin_headers, json={"scope_codes": ["DAX"]}).json()["error_code"] == "invalid_scope"
    assert client.delete(f"{BASE}/symbols/HK50.f.ao", headers=admin_headers).status_code == 204
    assert client.delete(f"{BASE}/symbols/HK50", headers=admin_headers).json()["error_code"] == "symbol_not_found"


def test_settings(client, admin_headers):  # noqa: F811
    no_reason = client.put(f"{BASE}/settings", headers=admin_headers, json={"before_seconds": 120, "after_seconds": 120, "reason": ""})
    assert no_reason.json()["error_code"] == "reason_required"
    bad = client.put(f"{BASE}/settings", headers=admin_headers, json={"before_seconds": -1, "after_seconds": 120, "reason": "x"})
    assert bad.json()["error_code"] == "invalid_window"
    res = client.put(f"{BASE}/settings", headers=admin_headers, json={"before_seconds": 120, "after_seconds": 180, "reason": "정책 변경"})
    assert res.json() == {"before_seconds": 120, "after_seconds": 180}
    history = client.get(f"{BASE}/settings/history", headers=admin_headers).json()
    assert history["total"] == 1 and history["items"][0]["old_value"] == {"before_seconds": 300, "after_seconds": 300}
    assert history["items"][0]["reason"] == "정책 변경"
