"""긴급 점검 API (2026-12-09).

    GET /service-status                         회원 화면용 상태 (로그인 불필요, Core 메모리에 10초 보관)
    GET /admin/emergency-maintenance            스위치 3개·안내 문구·마지막 변경
    PUT /admin/emergency-maintenance            저장. 사유 필수, 다시 켤 때만 재인증(X-Reauth-Token)
    GET /admin/emergency-maintenance/history    변경 이력
"""

from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Query, Request
from pydantic import BaseModel, Field

from app.deps import RequirePerm, Session
from app.models import User
from app.permissions import P
from app.services import service_control as svc

router = APIRouter(tags=["service-status"])
admin_router = APIRouter(tags=["admin-emergency-maintenance"])

Page = Annotated[int, Query(ge=1)]
Size = Annotated[int, Query(ge=1, le=100)]


class ServiceStatusOut(BaseModel):
    purchase_enabled: bool
    deposit_enabled: bool
    withdraw_enabled: bool
    message_ko: str
    message_en: str


class EmergencySettingsOut(ServiceStatusOut):
    default_message_ko: str
    default_message_en: str
    updated_at: datetime | None = None
    updated_by_email: str | None = None
    last_reason: str | None = None


class EmergencySettingsUpdate(BaseModel):
    purchase_enabled: bool
    deposit_enabled: bool
    withdraw_enabled: bool
    message_ko: str | None = Field(default=None, description="비우면 기본 문구")
    message_en: str | None = Field(default=None, description="비우면 기본 문구")
    reason: str | None = None


class EmergencyChange(BaseModel):
    field: str
    label: str
    old: bool | str | None = None
    new: bool | str | None = None


class EmergencyHistoryItem(BaseModel):
    id: int
    changes: list[EmergencyChange]
    reason: str | None = None
    admin_email: str | None = None
    changed_at: datetime


class EmergencyHistoryPage(BaseModel):
    items: list[EmergencyHistoryItem]
    total: int
    page: int
    size: int
    pages: int


@router.get("/service-status", response_model=ServiceStatusOut, summary="긴급 점검 상태 (구매·입금·출금 가능 여부)")
async def service_status(session: Session) -> dict:
    """웹이 '새 챌린지 시작'·'내 자산' 화면 진입, 탭 복귀, 버튼 클릭 때 읽는다. 꺼진 기능은 서버도 503 service_paused로 막는다."""
    return await svc.public_status(session)


@admin_router.get("/admin/emergency-maintenance", response_model=EmergencySettingsOut, summary="긴급 점검 설정")
async def get_settings(admin: Annotated[User, RequirePerm(P.EMERGENCY_VIEW)], session: Session) -> dict:
    return await svc.admin_view(session)


@admin_router.put("/admin/emergency-maintenance", response_model=EmergencySettingsOut, summary="긴급 점검 설정 저장")
async def put_settings(
    body: EmergencySettingsUpdate,
    request: Request,
    admin: Annotated[User, RequirePerm(P.EMERGENCY_UPDATE)],
    session: Session,
) -> dict:
    """사유 필수. 꺼진 기능을 다시 켤 때만 재인증(POST /admin/me/reauth → X-Reauth-Token)이 필요하다."""
    payload = body.model_dump(exclude={"reason"})
    return await svc.update_settings(session, request, admin, payload, body.reason)


@admin_router.get(
    "/admin/emergency-maintenance/history", response_model=EmergencyHistoryPage, summary="긴급 점검 변경 이력"
)
async def get_history(
    admin: Annotated[User, RequirePerm(P.EMERGENCY_VIEW)], session: Session, page: Page = 1, size: Size = 20
) -> dict:
    return await svc.history(session, page, size)
