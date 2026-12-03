"""MT4 브로커 API 연결 확인과 장애 알림 메일 (Worker, 2026-12-03 사용자 결정).

- Worker가 MT4_CHECK_SECONDS(기본 60초)마다 demo·live 서버의 서버 시각 API를 한 번씩 부른다.
- 한 번이라도 실패하면(응답 없음·연결 거부·HTTP 오류) 바로 '연결 실패' 메일을 보낸다.
- 장애가 이어지는 동안은 MT4_ALERT_REPEAT_MINUTES(기본 60분)마다 '아직 장애' 메일을 한 통씩만 보낸다.
- 다시 연결되면 장애가 이어진 시간을 담아 '복구' 메일을 한 통 보낸다.
- 서버별 상태는 core.platform_config(MONITOR / mt4_connection)에 저장해 Worker가 다시 시작해도 이어진다.
- 받는 주소는 MT4_ALERT_EMAILS(쉼표로 구분). 비어 있으면 상태만 기록하고 메일은 보내지 않는다.
  Sandbox와 운영이 같은 MT4 서버를 써서 운영 Worker에만 설정한다 (메일 중복 방지).
- 메일은 백오피스 템플릿 관리의 mt4_connection_failed·mt4_connection_recovered 템플릿(한국어)으로 보내고 발송 이력에 남는다.
"""

import logging
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.config import settings
from app.models import PlatformConfig
from app.services import mt4, notify
from app.services.email import EmailSender, get_email_sender

logger = logging.getLogger(__name__)

STATE_SCOPE, STATE_KEY = "MONITOR", "mt4_connection"
FAILED_TEMPLATE = "mt4_connection_failed"
RECOVERED_TEMPLATE = "mt4_connection_recovered"
ALERT_LOCALE = "ko"
KST = ZoneInfo("Asia/Seoul")

SERVER_LABELS = {
    mt4.DEMO: "챌린지·데모 서버 (MT4 demo)",
    mt4.LIVE: "펀디드 서버 (MT4 live)",
}
ENV_LABELS = {"live": "운영", "sandbox": "Sandbox", "local": "로컬"}


def alert_recipients() -> list[str]:
    return [a.strip() for a in settings.mt4_alert_emails.split(",") if a.strip()]


def kst_text(value: datetime) -> str:
    return value.astimezone(KST).strftime("%Y-%m-%d %H:%M:%S KST")


def duration_text(delta: timedelta) -> str:
    minutes = max(int(delta.total_seconds() // 60), 0)
    hours, minutes = divmod(minutes, 60)
    if hours and minutes:
        return f"{hours}시간 {minutes}분"
    if hours:
        return f"{hours}시간"
    return f"{minutes}분" if minutes else "1분 미만"


def error_text(exc: mt4.Mt4Error) -> str:
    return str(exc)


async def load_state(session: AsyncSession) -> dict:
    value = await session.scalar(
        select(PlatformConfig.value).where(PlatformConfig.scope == STATE_SCOPE, PlatformConfig.key == STATE_KEY)
    )
    return dict(value) if isinstance(value, dict) else {}


async def save_state(session: AsyncSession, state: dict) -> None:
    stmt = insert(PlatformConfig).values(
        scope=STATE_SCOPE, key=STATE_KEY, value=state, description="MT4 연결 상태 (Worker 연결 확인·장애 알림)"
    )
    await session.execute(
        stmt.on_conflict_do_update(index_elements=[PlatformConfig.scope, PlatformConfig.key], set_={"value": state})
    )
    await session.commit()


async def _send_all(session: AsyncSession, sender: EmailSender, template_id: str, variables: dict) -> int:
    sent = 0
    for to in alert_recipients():
        if await notify.send(session, sender, to, template_id, variables, locale=ALERT_LOCALE):
            sent += 1
    return sent


async def probe() -> dict[str, mt4.Mt4Error | None]:
    """설정된 서버마다 서버 시각 API를 한 번 부른다. 성공이면 None, 실패면 오류. 설정 안 된 서버는 빠진다."""
    out: dict[str, mt4.Mt4Error | None] = {}
    for server in (mt4.DEMO, mt4.LIVE):
        client = mt4.client_for(server)
        if not client.base_url or not client.api_key:
            continue
        try:
            reply = await client.server_time()
            out[server] = None
            logger.debug("MT4 %s 연결 OK: %s (서버 시각 %s)", server, client.base_url, reply)
        except mt4.Mt4Error as exc:
            out[server] = exc
            logger.error("MT4 %s 연결 실패: %s → %s", server, client.base_url, exc)
    return out


async def check(
    sessionmaker: async_sessionmaker[AsyncSession],
    *,
    now: datetime | None = None,
    sender: EmailSender | None = None,
    results: dict[str, mt4.Mt4Error | None] | None = None,
) -> dict:
    """연결을 확인하고, 상태가 바뀌었거나 장애가 오래 이어지면 알림 메일을 보낸다.

    반환값은 Worker 상태 로그·대시보드에 쓰는 {"demo": "OK" | "실패 ..." | "미설정", "live": ...}.
    """
    now = now or datetime.now(UTC)
    if results is None:
        results = await probe()
    summary: dict[str, str] = {}
    async with sessionmaker() as session:
        state = await load_state(session)
        repeat = timedelta(minutes=settings.mt4_alert_repeat_minutes)
        mail_sender: EmailSender | None = sender
        env = ENV_LABELS.get(settings.app_env, settings.app_env)
        for server in (mt4.DEMO, mt4.LIVE):
            if server not in results:
                summary[server] = "미설정"
                continue
            client = mt4.client_for(server)
            exc = results[server]
            prev = state.get(server) or {}
            base = {"server": SERVER_LABELS[server], "base_url": client.base_url, "environment": env}
            if exc is None:
                summary[server] = "OK"
                if prev.get("status") == "FAILED":
                    since = datetime.fromisoformat(prev["since"])
                    logger.warning("MT4 %s 연결 복구 (장애 %s)", server, duration_text(now - since))
                    if alert_recipients():
                        mail_sender = mail_sender or get_email_sender()
                        await _send_all(
                            session, mail_sender, RECOVERED_TEMPLATE,
                            {
                                **base,
                                "failed_at": kst_text(since),
                                "recovered_at": kst_text(now),
                                "duration": duration_text(now - since),
                                "last_error": prev.get("error") or "-",
                            },
                        )
                state[server] = {"status": "OK", "since": now.isoformat()}
                continue

            summary[server] = f"실패 HTTP {exc.status}" if exc.status else "실패 응답 없음"
            first = prev.get("status") != "FAILED"
            since = now if first else datetime.fromisoformat(prev["since"])
            last_alert = None if first or not prev.get("alerted_at") else datetime.fromisoformat(prev["alerted_at"])
            due = first or last_alert is None or now - last_alert >= repeat
            entry = {
                "status": "FAILED",
                "since": since.isoformat(),
                "error": error_text(exc)[:500],
                "alerted_at": prev.get("alerted_at") if not first else None,
            }
            if due and alert_recipients():
                mail_sender = mail_sender or get_email_sender()
                await _send_all(
                    session, mail_sender, FAILED_TEMPLATE,
                    {
                        **base,
                        "status_text": "발생" if first else f"{duration_text(now - since)} 지속",
                        "failed_at": kst_text(since),
                        "checked_at": kst_text(now),
                        "duration": duration_text(now - since),
                        "error_message": error_text(exc),
                        "repeat_minutes": settings.mt4_alert_repeat_minutes,
                    },
                )
                entry["alerted_at"] = now.isoformat()
            state[server] = entry
        await save_state(session, state)
    return summary
