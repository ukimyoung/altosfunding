"""원화(KRW) 입금 API.

- 회원 (웹 'My Asset > 입금 > 원화' 탭)
    GET  /wallets/me/krw-deposit/config        이용 가능 여부·적용 환율·수수료율·한도·안내 문구·진행 중 신청
    POST /wallets/me/krw-deposit/quote         USDT 금액 → 입금할 원화 계산 (저장 안 함)
    POST /wallets/me/krw-deposit               신청 (환율 고정, 입금 계좌·기한 안내)
    GET  /wallets/me/krw-deposit/{id}          신청 상세 (송금 안내 화면 다시 열기)
    POST /wallets/me/krw-deposit/{id}/cancel   신청 취소 (PENDING만)
  승인·반려는 기존 /admin/wallets/deposits/{id}/approve|reject (원화는 received_krw·received_at 필요)
- 관리자 (백오피스 '운영 관리 > 원화 입금 설정', '입출금 승인 관리')
    POST /admin/krw-deposit/requests/{id}/preview  받은 원화·입금 시각으로 적립할 USDT 미리 계산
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

from app.deps import CurrentUser, RequirePerm, Session
from app.permissions import P
from app.models import User
from app.services import krw_deposit as svc

router = APIRouter(tags=["krw-deposit"])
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
async def get_settings(admin: Annotated[User, RequirePerm(P.KRW_SETTING_VIEW)], session: Session) -> dict:
    return await _overview(session)


@admin_router.put("/admin/krw-deposit/settings", response_model=KrwDepositSettingsOut, summary="원화 입금 설정 저장 (사유 필수)")
async def put_settings(body: KrwDepositSettingsUpdate, admin: Annotated[User, RequirePerm(P.KRW_SETTING_UPDATE)], session: Session) -> dict:
    await svc.update_settings(session, admin, body.settings, body.reason)
    return await _overview(session)


@admin_router.get("/admin/krw-deposit/settings/history", response_model=KrwSettingsHistoryPage, summary="원화 입금 설정 변경 이력")
async def get_history(admin: Annotated[User, RequirePerm(P.KRW_SETTING_VIEW)], session: Session, page: Page = 1, size: Size = 20) -> dict:
    return await svc.settings_history(session, page, size)


@admin_router.post("/admin/krw-deposit/rate/refresh", response_model=KrwDepositSettingsOut, summary="자동 환율 지금 받기")
async def refresh_rate(admin: Annotated[User, RequirePerm(P.KRW_SETTING_UPDATE)], session: Session) -> dict:
    current = await svc.get_settings(session)
    await svc.refresh_rate(session, current["rate_source"])
    return await _overview(session)


# ── 회원 ────────────────────────────────────────────────────


class KrwRequestOut(BaseModel):
    request_id: int
    status: str = Field(description="PENDING | APPROVED | REJECTED | EXPIRED | CANCELLED")
    usdt: float = Field(description="신청한 USDT")
    credited_usdt: float | None = Field(description="승인 때 실제 적립한 USDT")
    total_krw: int = Field(description="입금할 원화 (수수료 포함)")
    converted_krw: int
    fee_krw: int
    fee_pct: float
    applied_rate: float
    sender_name: str
    bank: BankInfo
    expires_at: datetime = Field(description="송금 기한")
    created_at: datetime
    reject_reason: str | None
    reject_reason_en: str | None = None


class KrwMemberConfig(BaseModel):
    enabled: bool
    available: bool
    unavailable_reason: str | None = Field(description="disabled | kyc_required | rate_unavailable")
    applied_rate: float | None
    rate_at: datetime | None
    fee_pct: float
    round_unit: int
    quote_minutes: int
    min_usdt: float
    max_usdt: float | None
    daily_max_usdt: float | None
    daily_remaining_usdt: float | None
    notice: list[str]
    open_request: KrwRequestOut | None


class KrwQuoteIn(BaseModel):
    amount: Decimal = Field(gt=0, description="충전할 USDT")


class KrwQuoteOut(BaseModel):
    usdt: float
    applied_rate: float
    rate_at: datetime | None
    fee_pct: float
    converted_krw: int
    fee_krw: int
    total_krw: int
    quote_minutes: int


class KrwRequestIn(BaseModel):
    amount: Decimal = Field(gt=0, description="충전할 USDT")
    sender_name: str = Field(max_length=100, description="송금인 명 (통장에 찍히는 이름)")
    expected_total_krw: int | None = Field(
        default=None, description="화면에 보여 준 입금 금액. 지금 계산과 다르면 409 quote_changed + 새 견적"
    )


@router.get("/wallets/me/krw-deposit/config", response_model=KrwMemberConfig, summary="원화 입금 이용 정보")
async def member_config(user: CurrentUser, session: Session) -> dict:
    return await svc.member_config(session, user)


@router.post("/wallets/me/krw-deposit/quote", response_model=KrwQuoteOut, summary="원화 입금 금액 계산")
async def member_quote(body: KrwQuoteIn, user: CurrentUser, session: Session) -> dict:
    return await svc.quote(session, user, body.amount)


@router.post("/wallets/me/krw-deposit", response_model=KrwRequestOut, summary="원화 입금 신청 (환율 고정)")
async def member_request(body: KrwRequestIn, user: CurrentUser, session: Session) -> dict:
    req = await svc.create_request(session, user, body.amount, body.sender_name, body.expected_total_krw)
    return svc.request_out(req)


@router.get("/wallets/me/krw-deposit/{request_id}", response_model=KrwRequestOut, summary="원화 입금 신청 상세")
async def member_request_detail(request_id: int, user: CurrentUser, session: Session) -> dict:
    return svc.request_out(await svc.get_my_request(session, user, request_id))


@router.post("/wallets/me/krw-deposit/{request_id}/cancel", response_model=KrwRequestOut, summary="원화 입금 신청 취소")
async def member_cancel(request_id: int, user: CurrentUser, session: Session) -> dict:
    return svc.request_out(await svc.cancel_request(session, user, request_id))


# ── 관리자: 승인 전 미리 계산 ──────────────────────────────


class KrwPreviewIn(BaseModel):
    received_krw: int = Field(gt=0, description="실제 통장에 들어온 원화")
    received_at: datetime | None = Field(default=None, description="통장 입금 시각 (비우면 지금)")


class KrwPreviewOut(BaseModel):
    received_krw: int
    received_at: datetime
    on_time: bool = Field(description="송금 기한 안에 들어왔는지")
    rate: float = Field(description="정산에 쓰는 환율")
    rate_basis: str = Field(description="QUOTE(신청 때 환율) | CURRENT(승인 시점 환율)")
    credited_usdt: float
    fee_usdt: float
    requested_usdt: float
    difference_krw: int = Field(description="받은 원화 − 안내한 원화")


@admin_router.post(
    "/admin/krw-deposit/requests/{request_id}/preview", response_model=KrwPreviewOut, summary="원화 입금 승인 미리 계산"
)
async def preview(request_id: int, body: KrwPreviewIn, admin: Annotated[User, RequirePerm(P.WALLET_TX_APPROVE)], session: Session) -> dict:
    req = await svc.get_request(session, request_id)
    return svc.public_settlement(await svc.settle(session, req, body.received_krw, body.received_at))
