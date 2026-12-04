"""원화(KRW) 출금 API.

- 관리자 (백오피스 '운영 관리 > 원화 입출금 설정' 출금 탭)
    GET  /admin/krw-withdrawal/settings           설정 + 현재 기준·출금 적용 환율 + 100 USDT 예시
    PUT  /admin/krw-withdrawal/settings           설정 저장 (사유 필수, 이력 남김)
    GET  /admin/krw-withdrawal/settings/history   변경 이력
  기준 환율(자동·수동)은 원화 입금 설정과 같이 쓴다 (/admin/krw-deposit/settings, rate/refresh).
"""

from datetime import datetime
from decimal import Decimal
from typing import Annotated, Any

from fastapi import APIRouter, Query
from pydantic import BaseModel, Field

from app.api.v1.krw_deposit import RateStatus
from app.deps import AdminUser, Session
from app.services import krw_withdrawal as svc

admin_router = APIRouter(tags=["admin-krw-withdrawal"])

Page = Annotated[int, Query(ge=1)]
Size = Annotated[int, Query(ge=1, le=100)]

EXAMPLE_USDT = Decimal(100)


class KrwWithdrawalSettings(BaseModel):
    enabled: bool
    eligibility: str = Field(description="ALL | KYC_APPROVED")
    markdown_pct: float = Field(description="차감율: 적용 환율 = 기준 환율 × (1 − 차감율)")
    fee_pct: float
    min_usdt: float
    max_usdt: float | None
    daily_max_usdt: float | None
    round_unit: int = Field(description="받을 원화 내림 단위 1 | 10 | 100")
    notice: str


class WithdrawalQuoteExample(BaseModel):
    usdt: float
    converted_krw: int
    fee_krw: int
    rounding_krw: int
    payout_krw: int


class KrwWithdrawalSettingsOut(BaseModel):
    settings: KrwWithdrawalSettings
    rate: RateStatus
    example: WithdrawalQuoteExample | None


class KrwWithdrawalSettingsUpdate(BaseModel):
    settings: dict[str, Any]
    reason: str


class KrwWithdrawalHistoryItem(BaseModel):
    id: int
    changes: list[str]
    old_value: KrwWithdrawalSettings | None
    new_value: KrwWithdrawalSettings
    reason: str | None
    admin_email: str | None
    changed_at: datetime


class KrwWithdrawalHistoryPage(BaseModel):
    items: list[KrwWithdrawalHistoryItem]
    total: int
    page: int
    size: int
    pages: int


async def _overview(session) -> dict:
    current = await svc.get_settings(session)
    rate = await svc.rate_status(session, current)
    example = None
    if rate["applied_rate"] is not None:
        quote = svc.calc_quote(EXAMPLE_USDT, Decimal(str(rate["applied_rate"])), current["fee_pct"], current["round_unit"])
        example = {"usdt": float(EXAMPLE_USDT), **quote}
    return {"settings": current, "rate": rate, "example": example}


@admin_router.get("/admin/krw-withdrawal/settings", response_model=KrwWithdrawalSettingsOut, summary="원화 출금 설정·현재 환율")
async def get_settings(admin: AdminUser, session: Session) -> dict:
    return await _overview(session)


@admin_router.put("/admin/krw-withdrawal/settings", response_model=KrwWithdrawalSettingsOut, summary="원화 출금 설정 저장 (사유 필수)")
async def put_settings(body: KrwWithdrawalSettingsUpdate, admin: AdminUser, session: Session) -> dict:
    await svc.update_settings(session, admin, body.settings, body.reason)
    return await _overview(session)


@admin_router.get(
    "/admin/krw-withdrawal/settings/history", response_model=KrwWithdrawalHistoryPage, summary="원화 출금 설정 변경 이력"
)
async def get_history(admin: AdminUser, session: Session, page: Page = 1, size: Size = 20) -> dict:
    return await svc.settings_history(session, page, size)
