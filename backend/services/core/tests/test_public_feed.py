from tests.conftest import run_sql

URL = "/api/v1/public/challenge-passes"


def test_challenge_passes_masked_recent_first(client):
    run_sql(
        "insert into core.challenge_pass_feed (name, passed_at) values"
        " ('Daiv', now() - interval '2 minutes'),"
        " ('Oliver', now() - interval '25 minutes'),"
        " ('Lee', now() - interval '1 minute'),"
        " ('Future', now() + interval '1 hour')"
    )
    res = client.get(URL)
    assert res.status_code == 200, res.text
    assert [r["name"] for r in res.json()] == ["Lee***", "Dai***", "Oli***"]

    res = client.get(URL, params={"limit": 1})
    assert [r["name"] for r in res.json()] == ["Lee***"]


def test_challenge_passes_empty(client):
    res = client.get(URL)
    assert res.status_code == 200 and res.json() == []


def test_challenge_passes_mask_korean_names(client):
    run_sql(
        "insert into core.challenge_pass_feed (name, passed_at) values"
        " ('홍길동', now() - interval '1 minute'), ('남궁 민수', now() - interval '2 minutes'),"
        " ('이순', now() - interval '3 minutes'), ('Daiv Kim', now() - interval '4 minutes')"
    )
    assert [r["name"] for r in client.get(URL).json()] == ["홍*동", "남**수", "이*", "Dai***"]
