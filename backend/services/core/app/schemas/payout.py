"""펀디드 수익 출금(Payout) — 회원 API 스키마 (웹 frontend/web/src/api/payouts.ts·accounts.ts 계약)."""

import uuid
from datetime import datetime

from pydantic import BaseModel, Field


class PayoutCheckOut(BaseModel):
    ok: bool
    message: str


class PayoutCalculateIn(BaseModel):
    account_id: uuid.UUID
    # 웹 호환용. 서버는 MT4 잔고로 수익 전액을 다시 계산하므로 쓰지 않는다.
    amount: float | None = None


class PayoutCalculateOut(BaseModel):
    gross_profit: float
    trader_share: float
    amount: float
    fee: float
    total_fee: float
    profit_split_pct: float
    currency: str
    network: str | None = None


class PayoutRequestIn(BaseModel):
    account_id: uuid.UUID
    # 아래 값은 웹 호환용. 금액은 서버가 계산하고, 지급처는 통합 지갑이다.
    amount: float | None = None
    currency: str | None = None
    network: str | None = None
    wallet_address: str | None = None


class PayoutOut(BaseModel):
    id: int
    mt4_login: int
    account_id: str
    user_id: str
    gross_profit: float
    trader_share: float
    amount: float
    currency: str
    fee: float
    total_fee: float
    network: str
    wallet_address: str
    profit_split_pct: float
    status: str
    approved_at: datetime | None = None
    executed_at: datetime | None = None
    rejected_reason: str | None = None
    created_at: datetime
    user_nickname: str | None = None
    user_email: str | None = None


class PayoutPage(BaseModel):
    items: list[PayoutOut]
    total: int
    page: int
    size: int
    pages: int


class FundingProductCount(BaseModel):
    product_id: str
    product_name: str
    count: int


class FundingSummary(BaseModel):
    total_fundings: int = 0
    active_fundings: int = 0
    closed_fundings: int = 0
    total_payout: float = 0
    pending_payout_amount: float = 0
    pending_payout_count: int = 0
    by_product: list[FundingProductCount] = Field(default_factory=list)


# ── 관리자: 펀디드 출금이력 ─────────────────────────────────


class AdminPayoutOut(PayoutOut):
    user_uid: str | None = None
    product_name: str | None = None
    capital: float
    balance_at_request: float
    company_share: float
    rejected_at: datetime | None = None
    mt4_ticket: int | None = None
    mt4_deducted_at: datetime | None = None
    last_error: str | None = None
    updated_at: datetime | None = None


class AdminPayoutPage(BaseModel):
    items: list[AdminPayoutOut]
    total: int
    page: int
    size: int
    pages: int


class AdminPayoutSummary(BaseModel):
    total_count: int = 0
    pending_count: int = 0
    processing_count: int = 0
    executed_count: int = 0
    executed_amount: float = 0
    company_amount: float = 0
    rejected_count: int = 0


class PayoutHistoryOut(BaseModel):
    from_status: str | None = None
    to_status: str
    note: str | None = None
    actor_email: str | None = None
    created_at: datetime


class AdminPayoutDetail(AdminPayoutOut):
    account_status: str | None = None
    approved_by_email: str | None = None
    rejected_by_email: str | None = None
    history: list[PayoutHistoryOut] = Field(default_factory=list)
