"""원화(KRW) 입금 API — 1단계: 관리자 설정·기준 환율.

- 관리자 (백오피스 '운영 관리 > 원화 입금 설정')
    GET  /admin/krw-deposit/settings           설정 + 현재 기준·적용 환율 + 100 USDT 예시
    PUT  /admin/krw-deposit/settings           설정 저장 (사유 필수, 이력 남김)
    GET  /admin/krw-deposit/settings/history   변경 이력
    POST /admin/krw-deposit/rate/refresh       자동 환율 출처에서 지금 바로 받기
"""

from datetime import datetime
from decimal import Decimal
from typing import Annotated, Any

from fastapi import APIRouter, Query
from pydantic import BaseModel, Field

from app.deps import AdminUser, Session
from app.services import krw_deposit as svc

admin_router = APIRouter(tags=["admin-krw-deposit"])

Page = Annotated[int, Query(ge=1)]
Size = Annotated[int, Query(ge=1, le=100)]

EXAMPLE_USDT = Decimal("100")


class BankInfo(BaseModel):
    bank_name: str = ""
    account_number: str = ""
    account_holder: str = ""


class KrwDepositSettings(BaseModel):
    enabled: bool
    eligibility: str = Field(description="ALL | KYC_APPROVED")
    bank: BankInfo
    rate_mode: str = Field(description="AUTO | MANUAL")
    rate_source: str = Field(description="AUTO일 때 출처: UPBIT")
    manual_rate: float | None
    markup_pct: float
    fee_pct: float
    quote_minutes: int
    min_usdt: float
    max_usdt: float | None
    daily_max_usdt: float | None
    round_unit: int
    notice: str


class AutoRate(BaseModel):
    source: str
    rate: float | None
    fetched_at: datetime | None
    stale: bool


class RateStatus(BaseModel):
    mode: str
    base_rate: float | None = Field(description="기준 환율 (1 USDT당 원)")
    base_rate_at: datetime | None
    applied_rate: float | None = Field(description="기준 환율 × (1 + 가산율)")
    available: bool = Field(description="지금 견적을 낼 수 있는지 (자동 환율이 오래됐거나 없으면 false)")
    auto: AutoRate


class QuoteExample(BaseModel):
    usdt: float
    converted_krw: int
    fee_krw: int
    total_krw: int


class KrwDepositSettingsOut(BaseModel):
    settings: KrwDepositSettings
    rate: RateStatus
    example: QuoteExample | None


class KrwDepositSettingsUpdate(BaseModel):
    settings: dict[str, Any]
    reason: str


class KrwSettingsHistoryItem(BaseModel):
    id: int
    changes: list[str]
    old_value: KrwDepositSettings | None
    new_value: KrwDepositSettings
    reason: str | None
    admin_email: str | None
    changed_at: datetime


class KrwSettingsHistoryPage(BaseModel):
    items: list[KrwSettingsHistoryItem]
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


@admin_router.get("/admin/krw-deposit/settings", response_model=KrwDepositSettingsOut, summary="원화 입금 설정·현재 환율")
async def get_settings(admin: AdminUser, session: Session) -> dict:
    return await _overview(session)


@admin_router.put("/admin/krw-deposit/settings", response_model=KrwDepositSettingsOut, summary="원화 입금 설정 저장 (사유 필수)")
async def put_settings(body: KrwDepositSettingsUpdate, admin: AdminUser, session: Session) -> dict:
    await svc.update_settings(session, admin, body.settings, body.reason)
    return await _overview(session)


@admin_router.get("/admin/krw-deposit/settings/history", response_model=KrwSettingsHistoryPage, summary="원화 입금 설정 변경 이력")
async def get_history(admin: AdminUser, session: Session, page: Page = 1, size: Size = 20) -> dict:
    return await svc.settings_history(session, page, size)


@admin_router.post("/admin/krw-deposit/rate/refresh", response_model=KrwDepositSettingsOut, summary="자동 환율 지금 받기")
async def refresh_rate(admin: AdminUser, session: Session) -> dict:
    current = await svc.get_settings(session)
    await svc.refresh_rate(session, current["rate_source"])
    return await _overview(session)
