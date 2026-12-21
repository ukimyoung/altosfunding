"""제휴사 회원 가져오기 작업 처리기.

partner_members.sync — 가져오기 회차 하나를 끝까지 실행한다 (app.services.partner_sync.run).
  페이지마다 커밋하므로 Worker가 중간에 멈추면 lease 뒤 다시 실행돼 마지막 커서 다음부터 이어 받는다.
  성공하면 '자동 사전가입' 스위치가 켜져 있을 때 partner_members.pre_register를 이어 넣는다.
partner_members.pre_register — 계정 없는 제휴 회원의 계정을 만든다 (app.services.partner_auto_preregister.run).
"""

import logging

from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Job
from app.services import jobs, partner_auto_preregister, partner_sync

logger = logging.getLogger(__name__)


@jobs.handler(partner_sync.JOB_KIND)
async def sync_partner_members(session: AsyncSession, job: Job) -> dict | None:
    run_id = job.payload.get("run_id")
    if not isinstance(run_id, int):
        raise jobs.PermanentJobError("payload.run_id가 없습니다.")
    result = await partner_sync.run(session, run_id)
    if result.get("status") == partner_sync.SUCCEEDED:
        # 자동 사전가입을 넣지 못해도 가져오기는 성공으로 둔다 (다음 회차에 다시 대상을 고른다).
        try:
            if await partner_auto_preregister.enqueue_after_sync(session, run_id):
                result["preregister_queued"] = True
            await session.commit()
        except Exception:  # noqa: BLE001
            await session.rollback()
            logger.exception("자동 사전가입 작업을 넣지 못함 (run=%s)", run_id)
    return result


@jobs.on_failed(partner_sync.JOB_KIND)
async def mark_run_failed(session: AsyncSession, job: Job, error: str) -> None:
    run_id = job.payload.get("run_id")
    if isinstance(run_id, int):
        await partner_sync.mark_failed(session, run_id, error)


@jobs.handler(partner_auto_preregister.JOB_KIND)
async def pre_register_partner_members(session: AsyncSession, job: Job) -> dict | None:
    run_id = job.payload.get("run_id")
    if not isinstance(run_id, int):
        raise jobs.PermanentJobError("payload.run_id가 없습니다.")
    part = job.payload.get("part")
    exclude = job.payload.get("exclude")
    return await partner_auto_preregister.run(
        session,
        run_id,
        part if isinstance(part, int) else 1,
        [m for m in exclude if isinstance(m, str)] if isinstance(exclude, list) else None,
    )


@jobs.on_failed(partner_auto_preregister.JOB_KIND)
async def mark_preregister_failed(session: AsyncSession, job: Job, error: str) -> None:
    run_id = job.payload.get("run_id")
    if isinstance(run_id, int):
        await partner_auto_preregister.mark_failed(session, run_id, error)
