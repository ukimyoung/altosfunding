"""양방향 거래 검토 관리자 API 응답 (app.services.hedge_review)."""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel


class HedgeReviewOut(BaseModel):
    id: uuid.UUID
    status: str
    mode: str
    account_id: uuid.UUID
    mt4_login: int | None = None
    account_status: str
    product_id: str | None = None
    product_name: str | None = None
    challenge_id: str | None = None
    user_id: uuid.UUID | None = None
    user_email: str | None = None
    user_name: str | None = None
    pairs_count: int
    counterpart_accounts: int
    same_user: bool
    same_ip: bool
    referral: bool
    created_at: datetime
    deadline_at: datetime | None = None
    overdue: bool = False
    info_requested_at: datetime | None = None
    info_request_message: str | None = None
    decided_at: datetime | None = None
    decided_by: str | None = None
    decision_reason: str | None = None
    member_note: str | None = None


class HedgeReviewPage(BaseModel):
    items: list[HedgeReviewOut]
    total: int
    page: int
    size: int
    pages: int
    counts: dict[str, int]
    overdue: int


class HedgeEvaluationOut(BaseModel):
    result: str
    equity: Decimal
    profit: Decimal
    profit_rate: Decimal
    period_start: datetime
    period_end: datetime
    evaluated_at: datetime
    checks: list[dict[str, Any]] = []


class HedgePairOut(BaseModel):
    mt4_order: int
    symbol: str | None = None
    volume: Decimal | None = None
    action: str
    open_time: datetime | None = None
    close_time: datetime | None = None
    profit: Decimal | None = None
    counter_account_id: uuid.UUID
    counter_mt4_login: int | None = None
    counter_mt4_order: int
    counter_action: str
    counter_open_time: datetime | None = None
    counter_close_time: datetime | None = None
    counter_profit: Decimal | None = None
    open_diff_seconds: Decimal
    close_diff_seconds: Decimal | None = None
    close_match: bool
    pnl_match: bool


class HedgeCounterpartOut(BaseModel):
    account_id: uuid.UUID
    mt4_login: int | None = None
    account_status: str
    challenge_id: str | None = None
    user_id: uuid.UUID | None = None
    user_email: str | None = None
    user_name: str | None = None
    same_user: bool
    same_ips: list[str] = []
    referral: str | None = None
    pairs_count: int
    profit: float


class HedgeTradePairRef(BaseModel):
    mt4_login: int | None = None
    mt4_order: int
    open_diff_seconds: Decimal


class HedgeTradeOut(BaseModel):
    mt4_order: int
    symbol: str | None = None
    volume: Decimal | None = None
    action: str
    is_open: bool = False
    open_time: datetime | None = None
    close_time: datetime | None = None
    open_price: Decimal | None = None
    close_price: Decimal | None = None
    profit: Decimal | None = None
    commission: Decimal | None = None
    swap: Decimal | None = None
    pairs: list[HedgeTradePairRef] = []


class HedgeHistoryOut(BaseModel):
    action: str
    from_status: str | None = None
    to_status: str | None = None
    reason: str | None = None
    admin_email: str | None = None
    created_at: datetime


class HedgeReviewDetail(HedgeReviewOut):
    capital: Decimal | None = None
    evaluation: HedgeEvaluationOut | None = None
    pairs: list[HedgePairOut] = []
    counterparts: list[HedgeCounterpartOut] = []
    trades: list[HedgeTradeOut] = []
    trades_limit: int = 500
    history: list[HedgeHistoryOut] = []


class HedgeReasonIn(BaseModel):
    reason: str | None = None


class HedgeInfoRequestIn(BaseModel):
    message: str | None = None


class HedgeNoteIn(BaseModel):
    note: str | None = None
