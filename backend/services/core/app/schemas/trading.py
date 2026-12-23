import uuid
from datetime import date as Date, datetime
from typing import Literal

from pydantic import BaseModel, Field


class JoinChallengeRequest(BaseModel):
    quantity: int = Field(1, ge=1, le=10, description="한 번에 발급할 계좌 수 (1~10)")
    coupon_code: str | None = Field(None, max_length=30, description="쿠폰 코드 (먼저 POST /coupons/validate로 확인)")
    expected_total: float | None = Field(
        None, description="결제 창에 보인 총 결제 금액. 쿠폰을 쓸 때 실제 금액과 다르면 409 coupon_changed"
    )
    # 기존 웹이 보내던 값. 무시한다 (항상 새 계좌를 발급).
    mt4_login: int | None = None


class OrderAccountOut(BaseModel):
    account_id: str
    mt4_login: int | None
    # QUEUED: 발급 중 / DONE: 발급 완료 / FAILED: 발급 실패(환불됨)
    provision_status: str
    status: str
    start_at: datetime | None
    end_at: datetime | None


class OrderOut(BaseModel):
    order_id: str
    challenge_id: str
    challenge_name: str | None = None
    product_id: str
    product_name: str
    type_code: str | None
    quantity: int
    unit_price: float
    original_price: float
    discount_amount: float  # 상품 자체 할인 (원가 − 할인가)
    coupon_code: str | None = None
    coupon_discount_amount: float = 0.0
    total_price: float
    issued_quantity: int
    refunded_quantity: int
    refunded_amount: float
    # PENDING: 계좌 발급 중 / COMPLETED: 처리 끝(1개 이상 발급) / REFUNDED: 전부 발급 실패·환불
    status: str
    created_at: datetime
    completed_at: datetime | None
    accounts: list[OrderAccountOut] = []


class JoinChallengeResponse(OrderOut):
    ok: bool = True
    # 기존 응답 형태 호환. 계좌는 Worker가 발급하므로 결제 직후에는 비어 있다.
    participants: list[dict] = []
    total_asset: float


class OrderPage(BaseModel):
    items: list[OrderOut]
    total: int
    page: int
    size: int
    pages: int


class AccountListItem(BaseModel):
    mt4_login: int | None
    account_id: str
    user_id: str
    product_id: str
    product_name: str | None = None
    # 계좌 유형 (Starter·Professional·Elite·Prime). 펀디드 계좌는 원래 챌린지 상품 기준. 회원 목록에서만 채운다.
    account_type: str | None = None
    status: str
    provision_status: str
    tier: str
    type_code: str | None
    is_read_only: bool
    capital: float
    # 잔고·평가금액은 Worker가 MT4에서 수집한 최근 값. 수집 전이면 자본금(발급 완료) 또는 0.
    balance: float
    equity: float
    # 실현 수익 = 잔고 − 자본금 (기존 서버처럼 청산된 거래 기준)
    total_profit: float = 0
    # 미실현 포함 수익 = 평가금액 − 자본금
    floating_profit: float = 0
    equity_updated_at: datetime | None = None
    promoted_at: datetime | None = None
    failed_reason: str | None = None
    reason: str | None = None
    created_at: datetime
    challenge_id: str | None
    challenge_name: str | None
    start_date: datetime | None
    end_date: datetime | None
    user_email: str | None
    mt4_server: str
    # 대회가 시작되기 전에는 보여 주지 않는다 (발급 메일로는 바로 보낸다, 기존 서버와 같음)
    mt4_password: str | None = None
    leverage_override: int | None = None
    order_id: str | None
    # 양방향 거래 검토로 합격이 보류 중 (회원 화면 '결과 확인 중')
    result_pending: bool = False


class AccountPage(BaseModel):
    items: list[AccountListItem]
    total: int
    page: int
    size: int
    pages: int


class AccountDetail(AccountListItem):
    leverage: int | None
    available_balance: float = 0
    total_completed_payout: float = 0
    session_id: str | None
    session_name: str | None
    start_at: datetime | None
    end_at: datetime | None
    challenge_mt4_login: int | None
    user_name: str | None
    user_grade: str | None


class ProductCount(BaseModel):
    product_id: str
    product_name: str
    count: int


class ChallengeAccountSummary(BaseModel):
    total_challenges: int
    active_challenges: int
    passed_challenges: int
    failed_challenges: int
    provisioning: int
    by_product: list[ProductCount]


# ── 관리자 ──────────────────────────────────────────────────


class AdminOrderItem(BaseModel):
    id: str
    uid: str
    user_id: str
    user_email: str
    user_nickname: str
    challenge_id: str
    product_id: str
    product_name: str
    quantity: int
    unit_price: float
    coupon_code: str | None = None
    coupon_discount_amount: float = 0.0
    total_price: float
    issued_quantity: int
    refunded_quantity: int
    refunded_amount: float
    payment_method: str
    status: str
    created_at: datetime
    completed_at: datetime | None


class AdminOrderPage(BaseModel):
    items: list[AdminOrderItem]
    total: int
    page: int
    size: int
    pages: int


class OrderAccountCancel(BaseModel):
    """관리자가 주문을 취소한 기록."""

    cancelled_at: datetime
    reason: str | None
    admin_name: str | None


