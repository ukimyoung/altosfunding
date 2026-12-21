"""Render Background Worker 진입점: `python -m app.worker`

Core API와 같은 코드·같은 DB를 쓰고, 사람이 누르지 않아도 돌아야 하는 일을 맡는다.

- 챌린지 회차: 1분마다 시작·종료 시각이 된 회차의 상태를 바꾸고, 스케줄의 다음 회차를 만든다
  (백오피스 '지금 실행'과 같은 app.services.challenge.run_due_jobs).
- 예약 수동 메일: 1분마다 예약 시각이 된 발송 작업을 보낸다 (app.services.manual_email.run_due_jobs).
- 작업 큐(core.jobs): 몇 초마다 실행할 작업을 꺼내 처리한다 (app.services.jobs).
- 평가금액 감시: 5초마다 ACTIVE 계좌 평가금액을 일괄 조회해 Max Drawdown·Daily Loss를 바로 판정한다
  (app.services.trading_rules.watch_equity, RISK_EQUITY_WATCH_SECONDS). 429가 나도 쉬지 않는다. live(펀디드) 일괄 조회가
  연속 3번 실패하면 한도에 가까운 계좌부터 5초마다 최대 20개씩 계좌별로 받고 관리자에게 경고 메일을 보낸다 (2026-12-17).
- 펀디드 거래 수집(로그 이름 펀디드거래수집): 1분마다 거래 가능한 펀디드 계좌의 잔고를 일괄로 받고, 잔고 값이 바뀐 계좌만
  거래 내역을 받는다 (거래일 마감 뒤 첫 수집은 전체). live 서버에는 속도 제한(MT4_LIVE_MAX_RPS)을 지키며 받고,
  429가 나면 이 수집만 쉰다 (app.services.mt4_ingest, 2026-12-17).
- 챌린지 거래 수집: 1분마다 DB만 보고, 거래일 마감·대회 종료·전량 청산이 끝난 뒤 아직 받지 않은 챌린지 계좌만
  브로커 API에서 받는다 (mt4_ingest.run_challenge, MT4_CHALLENGE_INGEST_SECONDS). 잔고는 평가금액 감시가 1분마다 저장한다.
  demo 서버에는 속도 제한을 지키며 천천히 받고, 429가 나면 이 수집만 쉰다 (app.services.mt4.bulk, 2026-12-17).
- MT4 연결 확인: 시작할 때와 1분마다(MT4_CHECK_SECONDS) 실제 브로커 API(서버 시각)를 부르고, 실패하면 바로
  MT4_ALERT_EMAILS로 장애 메일을, 다시 연결되면 복구 메일을 보낸다 (app.services.mt4_monitor).
- 제휴사 회원 가져오기: PARTNER_SYNC_INTERVAL_MINUTES(기본 30분)마다 변경분 가져오기 회차를 작업 큐에 넣는다
  (app.services.partner_sync, 제휴사 API 주소가 설정됐을 때만). 회차가 성공하고 백오피스 '자동 사전가입' 스위치가
  켜져 있으면 계정 없는 제휴 회원의 계정을 만드는 작업을 이어 넣는다 (app.services.partner_auto_preregister).
- 장 마감 전 강제 청산: EOD_FLATTEN_ENABLED면 MT4 서버 23:55:00~23:58:30(겨울 06:55~06:58:30 KST)에 ACTIVE 챌린지 계좌의
  열린 포지션을 속도 제한을 지키며 닫는다. 잠그지 않고 다시 시도하지 않는다 (app.services.eod_flatten, 2026-12-21).
- 원화 입출금 기준 환율: 30분마다(FX_RATE_SECONDS, 실패 시 FX_RATE_RETRY_SECONDS 뒤 재시도) 업비트 USDT/KRW 현재가를 core.fx_rates에 저장한다
  (app.services.krw_deposit.collect). 실패해도 다른 작업에는 영향 없고, 오래된 환율로는 견적을 내지 않는다.
- 원화 입금 신청 만료: 1분마다 송금 기한(quote_expires_at)이 지난 PENDING 신청을 EXPIRED로 바꾼다 (krw_deposit.expire_due).
- 생존 기록: core.worker_heartbeats에 마지막 실행 시각과 결과를 남긴다 (GET /api/v1/admin/system/worker).

주기 작업은 각자 따로 돈다. 수동 메일을 오래 보내는 중에도 챌린지 회차는 제때 바뀐다.
여러 Worker를 띄워도 각 작업은 FOR UPDATE SKIP LOCKED로 같은 행을 두 번 처리하지 않는다.
"""

