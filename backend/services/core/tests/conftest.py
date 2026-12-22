"""테스트 공통 설정.

DB 테스트는 실제 Postgres에 supabase/migrations의 SQL을 적용해서 돌린다.
TEST_DATABASE_URL이 없으면 DB 테스트는 건너뛴다.

    TEST_DATABASE_URL=postgresql+asyncpg://postgres:postgres@127.0.0.1:5432/altos_test pytest
"""

import asyncio
import os
from pathlib import Path

import pytest

TEST_DATABASE_URL = os.getenv("TEST_DATABASE_URL", "")
MIGRATIONS_DIR = Path(__file__).resolve().parents[4] / "supabase" / "migrations"

os.environ["APP_ENV"] = "test"
os.environ["DATABASE_URL"] = TEST_DATABASE_URL
os.environ["DATABASE_NULL_POOL"] = "true"
os.environ["RECAPTCHA_SECRET_KEY"] = ""
os.environ["EMAIL_BACKEND"] = "console"
# 테스트 클라이언트는 http라서 Secure 쿠키를 돌려보내지 않는다.
os.environ["COOKIE_SECURE"] = "false"
# 대부분의 테스트는 추천 코드 없이 회원을 만든다. 추천 코드 필수 검사는 test_signup_referral.py에서 켜고 확인한다.
os.environ["SIGNUP_REFERRAL_REQUIRED"] = "false"
# 양방향 거래 점검이 켜져 있으면 최종 판정 PASSED가 점검 뒤로 미뤄진다. 그 동작은 test_hedge_check.py에서 켜고 확인한다.
os.environ["HEDGE_CHECK_SECONDS"] = "0"
# 긴급 점검 공개 상태는 테스트마다 DB가 바뀌므로 메모리에 담아 두지 않는다.
os.environ["SERVICE_STATUS_CACHE_SECONDS"] = "0"
# RBAC 4단계 보안(관리자 웹 로그인 금지·재인증)은 기존 테스트에서는 끄고, tests/test_rbac_security.py에서 켜서 확인한다.
os.environ["ADMIN_WEB_LOGIN_BLOCKED"] = "false"
os.environ["ADMIN_REAUTH_REQUIRED"] = "false"
# 기존 테스트는 역할 없이 role=ADMIN만 준 관리자로 관리자 API를 부른다. 권한 검사는 test_rbac*에서 enforce로 따로 확인한다.
os.environ["RBAC_MODE"] = "shadow"
# demo 호출 속도 제한·쉬기(2026-12-17)는 test_mt4_throttle.py에서 켜고 확인한다. 잠금 재시도 대기도 테스트에서는 0초.
os.environ["MT4_DEMO_MAX_RPS"] = "0"
os.environ["MT4_LOCK_RETRY_SECONDS"] = "0"
os.environ["MT4_LIVE_MAX_RPS"] = "0"
os.environ["MT4_INGEST_CHANGED_ONLY"] = "false"


def _asyncpg_dsn(url: str) -> str:
    return url.replace("postgresql+asyncpg://", "postgresql://", 1)


async def _reset_schema() -> None:
    import asyncpg

    conn = await asyncpg.connect(_asyncpg_dsn(TEST_DATABASE_URL))
    try:
        await conn.execute("drop schema if exists core cascade; drop schema if exists notification cascade;")
        for sql_file in sorted(MIGRATIONS_DIR.glob("*.sql")):
            await conn.execute(sql_file.read_text(encoding="utf-8"))
    finally:
        await conn.close()


def _contact_category_seed() -> str:
    """마이그레이션이 넣는 기본 문의 카테고리 7개를 테스트마다 다시 넣는다."""
    sql = next(MIGRATIONS_DIR.glob("*_core_contact_categories.sql")).read_text(encoding="utf-8")
    start = sql.index("insert into core.contact_categories")
    return sql[start : sql.index(";", start) + 1]


def _reward_policy_seed() -> str:
    """마이그레이션이 넣는 리워드 정책 기본값을 테스트마다 다시 넣는다."""
    sql = next(MIGRATIONS_DIR.glob("*_core_reward_policy.sql")).read_text(encoding="utf-8")
    start = sql.index("insert into core.platform_config")
    return "delete from core.platform_config where scope = 'REWARD';\n" + sql[start : sql.index(";", start) + 1]


def _wallet_config_seed() -> str:
    """마이그레이션이 넣는 입출금 네트워크·최소 금액 기본값을 테스트마다 다시 넣는다."""
    sql = next(MIGRATIONS_DIR.glob("*_core_wallet_ledger.sql")).read_text(encoding="utf-8")
    start = sql.index("insert into core.platform_config")
    # 네트워크별 입금 주소 (암호화폐 입출금 설정 마이그레이션이 웹 소스의 주소를 옮겨 넣음)
    addr = next(MIGRATIONS_DIR.glob("*_core_crypto_deposit_address.sql")).read_text(encoding="utf-8")
    addr_start = addr.index("with addr(")
    return (
        "delete from core.platform_config where scope in ('PAYOUT', 'WALLET');\n"
        + sql[start : sql.index(";", start) + 1]
        + "\n"
        + addr[addr_start : addr.index(";", addr_start) + 1]
    )


