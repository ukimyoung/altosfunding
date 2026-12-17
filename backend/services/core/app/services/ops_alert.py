"""Worker 운영 경고 메일 (2026-12-17 사용자 결정, MT4 demo 429 대책).

MT4 연결 확인(mt4_monitor)으로는 잡히지 않는 감시·수집 문제를 관리자에게 알린다.
- 5초 평가금액 감시: live(펀디드) 잔고 일괄 조회가 연속 실패해 계좌별 조회로 보완할 때 (trading_rules.watch_equity)
- 챌린지 거래 수집: 받아야 할 시점에서 오래 지나도 못 받은 계좌가 있을 때 (mt4_ingest.run_challenge)

받는 주소는 MT4 장애 메일과 같은 MT4_ALERT_EMAILS(운영 Worker에만 설정). 비어 있으면 로그만 남는다.
메일 템플릿: worker_ops_alert (백오피스 템플릿 관리에서 고칠 수 있다).
"""

import logging
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.config import settings
from app.services import notify
from app.services.email import EmailSender, get_email_sender

logger = logging.getLogger(__name__)

TEMPLATE = "worker_ops_alert"
KST = ZoneInfo("Asia/Seoul")
ENV_LABELS = {"live": "운영", "sandbox": "Sandbox", "local": "로컬"}


def kst_text(value: datetime) -> str:
    return value.astimezone(KST).strftime("%Y-%m-%d %H:%M:%S KST")


def recipients() -> list[str]:
    return [a.strip() for a in settings.mt4_alert_emails.split(",") if a.strip()]


async def send(
    sessionmaker: async_sessionmaker[AsyncSession], *, title: str, detail: str, now: datetime | None = None,
    sender: EmailSender | None = None,
) -> int:
    """관리자에게 경고 메일을 보낸다. 보낸 통수. 실패해도 예외를 올리지 않는다 (감시·수집을 멈추지 않게)."""
    to_list = recipients()
    if not to_list:
        return 0
    now = now or datetime.now(UTC)
    variables = {
        "title": title,
        "detail": detail,
        "environment": ENV_LABELS.get(settings.app_env, settings.app_env),
        "occurred_at": kst_text(now),
    }
    sent = 0
    try:
        mail_sender = sender or get_email_sender()
        async with sessionmaker() as session:
            for to in to_list:
                if await notify.send(session, mail_sender, to, TEMPLATE, variables, locale="ko"):
                    sent += 1
            await session.commit()
    except Exception:
        logger.exception("운영 경고 메일 발송 실패: %s", title)
    return sent
