"""입출금 반려 사유 관리 API (2026-12-09).

    GET /admin/reject-reasons                 사유 목록(한국어·영어·적용 대상·사용 여부)·마지막 변경
    PUT /admin/reject-reasons                 목록 저장 (사유 필수, 이력 남김)
    GET /admin/reject-reasons/history         변경 이력
    GET /admin/wallets/reject-reasons         입출금 상세 팝업의 '반려 사유 선택' 목록 (사용 중인 것만, direction IN|OUT)
"""

from datetime import datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Query
from pydantic import BaseModel, Field

from app.deps import RequirePerm, Session
from app.models import User
from app.permissions import P
from app.services import reject_reasons as svc

admin_router = APIRouter(tags=["admin-reject-reasons"])

Page = Annotated[int, Query(ge=1)]
Size = Annotated[int, Query(ge=1, le=100)]


class RejectReasonItem(BaseModel):
    id: str
    ko: str
    en: str
    applies_to: Literal["ALL", "DEPOSIT", "WITHDRAWAL"] = Field(description="ALL=입금·출금, DEPOSIT=입금, WITHDRAWAL=출금(펀디드 수익 출금 포함)")
    enabled: bool


class RejectReasonsOut(BaseModel):
    items: list[RejectReasonItem]
    updated_at: datetime | None = None
    updated_by_email: str | None = None
    last_reason: str | None = None


class RejectReasonsUpdate(BaseModel):
    items: list[dict[str, Any]]
    reason: str | None = None


class RejectReasonHistoryItem(BaseModel):
    id: int
    changes: list[str]
    reason: str | None = None
    admin_email: str | None = None
    changed_at: datetime


class RejectReasonHistoryPage(BaseModel):
    items: list[RejectReasonHistoryItem]
    total: int
    page: int
    size: int
    pages: int


class RejectReasonOptions(BaseModel):
    items: list[RejectReasonItem]


@admin_router.get("/admin/reject-reasons", response_model=RejectReasonsOut, summary="입출금 반려 사유 목록")
async def get_reasons(admin: Annotated[User, RequirePerm(P.REJECT_REASON_VIEW)], session: Session) -> dict:
    return await svc.admin_view(session)


@admin_router.put("/admin/reject-reasons", response_model=RejectReasonsOut, summary="입출금 반려 사유 목록 저장 (사유 필수)")
async def put_reasons(body: RejectReasonsUpdate, admin: Annotated[User, RequirePerm(P.REJECT_REASON_UPDATE)], session: Session) -> dict:
    return await svc.update_items(session, admin, body.items, body.reason)


@admin_router.get("/admin/reject-reasons/history", response_model=RejectReasonHistoryPage, summary="입출금 반려 사유 변경 이력")
async def get_history(
    admin: Annotated[User, RequirePerm(P.REJECT_REASON_VIEW)], session: Session, page: Page = 1, size: Size = 20
) -> dict:
    return await svc.history(session, page, size)


@admin_router.get("/admin/wallets/reject-reasons", response_model=RejectReasonOptions, summary="반려 팝업용 사유 목록")
async def get_options(
    admin: Annotated[User, RequirePerm(P.WALLET_TX_VIEW)],
    session: Session,
    direction: Annotated[Literal["IN", "OUT"] | None, Query(description="IN=입금, OUT=출금·펀디드 수익 출금")] = None,
) -> dict:
    return {"items": await svc.options_for(session, direction)}