import asyncio
import contextlib
import logging
import os
import signal
import socket
import time
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app import db
from app.config import settings
from app.models import Challenge, ChallengeSchedule, Job, WorkerHeartbeat
from app.services import challenge as challenge_svc
from app.services import admin_access, eod_flatten, hedge_check, jobs, krw_deposit, mt4_ingest, mt4_monitor, partner_sync, payout_hedge_check, payout_news_check, trading_rules
from app.services import challenge_order
from app.services import manual_email as manual_email_svc
from app.services.email import get_email_sender
from app.services.files import public_base_url

logger = logging.getLogger("app.worker")

WORKER_ID = f"{socket.gethostname()}-{os.getpid()}"
# 이보다 오래 소식이 없는 Worker 기록은 지운다.
HEARTBEAT_RETENTION = timedelta(days=1)


def import_job_handlers() -> None:
    """작업 처리기를 등록하는 모듈을 불러온다. 처리기를 새로 만들면 여기에 추가한다."""
    from app.jobs import mt4, partner, payout  # noqa: F401


# ── 주기 작업 ───────────────────────────────────────────────


async def run_challenges(session: AsyncSession) -> dict:
    counts = await challenge_svc.run_due_jobs(session)  # 계좌 잠금 해제·잠금 작업도 여기서 넣는다
    await session.commit()
    return counts


async def run_manual_emails(session: AsyncSession) -> dict:
    return await manual_email_svc.run_due_jobs(session, get_email_sender(), public_base_url(""))


async def run_job_queue(sessionmaker: async_sessionmaker[AsyncSession]) -> dict:
    """실행할 작업이 없을 때까지 꺼내서 처리한다."""
    done: dict[str, int] = {}
    async with sessionmaker() as session:
        await jobs.release_stale(session, settings.worker_job_lease_seconds)
    while True:
        async with sessionmaker() as session:
            ids = await jobs.claim(session, WORKER_ID, settings.worker_job_batch_size)
        if not ids:
            return done
        for job_id in ids:
            status = await jobs.run_job(sessionmaker, job_id)
            done[status] = done.get(status, 0) + 1


