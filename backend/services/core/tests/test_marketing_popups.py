"""마케팅 팝업: 기존 서버와 같은 API + 게시 기간·언어 (2026-12-08)."""

from datetime import UTC, datetime, timedelta
from urllib.parse import urlparse

from tests.conftest import run_sql
from tests.test_catalog import admin  # noqa: F401
from tests.test_login import member  # noqa: F401

ADMIN = "/api/v1/admin/marketing-popups"
ACTIVE = "/api/v1/marketing-popups/active"
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64


def _create(client, admin, title="Event", image=PNG, **form):  # noqa: F811
    data = {"title": title, "exposure_location": "ALL", "status": "PUBLISHED", "landing_url": "https://altosfunding.com/e", **form}
    res = client.post(ADMIN, headers=admin, data=data, files={"image": ("a.png", image, "image/png")})
    return res


def _ids(res):
    assert res.status_code == 200, res.text
    return [p["id"] for p in res.json()]


def test_crud_reorder_and_image(client, admin):  # noqa: F811
    res = _create(client, admin, status="DRAFT", exposure_location="BEFORE_LOGIN")
    assert res.status_code == 201, res.text
    a = res.json()
    assert a["language"] == "ALL" and a["display_state"] == "DRAFT" and a["start_at"] is None
    img = client.get(urlparse(a["image_url"]).path)
    assert img.status_code == 200 and img.content == PNG

    b = _create(client, admin, title="Second").json()
    # 같은 순서(0)면 최근 등록 먼저 (기존과 같음)
    assert _ids(client.get(ADMIN, headers=admin)) == [b["id"], a["id"]]

    res = client.patch(f"{ADMIN}/reorder", headers=admin, json=[{"id": a["id"], "display_order": 0}, {"id": b["id"], "display_order": 1}, {"id": 999, "display_order": 2}])
    assert res.status_code == 200
    assert _ids(client.get(ADMIN, headers=admin)) == [a["id"], b["id"]]

    res = client.put(f"{ADMIN}/{a['id']}", headers=admin, json={"title": "Renamed", "status": "PUBLISHED", "language": "ko"})
    assert res.status_code == 200, res.text
    assert (res.json()["title"], res.json()["language"], res.json()["landing_url"]) == ("Renamed", "ko", "https://altosfunding.com/e")
    assert client.put(f"{ADMIN}/999", headers=admin, json={"title": "x"}).status_code == 404

    assert client.delete(f"{ADMIN}/{a['id']}", headers=admin).status_code == 204
    assert client.delete(f"{ADMIN}/{a['id']}", headers=admin).status_code == 404
    assert run_sql("select count(*) n from core.uploaded_files")[0]["n"] == 1  # 지운 팝업의 이미지도 지움


def test_validation(client, admin):  # noqa: F811
    assert _create(client, admin, image=b"<svg></svg>").status_code == 415
    gif = b"GIF89a" + b"\x00" * 16
    assert _create(client, admin, image=gif).status_code == 415  # JPG·PNG만
    assert _create(client, admin, landing_url="javascript:alert(1)").status_code == 422
    assert _create(client, admin, title="x" * 101).status_code == 422
    assert _create(client, admin, language="ja").status_code == 422
    res = _create(client, admin, start_at="2026-12-10T00:00:00+09:00", end_at="2026-12-09T00:00:00+09:00")
    assert res.status_code == 422 and res.json()["error_code"] == "invalid_period"
    assert _create(client, admin, start_at="2026-12-10T00:00:00").status_code == 422  # 시간대 없음
    p = _create(client, admin, start_at="2026-12-10T00:00:00+09:00").json()
    res = client.put(f"{ADMIN}/{p['id']}", headers=admin, json={"end_at": "2026-12-09T00:00:00+09:00"})
    assert res.status_code == 422


def test_active_filters_location_language_period(client, admin):  # noqa: F811
    now = datetime.now(UTC)
    iso = lambda d: d.isoformat()  # noqa: E731
    both = _create(client, admin, title="both").json()
    before = _create(client, admin, title="before", exposure_location="BEFORE_LOGIN").json()
    after_ko = _create(client, admin, title="after ko", exposure_location="AFTER_LOGIN", language="ko").json()
    en_only = _create(client, admin, title="en", language="en").json()
    _create(client, admin, title="draft", status="DRAFT")
    future = _create(client, admin, title="future", start_at=iso(now + timedelta(days=1))).json()
    past = _create(client, admin, title="past", end_at=iso(now - timedelta(minutes=1))).json()
    running = _create(client, admin, title="running", start_at=iso(now - timedelta(days=1)), end_at=iso(now + timedelta(days=1))).json()

    states = {p["title"]: p["display_state"] for p in client.get(ADMIN, headers=admin).json()}
    assert (states["future"], states["past"], states["running"], states["draft"]) == ("SCHEDULED", "EXPIRED", "ACTIVE", "DRAFT")

    ids = set(_ids(client.get(ACTIVE, params={"location": "BEFORE_LOGIN", "lang": "en"})))
    assert ids == {both["id"], before["id"], en_only["id"], running["id"]}
    ids = set(_ids(client.get(ACTIVE, params={"location": "AFTER_LOGIN", "lang": "ko"})))
    assert ids == {both["id"], after_ko["id"], running["id"]}
    # lang 없으면 en (기존 웹 호출과 호환)
    assert en_only["id"] in _ids(client.get(ACTIVE, params={"location": "AFTER_LOGIN"}))

    # 기간을 지우면 바로 보인다
    res = client.put(f"{ADMIN}/{future['id']}", headers=admin, json={"start_at": None})
    assert res.status_code == 200 and res.json()["display_state"] == "ACTIVE"
    assert client.put(f"{ADMIN}/{past['id']}", headers=admin, json={"end_at": None}).json()["display_state"] == "ACTIVE"


def test_member_cannot_manage(client, member):  # noqa: F811
    from tests.test_login import _login, EMAIL

    headers = {"Authorization": f"Bearer {_login(client, email=EMAIL).json()['access_token']}"}
    assert client.get(ADMIN, headers=headers).status_code in (401, 403)
