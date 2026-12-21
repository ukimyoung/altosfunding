"""제휴 회원 자동 사전가입 (가져오기 성공 직후 Worker, 백오피스 스위치)."""

from app.services import partner_auto_preregister, partner_preregister
from tests.conftest import run_sql
from tests.test_admin_users import admin_headers  # noqa: F401
from tests.test_login import member  # noqa: F401
from tests.test_partner_sync import BASE, _work, mock_api  # noqa: F401

AUTO = f"{BASE}/auto-preregister"


def _switch(client, headers, enabled: bool, reason: str = "운영 자동화"):
    res = client.put(AUTO, json={"enabled": enabled, "reason": reason}, headers=headers)
    assert res.status_code == 200, res.text
    return res.json()


def _sync(client, headers):
    res = client.post(f"{BASE}/sync", json={"mode": "INCREMENTAL"}, headers=headers)
    assert res.status_code == 200, res.text
    _work()
    return client.get(f"{BASE}/sync-runs/{res.json()['id']}", headers=headers).json()


def _accounts() -> dict[str, dict]:
    rows = run_sql(
        "select partner_member_id, pre_registered_at, pre_registered_by, activated_at, status"
        " from core.users where partner_member_id is not null"
    )
    return {r["partner_member_id"]: r for r in rows}


def test_switch_defaults_off_and_needs_reason(client, admin_headers, mock_api):  # noqa: F811
    assert client.get(AUTO, headers=admin_headers).json() == {"enabled": False, "pending_count": 0}

    run = _sync(client, admin_headers)
    assert run["status"] == "SUCCEEDED" and run["preregister_status"] is None
    assert _accounts() == {}  # 꺼져 있으면 계정을 만들지 않는다
    # mock 25명 중 이메일 없음 1명·deleted 1명 제외
    assert client.get(AUTO, headers=admin_headers).json() == {"enabled": False, "pending_count": 23}
    assert client.get(f"{BASE}/sync", headers=admin_headers).json()["auto_preregister_enabled"] is False

    res = client.put(AUTO, json={"enabled": True, "reason": "  "}, headers=admin_headers)
    assert (res.status_code, res.json()["error_code"]) == (422, "reason_required")
    assert client.put(AUTO, json={"enabled": True}, headers=admin_headers).status_code == 422

    assert _switch(client, admin_headers, True)["enabled"] is True
    _switch(client, admin_headers, True, "같은 값")  # 바뀐 것이 없으면 이력을 남기지 않는다
    _switch(client, admin_headers, False, "잠시 끔")
    history = client.get(f"{AUTO}/history", headers=admin_headers).json()
    assert history["total"] == 2
    assert [(h["old_enabled"], h["new_enabled"], h["reason"]) for h in history["items"]] == [
        (True, False, "잠시 끔"),
        (False, True, "운영 자동화"),
    ]
    assert history["items"][0]["admin_email"]


def test_creates_accounts_after_successful_sync(client, admin_headers, mock_api, sent_emails):  # noqa: F811
    _switch(client, admin_headers, True)
    before = len(sent_emails)

    run = _sync(client, admin_headers)
    assert run["preregister_status"] == "SUCCEEDED"
    assert (run["preregister_created"], run["preregister_failed"], run["preregister_remaining"]) == (23, 0, 0)
    assert run["preregister_finished_at"] is not None

    accounts = _accounts()
    assert len(accounts) == 23
    deleted = run_sql("select member_id from core.partner_members where status = 'deleted'")[0]["member_id"]
    no_email = run_sql("select member_id from core.partner_members where email is null")[0]["member_id"]
    assert deleted not in accounts and no_email not in accounts
    suspended = run_sql("select member_id from core.partner_members where status = 'suspended'")[0]["member_id"]
    assert accounts[suspended]["status"] == "ACTIVE"  # 제휴사 상태로 막지 않는다
    for acc in accounts.values():
        assert acc["pre_registered_at"] is not None and acc["pre_registered_by"] is None and acc["activated_at"] is None
    assert len(sent_emails) == before  # 메일 없음

    items = client.get(BASE, params={"account": "pending", "size": 100}, headers=admin_headers).json()["items"]
    assert len(items) == 23 and all(i["pre_registered_auto"] for i in items)

    # 다음 회차: 새 대상이 없으면 0명
    again = _sync(client, admin_headers)
    assert (again["preregister_status"], again["preregister_created"], again["preregister_remaining"]) == ("SUCCEEDED", 0, 0)
    assert len(_accounts()) == 23