class Worker:
    def __init__(self, sessionmaker: async_sessionmaker[AsyncSession]) -> None:
        self.sessionmaker = sessionmaker
        self.stop = asyncio.Event()
        self.last: dict[str, dict] = {}
        # 직전 상태 로그 이후 작업 큐 처리 건수 (job_queue는 5초마다 돌아서 따로 모은다)
        self.jobs_since_report: dict[str, int] = {}

    async def _sleep(self, seconds: float) -> None:
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(self.stop.wait(), timeout=seconds)

    async def _every(
        self, name: str, seconds: float, fn: Callable[[], Awaitable[dict]], retry_seconds: float | None = None
    ) -> None:
        while not self.stop.is_set():
            started = time.monotonic()
            wait = seconds
            try:
                result = await fn()
                self.last[name] = {"at": datetime.now(UTC).isoformat(), "ok": True, "result": result}
                if name == "job_queue":
                    for status, n in result.items():
                        self.jobs_since_report[status] = self.jobs_since_report.get(status, 0) + n
                # 거래 수집은 매분 같은 건수가 나와서 실패·위반·마감 판정이 있을 때만 따로 남긴다 (평소 결과는 상태 줄에 나온다).
                if name in ("mt4_ingest", "challenge_ingest", "trading_rules", "equity_watch") and not any(
                    result.get(k) for k in ("failed", "violations", "closes")
                ):
                    pass
                # MT4 연결 확인은 1분마다라 정상이면 남기지 않는다 (실패는 mt4_monitor가 ERROR로 남기고 상태 줄에도 나온다).
                elif name == "mt4" and all(v in ("OK", "미설정") for v in result.values()):
                    pass
                # 환율은 정상 값이면 상태 줄에만 보인다 (실패는 아래 except에서 남긴다).
                elif name == "fx_rate":
                    pass
                elif any(result.values()):
                    logger.info("%s: %s", name, result)
            except Exception as exc:
                self.last[name] = {"at": datetime.now(UTC).isoformat(), "ok": False, "error": str(exc)[:500]}
                logger.exception("%s 실패", name)
                if retry_seconds:
                    wait = min(seconds, retry_seconds)
            await self._sleep(max(wait - (time.monotonic() - started), 1))

    async def _session_task(self, fn: Callable[[AsyncSession], Awaitable[dict]]) -> dict:
        async with self.sessionmaker() as session:
            return await fn(session)

    async def heartbeat(self) -> dict:
        now = datetime.now(UTC)
        async with self.sessionmaker() as session:
            stmt = insert(WorkerHeartbeat).values(
                worker_id=WORKER_ID, started_at=self.started_at, last_seen_at=now, last_tick=self.last
            )
            await session.execute(
                stmt.on_conflict_do_update(
                    index_elements=[WorkerHeartbeat.worker_id],
                    set_={"last_seen_at": now, "last_tick": stmt.excluded.last_tick},
                )
            )
            expired = now - HEARTBEAT_RETENTION
            await session.execute(delete(WorkerHeartbeat).where(WorkerHeartbeat.last_seen_at < expired))
            await session.commit()
            state = await self._state(session)
        self._report(state)
        return {}

    async def _state(self, session: AsyncSession) -> dict:
        """상태 로그에 넣을 현재 DB 상태: 활성 스케줄, 모집 중·진행 중 대회, 대기 작업."""
        row = (
            await session.execute(
                select(
                    select(func.count()).where(ChallengeSchedule.status == "ACTIVE").scalar_subquery(),
                    select(func.count()).where(Challenge.status == challenge_svc.PENDING).scalar_subquery(),
                    select(func.count()).where(Challenge.status == challenge_svc.ACTIVE).scalar_subquery(),
                    select(func.min(Challenge.start_at))
                    .where(Challenge.status == challenge_svc.PENDING)
                    .scalar_subquery(),
                    select(func.count()).where(Job.status == jobs.PENDING).scalar_subquery(),
                )
            )
        ).one()
        return {
            "schedules": row[0],
            "pending_rounds": row[1],
            "active_rounds": row[2],
            "next_start": row[3],
            "queued_jobs": row[4],
        }

    def _report(self, state: dict) -> None:
        """주기마다 한 줄: 처리할 일이 없어도 Worker가 살아 있다는 것을 로그로 보여 준다."""

        def result(name: str) -> str:
            last = self.last.get(name)
            if last is None:
                return "-"
            if not last["ok"]:
                return "실패"
            return ",".join(f"{k}={v}" for k, v in last["result"].items()) or "0"

        next_start = state["next_start"]
        logger.info(
            "상태: 대회[%s] 예약메일[%s] 작업큐[%s] MT4[%s] 펀디드거래수집[%s] 챌린지수집[%s] 룰감시[%s] 평가금액감시[%s] 양방향점검[%s] 뉴스점검[%s] 출금양방점검[%s] 환율[%s] | 활성 스케줄 %d, 모집 중 대회 %d (다음 시작 %s), "
            "진행 중 대회 %d, 대기 작업 %d",
            result("challenges"),
            result("manual_emails"),
            ",".join(f"{k}={v}" for k, v in self.jobs_since_report.items()) or "0",
            result("mt4"),
            result("mt4_ingest"),
            result("challenge_ingest"),
            result("trading_rules"),
            result("equity_watch"),
            result("hedge_check"),
            result("news_check"),
            result("payout_hedge_check"),
            result("fx_rate"),
            state["schedules"],
            state["pending_rounds"],
            f"{next_start:%Y-%m-%d %H:%M} UTC" if next_start else "없음",
            state["active_rounds"],
            state["queued_jobs"],
        )
        self.jobs_since_report = {}

    async def run(self) -> None:
        self.started_at = datetime.now(UTC)
        tick = settings.worker_tick_seconds
        loops = [
            self._every("challenges", tick, lambda: self._session_task(run_challenges)),
            self._every("manual_emails", tick, lambda: self._session_task(run_manual_emails)),
            # 원화 입금 신청 송금 기한 지나면 EXPIRED (늦게 들어온 입금은 관리자가 그 뒤에도 승인할 수 있다)
            self._every("krw_expire", tick, lambda: self._session_task(krw_deposit.expire_due)),
            self._every("job_queue", settings.worker_poll_seconds, lambda: run_job_queue(self.sessionmaker)),
            self._every("heartbeat", tick, self.heartbeat),
            self._every("mt4", settings.mt4_check_seconds, lambda: mt4_monitor.check(self.sessionmaker)),
            self._every("mt4_ingest", settings.mt4_ingest_seconds, lambda: mt4_ingest.run(self.sessionmaker)),
        ]
        if settings.mt4_challenge_ingest_seconds > 0:
            loops.append(
                self._every(
                    "challenge_ingest", settings.mt4_challenge_ingest_seconds,
                    lambda: mt4_ingest.run_challenge(self.sessionmaker),
                )
            )
        if settings.fx_rate_seconds > 0:
            loops.append(
                self._every(
                    "fx_rate",
                    settings.fx_rate_seconds,
                    lambda: krw_deposit.collect(self.sessionmaker),
                    retry_seconds=settings.fx_rate_retry_seconds,
                )
            )
        if settings.audit_archive_seconds > 0:
            loops.append(
                self._every(
                    "audit_archive", settings.audit_archive_seconds,
                    lambda: admin_access.run_archive(self.sessionmaker),
                )
            )
        if settings.partner_sync_interval_minutes > 0:
            loops.append(
                self._every(
                    "partner_sync", settings.partner_sync_interval_minutes * 60,
                    lambda: self._session_task(partner_sync.start_scheduled),
                )
            )
        if settings.risk_enabled:
            loops.append(
                self._every("trading_rules", settings.risk_seconds, lambda: trading_rules.run(self.sessionmaker))
            )
            if settings.mt4_lock_reconcile_seconds > 0:
                # 놓친 계좌 정리: FAILED·CLOSED인데 MT4 읽기 전용이 아닌 계좌에 청산·잠금 작업을 다시 넣는다
                loops.append(
                    self._every(
                        "lock_reconcile", settings.mt4_lock_reconcile_seconds,
                        lambda: self._session_task(challenge_order.reconcile_locks),
                    )
                )
            if settings.hedge_check_seconds > 0:
                loops.append(
                    self._every("hedge_check", settings.hedge_check_seconds, lambda: hedge_check.run(self.sessionmaker))
                )
            if settings.news_check_seconds > 0:
                loops.append(
                    self._every("news_check", settings.news_check_seconds, lambda: payout_news_check.run(self.sessionmaker))
                )
            if settings.payout_hedge_check_seconds > 0:
                loops.append(
                    self._every(
                        "payout_hedge_check", settings.payout_hedge_check_seconds,
                        lambda: payout_hedge_check.run(self.sessionmaker),
                    )
                )
            # 장 마감 전 챌린지 포지션 강제 청산 (EOD_FLATTEN_ENABLED일 때만, 마감 전 몇 분만 일한다)
            loops.append(self._every("eod_flatten", 5, lambda: eod_flatten.run(self.sessionmaker)))
            if settings.risk_equity_watch_seconds > 0:
                loops.append(
                    self._every(
                        "equity_watch", settings.risk_equity_watch_seconds,
                        lambda: trading_rules.watch_equity(self.sessionmaker),
                    )
                )
        logger.info("Worker 시작: %s (주기 %ss, 작업 큐 %ss)", WORKER_ID, tick, settings.worker_poll_seconds)
        await asyncio.gather(*loops)
        logger.info("Worker 종료: %s", WORKER_ID)


async def main() -> None:
    import_job_handlers()
    if not (settings.core_public_url or settings.render_external_url):
        logger.warning("CORE_PUBLIC_URL이 비어 있어 예약 메일의 수신거부 링크·이미지 주소가 상대 경로가 됩니다.")
    db.get_engine()
    assert db._sessionmaker is not None
    worker = Worker(db._sessionmaker)
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGTERM, signal.SIGINT):
        with contextlib.suppress(NotImplementedError):  # Windows
            loop.add_signal_handler(sig, worker.stop.set)
    try:
        await worker.run()
    finally:
        await db.dispose_engine()


class _QuietBalances(logging.Filter):
    """5초마다 부르는 잔고 일괄 조회, 1분마다 부르는 MT4 연결 확인·환율 조회의 정상 응답(httpx INFO)은 로그에 남기지 않는다.
    실패 응답은 그대로 남긴다."""

    def filter(self, record: logging.LogRecord) -> bool:
        message = record.getMessage()
        quiet = any(path in message for path in ("/api/mt4/accounts/balances", "/api/mt4/server/time", "/v1/ticker"))
        return not (quiet and " 200 " in message)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    logging.getLogger("httpx").addFilter(_QuietBalances())
    asyncio.run(main())
