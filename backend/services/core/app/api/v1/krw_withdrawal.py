"""원화(KRW) 출금 API.

- 회원 (웹 'My Asset > 출금 > 원화' 탭)
    GET  /wallets/me/krw-withdraw/config        이용 가능 여부·적용 환율·수수료율·한도·안내 문구·저장된 계좌
    POST /wallets/me/krw-withdraw/quote         USDT 금액 → 받을 원화 계산 (저장 안 함)
    POST /wallets/me/krw-withdraw               신청 (받을 원화 고정, 지갑에서 USDT 차감, 보안 인증 필요)
    GET  /wallets/me/krw-withdraw/{id}          신청 상세
    POST /wallets/me/krw-withdraw/{id}/cancel   신청 취소 (관리자 처리 전 REQUESTED만, 지갑으로 되돌림)
  승인·반려는 기존 /admin/wallets/withdrawals/{id}/approve|reject (원화는 tx_hash 대신 sent_at·memo)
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
from app.deps import CurrentUser, RequirePerm, Sender, Session
from app.permissions import P
from app.models import User
from app.services import krw_withdrawal as svc
from app.services import notify

router = APIRouter(tags=["krw-withdrawal"])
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
async def get_settings(admin: Annotated[User, RequirePerm(P.KRW_SETTING_VIEW)], session: Session) -> dict:
    return await _overview(session)


@admin_router.put("/admin/krw-withdrawal/settings", response_model=KrwWithdrawalSettingsOut, summary="원화 출금 설정 저장 (사유 필수)")
async def put_settings(body: KrwWithdrawalSettingsUpdate, admin: Annotated[User, RequirePerm(P.KRW_SETTING_UPDATE)], session: Session) -> dict:
    await svc.update_settings(session, admin, body.settings, body.reason)
    return await _overview(session)


@admin_router.get(
    "/admin/krw-withdrawal/settings/history", response_model=KrwWithdrawalHistoryPage, summary="원화 출금 설정 변경 이력"
)
async def get_history(admin: Annotated[User, RequirePerm(P.KRW_SETTING_VIEW)], session: Session, page: Page = 1, size: Size = 20) -> dict:
    return await svc.settings_history(session, page, size)


# ── 회원 ────────────────────────────────────────────────────


class BankAccount(BaseModel):
    bank_name: str
    account_number: str
    account_holder: str


class KrwWithdrawMemberConfig(BaseModel):
    enabled: bool
    available: bool
    unavailable_reason: str | None = Field(description="disabled | kyc_required | rate_unavailable")
    kyc_required: bool = Field(
        description="이용 대상이 'KYC 완료 회원만'인데 KYC 미승인 — USDT·원화 출금 모두 막힘 (원화 출금을 꺼도 USDT에 적용)"
    )
    applied_rate: float | None
    rate_at: datetime | None
    fee_pct: float
    round_unit: int
    min_usdt: float
    max_usdt: float | None
    daily_max_usdt: float | None
    daily_remaining_usdt: float | None
    notice: list[str]
    saved_account: BankAccount | None = Field(description="마지막으로 쓴 받는 계좌 (자동으로 채움)")
    open_requests: list["KrwWithdrawOut"] = Field(description="관리자 처리 전(REQUESTED) 신청, 최신순 — 취소 가능")


class KrwWithdrawQuoteBody(BaseModel):
    amount: Decimal = Field(gt=0)


class KrwWithdrawQuote(BaseModel):
    usdt: float
    applied_rate: float
    rate_at: datetime | None
    fee_pct: float
    round_unit: int
    converted_krw: int
    fee_krw: int
    rounding_krw: int
    payout_krw: int = Field(description="회원이 받을 원화")


class KrwWithdrawCreate(BaseModel):
    amount: Decimal = Field(gt=0)
    bank_name: str = Field(max_length=100)
    account_number: str = Field(max_length=50)
    account_holder: str = Field(max_length=100)
    verification_code: str | None = Field(default=None, max_length=20)
    totp_code: str | None = Field(default=None, max_length=20)
    expected_payout_krw: int | None = Field(
        default=None, description="화면에 보여 준 받을 원화. 지금 계산과 다르면 409 quote_changed (data.quote = 새 견적)"
    )


class KrwWithdrawOut(BaseModel):
    request_id: int
    status: str = Field(description="REQUESTED | APPROVED | REJECTED | CANCELLED")
    usdt: float = Field(description="출금 신청 USDT (지갑에서 빠진 금액)")
    fee_usdt: float
    payout_krw: int = Field(description="받을 원화 (신청 때 고정)")
    converted_krw: int
    fee_krw: int
    fee_pct: float
    applied_rate: float
    bank_name: str
    account_number: str
    account_holder: str
    created_at: datetime
    sent_at: datetime | None
    processed_at: datetime | None
    cancelled_at: datetime | None
    reject_reason: str | None
    reject_reason_en: str | None = None


KrwWithdrawMemberConfig.model_rebuild()


@router.get("/wallets/me/krw-withdraw/config", response_model=KrwWithdrawMemberConfig, summary="원화 출금 이용 정보")
async def member_config(user: CurrentUser, session: Session) -> dict:
    return await svc.member_config(session, user)


@router.post("/wallets/me/krw-withdraw/quote", response_model=KrwWithdrawQuote, summary="원화 출금 미리 계산")
async def member_quote(body: KrwWithdrawQuoteBody, user: CurrentUser, session: Session) -> dict:
    return await svc.quote(session, user, body.amount)


@router.post("/wallets/me/krw-withdraw", response_model=KrwWithdrawOut, summary="원화 출금 신청 (관리자 송금·승인 대기)")
async def member_create(body: KrwWithdrawCreate, user: CurrentUser, session: Session, sender: Sender) -> dict:
    """2FA를 켰으면 totp_code, 출금 이메일 인증을 켰으면 verification_code가 필요하다 (USDT 출금과 같음)."""
    req = await svc.create_request(
        session, user, amount=body.amount, bank_name=body.bank_name, account_number=body.account_number,
        account_holder=body.account_holder, verification_code=body.verification_code, totp_code=body.totp_code,
        expected_payout_krw=body.expected_payout_krw,
    )
    await notify.to_user(
        session, sender, user, "withdrawal_requested",
        {"recipient_email": user.email, "payout_id": req.id, "amount": notify.amount_text(req.amount)},
    )
    return svc.request_out(req)


@router.get("/wallets/me/krw-withdraw/{request_id}", response_model=KrwWithdrawOut, summary="원화 출금 신청 상세")
async def member_get(request_id: int, user: CurrentUser, session: Session) -> dict:
    return svc.request_out(await svc.get_my_request(session, user, request_id))


@router.post("/wallets/me/krw-withdraw/{request_id}/cancel", response_model=KrwWithdrawOut, summary="원화 출금 신청 취소")
async def member_cancel(request_id: int, user: CurrentUser, session: Session) -> dict:
    return svc.request_out(await svc.cancel_request(session, user, request_id))
