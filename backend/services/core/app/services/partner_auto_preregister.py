"""제휴 회원 자동 사전가입 (2026-12-22 사용자 결정).

제휴사 회원 가져오기(partner_sync) 회차가 성공으로 끝나면, 백오피스 '트레이더 관리 > 제휴사 회원'의
'자동 사전가입' 스위치가 켜져 있을 때 Worker가 이어서 계정이 없는 제휴 회원의 Altos 계정을 만든다.
계정을 만드는 규칙은 수동 '회원사전가입'과 같다 (partner_preregister.register_one: 비밀번호 없음·활성화 전,
환영 메일 없음, 제휴사 추천인 연결, IB 등록 없음).

- 스위치: core.platform_config PARTNER.auto_preregister = {"enabled": bool}. 값이 없으면 꺼짐.
  바꿀 때마다 사유가 필요하고, 이전·새 값과 사유가 core.platform_config_history에 남는다.
- 대상: 이번 회차에 바뀐 회원만이 아니라 '계정 없음 + 이메일 있음 + 탈퇴 이력 없음 + 제휴사 상태 deleted 아님'인
  제휴 회원 전체. 그래서 지난번에 빠진 회원(나중에 이메일이 생긴 회원 등)도 다음 회차에 처리된다.
  deleted 회원은 자동에서는 만들지 않는다 (수동 버튼은 지금처럼 INACTIVE로 만든다).
  suspended·unconfirmed·멤버십 만료 회원은 포함한다 (2026-11-26 결정: 제휴사 상태·멤버십으로 막지 않음).
- 처리: BATCH_SIZE명씩 커밋한다. 회원마다 savepoint를 써서 한 회원에서 오류가 나도 그 회원만 실패로 남기고 계속한다.
  작업 하나는 최대 MAX_PER_JOB명까지 처리하고, 남으면 같은 회차로 다음 작업을 이어 넣는다.
- 자동으로 만든 계정은 users.pre_registered_by가 null이다 (수동은 실행한 관리자 id).
- 결과는 그 가져오기 회차(core.partner_member_sync_runs.preregister_*)에 남는다. 운영자 알림은 보내지 않는다.
"""

import logging
from datetime import UTC, datetime

from sqlalchemy import exists, func, or_, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.errors import AppError
from app.models import PartnerMember, PartnerMemberSyncRun, PlatformConfig, PlatformConfigHistory, User
from app.services import jobs, partner_account, partner_preregister

logger = logging.getLogger(__name__)

SCOPE = "PARTNER"
KEY = "auto_preregister"
DESCRIPTION = "제휴 회원 자동 사전가입 — 백오피스 트레이더 관리 > 제휴사 회원 (가져오기 성공 뒤 계정 자동 생성)"
DEFAULTS: dict = {"enabled": False}
REASON_MAX = 500

JOB_KIND = "partner_members.pre_register"
QUEUED, RUNNING, SUCCEEDED, FAILED = "QUEUED", "RUNNING", "SUCCEEDED", "FAILED"
BATCH_SIZE = 200
MAX_PER_JOB = 1000
MAX_FAILURES = 500


def _now() -> datetime:
    return datetime.now(UTC)


# ── 스위치 ───────────────────────────────────────────────────


def _clean(raw: object) -> dict:
    out = dict(DEFAULTS)
    if isinstance(raw, dict) and isinstance(raw.get("enabled"), bool):
        out["enabled"] = raw["enabled"]
    return out


async def get_settings(session: AsyncSession) -> dict:
    raw = await session.scalar(
        select(PlatformConfig.value).where(PlatformConfig.scope == SCOPE, PlatformConfig.key == KEY)
    )
    return _clean(raw)


async def is_enabled(session: AsyncSession) -> bool:
    return (await get_settings(session))["enabled"]