class AdminOrderAccount(OrderAccountOut):
    mt4_server: str
    provision_error: str | None
    issued_at: datetime | None
    paid_amount: float  # 이 계좌의 결제 몫 (쿠폰 할인 뒤)
    cancellable: bool
    cancel: OrderAccountCancel | None = None


class AdminOrderDetail(AdminOrderItem):
    challenge_name: str | None = None
    challenge_status: str | None = None
    challenge_start_at: datetime | None = None
    challenge_end_at: datetime | None = None
    cancel_blocked: str | None = None  # 주문 전체를 취소할 수 없는 이유 (없으면 null)
    accounts: list[AdminOrderAccount]


class OrderCancelPreviewIn(BaseModel):
    account_ids: list[uuid.UUID] = Field(min_length=1, max_length=50, description="취소할 계좌 (주문 상세의 accounts[].account_id)")


class OrderCancelIn(OrderCancelPreviewIn):
    reason: str = Field(min_length=1, max_length=500, description="취소 사유 (이력에 남고 회원에게는 보이지 않는다)")


class OrderCancelWallet(BaseModel):
    """취소로 지갑이 바뀌는 회원."""

    uid: str
    name: str | None
    kind: str  # REFUND(구매 회원 환불) | IB_COMMISSION | COUPON_COMMISSION | REFERRAL_REWARD (회수)
    amount: float
    balance_after: float


class OrderCancelResult(BaseModel):
    order_id: str
    status: str
    quantity: int
    refund_amount: float
    wallets: list[OrderCancelWallet]
    referral_reward: str | None  # REJECTED(지급 전 반려) | CLAWED_BACK(지갑에서 회수) | null(해당 없음)


class AdminOrderSummary(BaseModel):
    total_orders: int
    total_payment: float
    this_month_completed: int
    total_refunds: int
    provisioning_accounts: int


SalesPeriod = Literal["daily", "weekly", "monthly", "yearly"]


class SalesCell(BaseModel):
    quantity: int = 0
    amount: float = 0


class SalesColumn(BaseModel):
    product_id: str
    label: str
    price_usdt: float


class ChallengeSalesItem(BaseModel):
    date: str
    products: dict[str, SalesCell]
    subtotal: SalesCell = SalesCell()


class ChallengeSalesSummary(SalesCell):
    by_product: dict[str, SalesCell]


class ChallengeSalesReport(BaseModel):
    period: SalesPeriod
    columns: list[SalesColumn]
    items: list[ChallengeSalesItem]
    total: int
    page: int
    size: int
    pages: int
    summary: ChallengeSalesSummary


class ProfitSplit(BaseModel):
    trader_pct: float
    company_pct: float


class FundedSalesItem(BaseModel):
    date: str
    request_count: int = 0
    request_amount: float = 0
    trader_amount: float = 0
    company_amount: float = 0


class FundedSalesSummary(BaseModel):
    request_count: int = 0
    request_amount: float = 0
    trader_amount: float = 0
    company_amount: float = 0


class FundedSalesReport(BaseModel):
    period: SalesPeriod
    profit_split: ProfitSplit
    items: list[FundedSalesItem]
    total: int
    page: int
    size: int
    pages: int
    summary: FundedSalesSummary


# ── 관리자: 트레이딩 계좌 (트레이더 관리 > 계좌 관리) ─────────


class AdminAccount(AccountDetail):
    user_uid: str
    provision_error: str | None = None
    issued_at: datetime | None = None
    # 펀디드 계좌: 합격한 챌린지 계좌 id
    source_account_id: str | None = None
    # 챌린지 계좌 상세에만: 상품의 펀디드 발급 방법(AUTO|MANUAL)과 이 계좌로 만든 펀디드 계좌 (발급 실패 제외)
    funded_issue_method: str | None = None
    funded_account_id: str | None = None
    funded_mt4_login: int | None = None
    funded_provision_status: str | None = None
    funded_start_at: datetime | None = None


class AdminAccountPage(BaseModel):
    items: list[AdminAccount]
    total: int
    page: int
    size: int
    pages: int


class AdminAccountStats(BaseModel):
    tier: str
    total_accounts: int
    # 진행중 = 대회가 시작돼 거래 중인 ACTIVE 계좌
    in_progress_accounts: int
    total_capital: float


class AdminTrade(BaseModel):
    """MT4에서 수집한 청산 거래 한 건 (기존 서버 TradeOut과 같은 필드 + 청산가·진입 시각)."""

    deal_id: int  # MT4 주문번호
    date: datetime  # 청산 시각
    symbol: str
    action: str  # BUY | SELL
    volume: float
    price: float  # 진입가
    close_price: float | None = None
    open_time: datetime | None = None
    open_server_time: str | None = None  # 진입 시각 (MT4 서버 시각 YYYY-MM-DD HH:MM:SS)
    trading_date: Date | None = None  # 청산 시각의 거래일 (MT4 서버 날짜, 최소 거래일 판정 기준)
    open_trading_date: Date | None = None  # 진입 시각의 거래일 (MT4 서버 날짜)
    profit: float
    fee: float  # 수수료 (commission과 같은 값, 기존 화면 호환)
    commission: float = 0
    swap: float
    taxes: float = 0
    entry: str
    comment: str | None


class AdminTradePage(BaseModel):
    items: list[AdminTrade]
    total: int
    page: int
    size: int
    pages: int


# 웹 내 계좌 거래내역도 같은 모양이다.
AccountTrade = AdminTrade
AccountTradePage = AdminTradePage
