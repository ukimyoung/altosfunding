"""펀디드 수익 출금 작업 처리기 (app.services.payout).

payout.execute       — 관리자 승인 뒤 MT4 잔고 차감 → 통합 지갑 적립 → 계좌 재개. 재시도를 다 쓰면 신청 FAILED.
notify.payout_result — 지급 완료(payout_approved)·거절(payout_rejected) 메일.
notify.payout_hedge_info_request — 양방 거래 소명 요청 메일 (보낼 때의 최신 요청 내용).
"""

from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Job, PayoutRequest, User
from app.services import jobs, notify
from app.services import payout as svc
from app.services import payout_hedge_check
from app.services.email import get_email_sender


def _payout_id(job: Job) -> int:
    try:
        return int(job.payload["payout_id"])
    except (KeyError, TypeError, ValueError) as exc:
        raise jobs.PermanentJobError(f"payout_id가 올바르지 않습니다: {job.payload!r}") from exc


@jobs.handler(svc.EXECUTE_JOB)
async def execute_payout(session: AsyncSession, job: Job) -> dict | None:
    return await svc.execute(session, _payout_id(job))


@jobs.on_failed(svc.EXECUTE_JOB)
async def payout_failed(session: AsyncSession, job: Job, error: str) -> None:
    await svc.mark_failed(session, _payout_id(job), error)


@jobs.handler(svc.RESULT_MAIL_JOB)
async def send_payout_mail(session: AsyncSession, job: Job) -> dict | None:
    req = await session.get(PayoutRequest, _payout_id(job))
    if req is None or req.status not in ("EXECUTED", "REJECTED"):
        return {"skipped": True}
    user = await session.get(User, req.user_id)
    if user is None:
        return {"skipped": True}
    executed = req.status == "EXECUTED"
    variables = {
        "mt4_login": req.mt4_login,
        "amount": notify.amount_text(req.amount),
        "processed_at": notify.time_text(req.executed_at if executed else req.rejected_at),
        "payout_id": req.id,
    }
    if not executed:
        variables["reason"] = notify.localized_reason(user, req.rejected_reason, req.rejected_reason_en)
    sent = await notify.to_user(
        session, get_email_sender(), user, "payout_approved" if executed else "payout_rejected", variables,
        meta={"payout_id": req.id},
    )
    return {"sent": sent}


@jobs.handler(payout_hedge_check.INFO_REQUEST_MAIL_JOB)
async def send_payout_hedge_info_request_mail(session: AsyncSession, job: Job) -> dict | None:
    """양방 거래 소명 요청 메일. 그 사이 신청이 처리(지급·거절)됐으면 보내지 않는다."""
    req = await session.get(PayoutRequest, _payout_id(job))
    if req is None or req.status not in ("REQUESTED", "FAILED", "APPROVED") or not req.info_request_message:
        return {"skipped": True}
    user = await session.get(User, req.user_id)
    if user is None:
        return {"skipped": True}
    sent = await notify.to_user(
        session, get_email_sender(), user, "payout_hedge_info_request",
        {"mt4_login": req.mt4_login, "payout_id": req.id, "message": req.info_request_message},
        meta={"payout_id": req.id},
    )
    return {"sent": sent}