async def update_settings(session: AsyncSession, admin: User, enabled: bool, reason: str | None) -> dict:
    text = (reason or "").strip()
    if not text:
        raise AppError(422, "reason_required", "변경 사유를 입력해 주세요.")
    if len(text) > REASON_MAX:
        raise AppError(422, "reason_too_long", f"사유는 {REASON_MAX}자 이하로 입력해 주세요.")
    old = await get_settings(session)
    new = {"enabled": bool(enabled)}
    if new != old:
        await session.execute(
            pg_insert(PlatformConfig)
            .values(scope=SCOPE, key=KEY, value=new, description=DESCRIPTION)
            .on_conflict_do_update(index_elements=["scope", "key"], set_={"value": new})
        )
        session.add(PlatformConfigHistory(scope=SCOPE, key=KEY, old_value=old, new_value=new, changed_by=admin.id, reason=text))
        await session.commit()
    return await get_settings(session)


async def settings_history(session: AsyncSession, page: int, size: int) -> tuple[list[dict], int]:
    cond = (PlatformConfigHistory.scope == SCOPE, PlatformConfigHistory.key == KEY)
    total = await session.scalar(select(func.count()).select_from(PlatformConfigHistory).where(*cond)) or 0
    rows = (
        await session.execute(
            select(PlatformConfigHistory, User.email)
            .outerjoin(User, User.id == PlatformConfigHistory.changed_by)
            .where(*cond)
            .order_by(PlatformConfigHistory.created_at.desc(), PlatformConfigHistory.id.desc())
            .offset((page - 1) * size)
            .limit(size)
        )
    ).all()
    items = [
        {
            "id": h.id,
            "old_enabled": _clean(h.old_value)["enabled"] if h.old_value is not None else None,
            "new_enabled": _clean(h.new_value)["enabled"],
            "reason": h.reason,
            "admin_email": email,
            "changed_at": h.created_at,
        }
        for h, email in rows
    ]
    return items, total


# ── 대상 ─────────────────────────────────────────────────────


def _candidate_filter():
    has_account = exists().where(
        or_(
            User.partner_member_id == PartnerMember.member_id,
            User.withdrawn_partner_member_id == PartnerMember.member_id,
        )
    )
    return (
        PartnerMember.email.is_not(None),
        func.btrim(PartnerMember.email) != "",
        PartnerMember.status != partner_account.DELETED,
        ~has_account,
    )


async def count_candidates(session: AsyncSession) -> int:
    return await session.scalar(select(func.count()).select_from(PartnerMember).where(*_candidate_filter())) or 0


async def _next_batch(session: AsyncSession, exclude: set[str], limit: int) -> list[str]:
    stmt = select(PartnerMember.member_id).where(*_candidate_filter())
    if exclude:
        stmt = stmt.where(PartnerMember.member_id.not_in(exclude))
    stmt = stmt.order_by(PartnerMember.joined_at, PartnerMember.member_id).limit(limit)
    return list(await session.scalars(stmt))


# ── 작업 넣기 (가져오기 성공 직후) ───────────────────────────


async def _enqueue(session: AsyncSession, run_id: int, part: int, exclude: set[str] | None = None) -> None:
    await jobs.enqueue(
        session,
        JOB_KIND,
        {"run_id": run_id, "part": part, "exclude": sorted(exclude or [])},
        max_attempts=3,
        dedupe_key=f"partner_preregister:{run_id}:{part}",
        ref_type="partner_member_sync_run",
        ref_id=str(run_id),
    )


async def enqueue_after_sync(session: AsyncSession, run_id: int) -> bool:
    """스위치가 켜져 있으면 회차를 QUEUED로 표시하고 작업을 넣는다. 커밋은 부른 쪽이 한다."""
    if not await is_enabled(session):
        return False
    run = await session.get(PartnerMemberSyncRun, run_id, with_for_update=True)
    if run is None or run.status != "SUCCEEDED" or run.preregister_status is not None:
        return False
    run.preregister_status = QUEUED
    await _enqueue(session, run_id, 1)
    return True


