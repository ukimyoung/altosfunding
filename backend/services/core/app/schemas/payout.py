"""펀디드 수익 출금(Payout) — 회원 API 스키마 (웹 frontend/web/src/api/payouts.ts·accounts.ts 계약)."""

import uuid
from datetime import date, datetime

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


class PayoutNewsCheckSummary(BaseModel):
    """뉴스 거래 점검 요약 (WAITING=점검 대기, CLEAN=걸린 거래 없음, HITS=걸린 거래 있음)."""

    id: int
    status: str
    complete: bool | None = None
    hit_trades_count: int = 0
    hit_profit: float = 0
    checked_at: datetime | None = None


class PayoutNewsHitOut(BaseModel):
    mt4_order: int
    symbol: str | None = None
    symbol_base: str
    trade_type: str | None = None
    volume: float | None = None
    leg: str = Field(description="OPEN(진입 체결) | CLOSE(청산 체결)")
    exec_time: datetime
    close_reason: str | None = None
    trade_profit: float = Field(description="그 거래의 순손익 (손익+수수료+스왑)")
    event_id: int
    event_type_code: str | None = None
    event_name: str | None = None
    scope_code: str | None = None
    scheduled_at: datetime
    offset_seconds: int = Field(description="체결 시각 − 발표 시각 (초, 음수 = 발표 전)")


class PayoutNewsCheckOut(PayoutNewsCheckSummary):
    payout_request_id: int
    period_from: datetime
    period_to: datetime
    before_seconds: int
    after_seconds: int
    incomplete_reasons: list[dict] = Field(default_factory=list)
    events_count: int = 0
    trades_count: int = 0
    hits_count: int = 0
    unmapped_symbols: list[str] = Field(default_factory=list)
    empty_weeks: list[date] = Field(default_factory=list)
    unconfirmed_weeks: list[date] = Field(default_factory=list)
    trades_synced_at: datetime | None = None
    is_current: bool
    requested_by_email: str | None = None
    request_reason: str | None = None
    last_error: str | None = None
    created_at: datetime
    hits: list[PayoutNewsHitOut] = Field(default_factory=list)


class PayoutExcludePreview(BaseModel):
    """'걸린 거래 수익 빼고 지급' 미리 계산 (뉴스·양방 점검에 걸린 거래 중 이익 난 거래의 순손익 합계를 뺌, 같은 거래는 한 번)."""

    gross_profit: float
    excluded_profit: float
    payable_profit: float
    profit_split_pct: float
    trader_share: float
    amount: float
    full_amount: float = Field(description="승인(전액) 때 실지급액")
    available: bool = Field(description="뺀 뒤 지급할 금액이 남는지")


class PayoutNewsCheckDetail(BaseModel):
    exclude_preview: PayoutExcludePreview | None = None
    payout_mode: str = "FULL"
    excluded_profit: float = 0
    approve_note: str | None = None
    current: PayoutNewsCheckOut | None = None
    previous: list[PayoutNewsCheckOut] = Field(default_factory=list)


class PayoutHedgeCheckSummary(BaseModel):
    """양방(헤지) 거래 점검 요약 (WAITING=점검 대기, CLEAN=짝 없음, HITS=다른 펀디드 계좌와 짝 있음)."""

    id: int
    status: str
    complete: bool | None = None
    paired_trades_count: int = Field(default=0, description="짝이 있는 신청 계좌 거래 수 (중복 없이)")
    pairs_count: int = 0
    counter_accounts_count: int = 0
    paired_profit: float = Field(default=0, description="짝이 있는 신청 계좌 거래의 순손익 합계")
    checked_at: datetime | None = None


class PayoutHedgePairOut(BaseModel):
    mt4_order: int
    symbol: str | None = None
    volume: float | None = None
    action: str
    open_time: datetime | None = None
    close_time: datetime | None = None
    is_open: bool = False
    trade_profit: float = Field(description="신청 계좌 거래의 순손익 (손익+수수료+스왑)")
    counter_account_id: uuid.UUID
    counter_mt4_login: int | None = None
    counter_account_status: str | None = None
    counter_user_uid: str | None = None
    counter_user_email: str | None = None
    counter_mt4_order: int
    counter_action: str
    counter_open_time: datetime | None = None
    counter_close_time: datetime | None = None
    counter_profit: float | None = None
    open_diff_seconds: float | None = None
    close_diff_seconds: float | None = None
    close_match: bool = False
    pnl_match: bool = False
    same_user: bool = False
    same_ips: list[str] = Field(default_factory=list)
    referral: str | None = Field(default=None, description="SPONSOR(상대가 신청 회원의 추천인) | SPONSORED(신청 회원이 상대의 추천인)")


class PayoutHedgeCheckOut(PayoutHedgeCheckSummary):
    payout_request_id: int
    period_from: datetime
    period_to: datetime
    open_window_seconds: float
    close_window_seconds: float
    pnl_match_ratio: float
    incomplete_reasons: list[dict] = Field(default_factory=list)
    trades_count: int = 0
    trades_synced_at: datetime | None = None
    is_current: bool
    requested_by_email: str | None = None
    request_reason: str | None = None
    last_error: str | None = None
    created_at: datetime
    pairs: list[PayoutHedgePairOut] = Field(default_factory=list)


class PayoutHedgeCheckDetail(BaseModel):
    exclude_preview: PayoutExcludePreview | None = None
    payout_mode: str = "FULL"
    excluded_profit: float = 0
    approve_note: str | None = None
    info_requested_at: datetime | None = None
    info_requested_by_email: str | None = None
    info_request_message: str | None = None
    current: PayoutHedgeCheckOut | None = None
    previous: list[PayoutHedgeCheckOut] = Field(default_factory=list)


class PayoutHedgeInfoRequestIn(BaseModel):
    message: str = Field(max_length=2000, description="회원에게 보낼 소명 요청 내용 (메일 본문에 들어감)")


class PayoutApproveIn(BaseModel):
    mode: str = Field(
        default="FULL",
        description="FULL=승인(전액) | EXCLUDE_NEWS=걸린 거래(뉴스 거래·양방 의심 거래) 수익 빼고 지급",
    )
    note: str | None = Field(default=None, max_length=500, description="관리자 메모 (상태 이력에 남음)")


class PayoutNewsRecheckIn(BaseModel):
    reason: str | None = Field(default=None, max_length=500)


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
    payout_mode: str = Field(default="FULL", description="FULL=승인(전액) | EXCLUDE_NEWS=걸린 거래 수익 빼고 지급")
    excluded_profit: float = 0
    approve_note: str | None = None
    news_check: PayoutNewsCheckSummary | None = None
    hedge_check: PayoutHedgeCheckSummary | None = None
    info_requested_at: datetime | None = None
    info_request_message: str | None = None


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
    info_requested_count: int = Field(default=0, description="처리 대기 중 소명 요청을 보낸 건")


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
