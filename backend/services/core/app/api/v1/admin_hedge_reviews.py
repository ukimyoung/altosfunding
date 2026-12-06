"""양방향 거래 검토 — 관리자 API (2026-12-04 사용자 결정, 2단계. 화면은 3단계).

    GET  /admin/hedge-reviews                     목록 (status=OPEN,INFO_REQUESTED · mode · q(이메일·MT4 번호·대회) · 생성일 · overdue · sort=newest|oldest)
    GET  /admin/hedge-reviews/{id}                상세 (보류 계좌 최종 판정·짝 거래·상대 계좌·연관 근거·이력)
    POST /admin/hedge-reviews/{id}/clear          혐의 없음 {reason} → PASSED 반영·펀디드 발급(상품 설정대로)
    POST /admin/hedge-reviews/{id}/confirm        위반 확정 {reason} → 챌린지 계좌 FAILED (환불 없음)
    POST /admin/hedge-reviews/{id}/request-info   소명 요청 {message}
    POST /admin/hedge-reviews/{id}/reopen         결정 되돌리기 {reason} (펀디드 발급 전만)
    PUT  /admin/hedge-reviews/{id}/note           회원 메모 {note}
"""

import uuid
from typing import Annotated

from fastapi import APIRouter, Query

from app.deps import RequirePerm, Session
from app.permissions import P
from app.models import User
from app.schemas.hedge_review import (
    HedgeInfoRequestIn,
    HedgeNoteIn,
    HedgeReasonIn,
    HedgeReviewDetail,
    HedgeReviewPage,
)
from app.services import hedge_review as svc

router = APIRouter(prefix="/admin/hedge-reviews", tags=["admin-hedge-reviews"])


@router.get("", response_model=HedgeReviewPage, summary="양방향 거래 검토 목록")
async def list_reviews(
    admin: Annotated[User, RequirePerm(P.HEDGE_REVIEW_VIEW)],
    session: Session,
    status: str | None = None,
    mode: str | None = None,
    q: str | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
    overdue: bool = False,
    sort: Annotated[str, Query(pattern="^(newest|oldest)$")] = "newest",
    page: Annotated[int, Query(ge=1)] = 1,
    size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> dict:
    return await svc.list_reviews(
        session, status=status, mode=mode, q=q, date_from=date_from, date_to=date_to, overdue_only=overdue,
        sort=sort, page=page, size=size,
    )


@router.get("/{review_id}", response_model=HedgeReviewDetail, summary="양방향 거래 검토 상세")
async def get_review(review_id: uuid.UUID, admin: Annotated[User, RequirePerm(P.HEDGE_REVIEW_VIEW)], session: Session) -> dict:
    return await svc.detail(session, review_id)


async def _after(session, review_id: uuid.UUID) -> dict:
    session.expire_all()
    return await svc.detail(session, review_id)


@router.post("/{review_id}/clear", response_model=HedgeReviewDetail, summary="혐의 없음 (합격 반영)")
async def clear(review_id: uuid.UUID, body: HedgeReasonIn, admin: Annotated[User, RequirePerm(P.HEDGE_REVIEW_APPROVE)], session: Session) -> dict:
    await svc.clear(session, admin, review_id, body.reason)
    return await _after(session, review_id)


@router.post("/{review_id}/confirm", response_model=HedgeReviewDetail, summary="위반 확정 (탈락)")
async def confirm(review_id: uuid.UUID, body: HedgeReasonIn, admin: Annotated[User, RequirePerm(P.HEDGE_REVIEW_APPROVE)], session: Session) -> dict:
    await svc.confirm(session, admin, review_id, body.reason)
    return await _after(session, review_id)


@router.post("/{review_id}/request-info", response_model=HedgeReviewDetail, summary="소명 요청")
async def request_info(review_id: uuid.UUID, body: HedgeInfoRequestIn, admin: Annotated[User, RequirePerm(P.HEDGE_REVIEW_UPDATE)], session: Session) -> dict:
    await svc.request_info(session, admin, review_id, body.message)
    return await _after(session, review_id)


@router.post("/{review_id}/reopen", response_model=HedgeReviewDetail, summary="결정 되돌리기")
async def reopen(review_id: uuid.UUID, body: HedgeReasonIn, admin: Annotated[User, RequirePerm(P.HEDGE_REVIEW_APPROVE)], session: Session) -> dict:
    await svc.reopen(session, admin, review_id, body.reason)
    return await _after(session, review_id)


@router.put("/{review_id}/note", response_model=HedgeReviewDetail, summary="회원 메모")
async def note(review_id: uuid.UUID, body: HedgeNoteIn, admin: Annotated[User, RequirePerm(P.HEDGE_REVIEW_UPDATE)], session: Session) -> dict:
    await svc.note(session, admin, review_id, body.note)
    return await _after(session, review_id)