def test_manual_button_still_marks_admin(client, admin_headers, mock_api):  # noqa: F811
    _sync(client, admin_headers)  # 꺼진 상태로 가져오기만
    res = client.post(f"{BASE}/pre-register", json={"member_ids": ["mock001"]}, headers=admin_headers)
    assert res.json()["created"] == ["mock001"], res.json()
    assert _accounts()["mock001"]["pre_registered_by"] is not None
    item = client.get(BASE, params={"keyword": "mock001"}, headers=admin_headers).json()["items"][0]
    assert item["pre_registered_auto"] is False

    _switch(client, admin_headers, True)
    run = _sync(client, admin_headers)
    assert run["preregister_created"] == 22  # 이미 있는 mock001은 대상이 아님


def test_batches_continue_and_failures_are_isolated(client, admin_headers, mock_api, monkeypatch):  # noqa: F811
    monkeypatch.setattr(partner_auto_preregister, "BATCH_SIZE", 4)
    monkeypatch.setattr(partner_auto_preregister, "MAX_PER_JOB", 10)
    original = partner_preregister.register_one

    async def flaky(session, member_id, actor_id, now, result):
        await original(session, member_id, actor_id, now, result)
        if member_id == "mock002":
            raise RuntimeError("boom")  # 계정을 만든 뒤 오류 → 그 회원만 되돌린다

    monkeypatch.setattr(partner_preregister, "register_one", flaky)
    _switch(client, admin_headers, True)

    run = _sync(client, admin_headers)
    assert run["preregister_status"] == "SUCCEEDED"
    assert (run["preregister_created"], run["preregister_failed"], run["preregister_remaining"]) == (22, 1, 1)
    assert [f["member_id"] for f in run["preregister_failures"]] == ["mock002"]
    accounts = _accounts()
    assert len(accounts) == 22 and "mock002" not in accounts
    jobs = run_sql(
        "select status, count(*) n from core.jobs where kind = $1 group by status", partner_auto_preregister.JOB_KIND
    )
    assert [(j["status"], j["n"]) for j in jobs] == [("SUCCEEDED", 3)]  # 10명씩 이어서 3번

    # 오류가 풀리면 다음 회차에 다시 시도한다
    monkeypatch.setattr(partner_preregister, "register_one", original)
    again = _sync(client, admin_headers)
    assert (again["preregister_created"], again["preregister_remaining"]) == (1, 0)


def test_switch_off_after_queue_stops(client, admin_headers, mock_api):  # noqa: F811
    import asyncio

    from app import db
    from app.services import partner_sync

    _switch(client, admin_headers, True)
    run_id = client.post(f"{BASE}/sync", json={"mode": "INCREMENTAL"}, headers=admin_headers).json()["id"]
    db.get_engine()

    async def sync_only():  # 가져오기만 끝내고 사전가입 작업을 넣어 둔다
        async with db._sessionmaker() as session:
            await partner_sync.run(session, run_id)
            assert await partner_auto_preregister.enqueue_after_sync(session, run_id)
            await session.commit()

    asyncio.run(sync_only())
    _switch(client, admin_headers, False, "중지")
    _work()
    run = client.get(f"{BASE}/sync-runs/{run_id}", headers=admin_headers).json()
    assert (run["preregister_status"], run["preregister_created"]) == ("SUCCEEDED", 0)
    assert run["preregister_failures"] == [{"member_id": "-", "reason": "switched_off"}]
    assert _accounts() == {}