def _krw_deposit_config_seed() -> str:
    """마이그레이션이 넣는 원화 입금 설정 기본값(꺼짐)을 테스트마다 다시 넣는다."""
    sql = next(MIGRATIONS_DIR.glob("*_core_krw_deposit_settings.sql")).read_text(encoding="utf-8")
    start = sql.index("insert into core.platform_config")
    return (
        "delete from core.platform_config where scope in ('KRW_DEPOSIT', 'KRW_WITHDRAWAL');\n"
        "truncate core.fx_rates restart identity;\n"
        + sql[start : sql.index(";", start) + 1]
    )


def _email_template_seed() -> str:
    """마이그레이션이 넣는 기본 메일 템플릿을 테스트마다 다시 넣는다 (users truncate cascade로 지워지므로)."""
    parts = []
    for path in sorted(MIGRATIONS_DIR.glob("*.sql")):
        sql = path.read_text(encoding="utf-8")
        if "insert into core.email_templates" in sql:
            parts.append(sql[sql.index("insert into core.email_templates") :])
    return "truncate core.email_templates cascade;\n" + "\n".join(parts)


_CONTACT_CATEGORY_RESET = (
    "truncate core.contact_messages, core.contact_categories restart identity cascade;\n" + _contact_category_seed()
)


def _ib_policy_seed() -> str:
    """마이그레이션이 넣는 마케팅 비율·레벨 비율 기본값을 테스트마다 다시 넣는다."""
    sql = next(MIGRATIONS_DIR.glob("*_core_ib_program.sql")).read_text(encoding="utf-8")
    start = sql.index("insert into core.marketing_policy_versions")
    return (
        "truncate core.marketing_policy_versions, core.ib_level_rate_sets restart identity cascade;\n"
        + sql[start:]
    )


def _news_calendar_seed() -> str:
    """마이그레이션이 넣는 뉴스 거래 제한 시간·대상 지표·종목 매핑 기본값을 테스트마다 다시 넣는다
    (updated_by 등이 users를 가리켜 users truncate cascade로 지워지므로)."""
    sql = next(MIGRATIONS_DIR.glob("*_core_news_calendar.sql")).read_text(encoding="utf-8")
    start = sql.index("-- 제한 시간 설정")
    end = sql.index("-- 권한:")
    return (
        "truncate core.news_event_types, core.news_scope_symbols, core.news_calendar_weeks, core.news_calendar_imports, "
        "core.news_events restart identity cascade;\n"
        "delete from core.platform_config where scope = 'NEWS_TRADING';\n" + sql[start:end]
    )


async def _truncate() -> None:
    import asyncpg

    conn = await asyncpg.connect(_asyncpg_dsn(TEST_DATABASE_URL))
    try:
        await conn.execute(_CONTACT_CATEGORY_RESET)
        await conn.execute(_reward_policy_seed())
        await conn.execute(_wallet_config_seed())
        await conn.execute(_krw_deposit_config_seed())
        # 긴급 점검 스위치는 기본(행 없음 = 모두 켜짐)으로 되돌린다
        await conn.execute("delete from core.platform_config where scope = 'SERVICE_CONTROL'")
        # 제휴 회원 자동 사전가입 스위치는 기본(행 없음 = 꺼짐)으로 되돌린다
        await conn.execute("delete from core.platform_config where scope = 'PARTNER' and key = 'auto_preregister'")
        await conn.execute("truncate core.contact_messages, core.announcements, core.announcement_categories, core.faqs, core.faq_categories, core.email_verifications, core.partner_members, core.partner_member_sync_runs, core.users, core.challenges, core.challenge_schedules, core.holidays, core.products, core.rulesets, core.platform_config_history, core.jobs, core.worker_heartbeats, core.admin_audit_logs, core.admin_audit_logs_archive, core.admin_role_history, core.challenge_pass_feed, core.eod_flatten_runs restart identity cascade")
        await conn.execute("alter sequence core.wallet_request_id_seq restart")
        # 테스트가 만든 역할만 지우고 기본 역할(code 있음)은 남긴다 (admin_user_roles는 users truncate로 비워짐).
        await conn.execute("delete from core.admin_roles where code is null; update core.admin_roles set is_active = true")
        await conn.execute(_email_template_seed())
        await conn.execute(_ib_policy_seed())
        await conn.execute(_news_calendar_seed())
    finally:
        await conn.close()


@pytest.fixture(scope="session")
def migrated_db() -> None:
    if not TEST_DATABASE_URL:
        pytest.skip("TEST_DATABASE_URL이 없어 DB 테스트를 건너뜁니다.")
    asyncio.run(_reset_schema())


@pytest.fixture
def db(migrated_db: None) -> None:
    asyncio.run(_truncate())


@pytest.fixture
def client(db: None):
    from fastapi.testclient import TestClient

    from app.main import app

    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def sent_emails():
    from app.services.email import get_email_sender

    sender = get_email_sender()
    sender.sent.clear()
    return sender.sent


def run_sql(sql: str, *args):
    """테스트에서 DB 상태를 직접 바꾸거나 확인할 때 쓴다."""
    import asyncpg

    async def _run():
        conn = await asyncpg.connect(_asyncpg_dsn(TEST_DATABASE_URL))
        try:
            return await conn.fetch(sql, *args)
        finally:
            await conn.close()

    return asyncio.run(_run())