# ── 실행 (Worker 작업) ───────────────────────────────────────


def _note(run: PartnerMemberSyncRun, member_id: str, reason: str) -> None:
    failures = list(run.preregister_failures or [])
    if len(failures) < MAX_FAILURES:
        failures.append({"member_id": member_id, "reason": reason[:300]})
        run.preregister_failures = failures


async def _finish(session: AsyncSession, run: PartnerMemberSyncRun, status: str) -> None:
    run.preregister_status = status
    run.preregister_remaining = await count_candidates(session)
    run.preregister_finished_at = _now()
    await session.commit()


async def run(session: AsyncSession, run_id: int, part: int = 1, exclude: list[str] | None = None) -> dict:
    """회차 하나의 자동 사전가입. BATCH_SIZE명씩 커밋하고, MAX_PER_JOB명을 넘으면 다음 작업을 이어 넣는다."""
    sync_run = await session.get(PartnerMemberSyncRun, run_id, with_for_update=True)
    if sync_run is None or sync_run.preregister_status not in (QUEUED, RUNNING):
        return {"skipped": True}
    if not await is_enabled(session):  # 작업이 도는 사이 스위치를 껐으면 멈춘다
        _note(sync_run, "-", "switched_off")
        await _finish(session, sync_run, SUCCEEDED)
        return {"stopped": "switched_off"}
    sync_run.preregister_status = RUNNING
    sync_run.preregister_started_at = sync_run.preregister_started_at or _now()
    await session.commit()

    # 이번 작업에서 건너뛰거나 오류가 난 회원은 다시 고르지 않는다 (다음 회차에 다시 시도).
    # 이어 받은 작업은 앞 작업에서 건너뛰거나 오류가 난 회원 목록을 받는다.
    tried: set[str] = set(exclude or [])
    processed = 0
    created = skipped = failed = 0
    while processed < MAX_PER_JOB:
        batch = await _next_batch(session, tried, min(BATCH_SIZE, MAX_PER_JOB - processed))
        if not batch:
            break
        now = _now()
        for member_id in batch:
            one = partner_preregister.PreRegisterResult()
            try:
                async with session.begin_nested():
                    await partner_preregister.register_one(session, member_id, None, now, one)
            except Exception as exc:  # noqa: BLE001  그 회원만 실패로 남기고 계속한다
                logger.warning("자동 사전가입 실패 (run=%s, member=%s): %s", run_id, member_id, exc)
                tried.add(member_id)
                failed += 1
                sync_run.preregister_failed += 1
                _note(sync_run, member_id, f"error: {exc.__class__.__name__}: {exc}")
                continue
            if one.created or one.created_inactive:
                created += 1
                sync_run.preregister_created += 1
            else:
                tried.add(member_id)
                skipped += 1
                sync_run.preregister_skipped += 1
                for s in one.skipped:
                    _note(sync_run, s["member_id"], s["reason"])
        processed += len(batch)
        await session.commit()

    result = {"created": created, "skipped": skipped, "failed": failed}
    if processed >= MAX_PER_JOB and await _next_batch(session, tried, 1):
        await _enqueue(session, run_id, part + 1, tried)  # 남은 회원은 이어서 처리
        await session.commit()
        return {**result, "continued": part + 1}
    await _finish(session, sync_run, SUCCEEDED)
    return result


async def mark_failed(session: AsyncSession, run_id: int, error: str) -> None:
    sync_run = await session.get(PartnerMemberSyncRun, run_id, with_for_update=True)
    if sync_run is not None and sync_run.preregister_status in (QUEUED, RUNNING):
        _note(sync_run, "-", f"job_failed: {error}")
        await _finish(session, sync_run, FAILED)


def is_auto(user: User | None) -> bool:
    """자동 사전가입으로 만든 계정 (pre_registered_at 있음 + pre_registered_by 없음)."""
    return bool(user and user.pre_registered_at is not None and user.pre_registered_by is None)

