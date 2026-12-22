"""챌린지 주문·트레이딩(MT4) 계좌·MT4 계좌번호 기록.

테이블 정의는 supabase/migrations/20261118040000_core_challenge_orders.sql.
"""

import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import BigInteger, ForeignKey, Numeric, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base

Money = Numeric(18, 2)


class ChallengeOrder(Base):
    __tablename__ = "challenge_orders"

    id: Mapped[str] = mapped_column(primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("core.users.id"))
    challenge_id: Mapped[str] = mapped_column(ForeignKey("core.challenges.id"))
    product_id: Mapped[str] = mapped_column(ForeignKey("core.products.id"))
    product_name: Mapped[str]
    type_code: Mapped[str | None]
    quantity: Mapped[int]
    original_unit_price: Mapped[Decimal] = mapped_column(Money)
    unit_price: Mapped[Decimal] = mapped_column(Money)
    original_price: Mapped[Decimal] = mapped_column(Money)
    discount_amount: Mapped[Decimal] = mapped_column(Money, server_default="0")
    total_price: Mapped[Decimal] = mapped_column(Money)
    coupon_code: Mapped[str | None]
    coupon_discount_amount: Mapped[Decimal] = mapped_column(Money, server_default="0")
    payment_method: Mapped[str] = mapped_column(server_default="WALLET")
    issued_quantity: Mapped[int] = mapped_column(server_default="0")
    refunded_quantity: Mapped[int] = mapped_column(server_default="0")
    refunded_amount: Mapped[Decimal] = mapped_column(Money, server_default="0")
    status: Mapped[str] = mapped_column(server_default="PENDING")
    wallet_tx_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("core.wallet_transactions.id"))
    journal_entry_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("core.journal_entries.id"))
    completed_at: Mapped[datetime | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())


class TradingAccount(Base):
    __tablename__ = "trading_accounts"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=func.gen_random_uuid()
    )
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("core.users.id"))
    product_id: Mapped[str] = mapped_column(ForeignKey("core.products.id"))
    challenge_id: Mapped[str | None] = mapped_column(ForeignKey("core.challenges.id"))
    order_id: Mapped[str | None] = mapped_column(ForeignKey("core.challenge_orders.id"))
    tier: Mapped[str]
    mt4_server: Mapped[str]
    mt4_group: Mapped[str]
    mt4_login: Mapped[int | None] = mapped_column(BigInteger)
    # 상품 레버리지를 그대로 복사한다. 상품이 비어 있으면 null.
    leverage: Mapped[int | None]
    capital: Mapped[Decimal] = mapped_column(Money)
    type_code: Mapped[str | None]
    unit_price: Mapped[Decimal] = mapped_column(Money, server_default="0")
    status: Mapped[str] = mapped_column(server_default="PENDING")
    is_read_only: Mapped[bool] = mapped_column(server_default="true")
    provision_status: Mapped[str] = mapped_column(server_default="QUEUED")
    provision_error: Mapped[str | None]
    mt4_create_attempted_at: Mapped[datetime | None]
    mt4_created_at: Mapped[datetime | None]
    capital_deposit_attempted_at: Mapped[datetime | None]
    capital_deposited_at: Mapped[datetime | None]
    capital_order_id: Mapped[int | None] = mapped_column(BigInteger)
    password_encrypted: Mapped[str | None]
    investor_password_encrypted: Mapped[str | None]
    start_at: Mapped[datetime | None]
    end_at: Mapped[datetime | None]
    refund_wallet_tx_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("core.wallet_transactions.id"))
    issued_at: Mapped[datetime | None]
    # MT4에서 수집한 최근 잔고·평가금액 (20261119030000). 수집 전이면 None.
    balance: Mapped[Decimal | None] = mapped_column(Money)
    equity: Mapped[Decimal | None] = mapped_column(Money)
    credit: Mapped[Decimal | None] = mapped_column(Money)
    margin: Mapped[Decimal | None] = mapped_column(Money)
    free_margin: Mapped[Decimal | None] = mapped_column(Money)
    margin_level: Mapped[Decimal | None] = mapped_column(Money)
    equity_updated_at: Mapped[datetime | None]
    # 펀디드 Daily Loss 위반으로 이 시각(다음 거래일 시작)까지 거래 정지 (상태는 ACTIVE 유지)
    trading_halted_until: Mapped[datetime | None]
    # 펀디드 계좌: 합격한 챌린지 계좌 id (20261120050000)
    source_account_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("core.trading_accounts.id")
    )
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())


class Mt4AccountIssuedHistory(Base):
    __tablename__ = "mt4_account_issued_history"

    mt4_server: Mapped[str] = mapped_column(primary_key=True)
    mt4_login: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    product_id: Mapped[str | None] = mapped_column(ForeignKey("core.products.id"))
    account_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("core.trading_accounts.id"))
    status: Mapped[str]
    reason: Mapped[str | None]
    # SYSTEM: 발급 과정에서 자동 기록 / ADMIN: 관리자가 블랙리스트로 등록·전환 (20261118060000)
    source: Mapped[str] = mapped_column(server_default="SYSTEM")
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("core.users.id"))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())


class TradingAccountStatusHistory(Base):
    """관리자가 바꾼 계좌 상태 이력 (20261119020000)."""

    __tablename__ = "trading_account_status_history"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    account_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("core.trading_accounts.id"))
    action: Mapped[str]
    from_status: Mapped[str]
    to_status: Mapped[str]
    reason: Mapped[str | None]
    changed_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("core.users.id"))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class TradingAccountTrade(Base):
    """MT4에서 수집한 주문 (거래·잔고 입출금). 미결 포지션은 is_open (20261119030000)."""

    __tablename__ = "trading_account_trades"

    account_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("core.trading_accounts.id"), primary_key=True
    )
    mt4_order: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    mt4_login: Mapped[int] = mapped_column(BigInteger)
    type: Mapped[str]
    action: Mapped[str]
    is_open: Mapped[bool] = mapped_column(server_default="false")
    symbol: Mapped[str | None]
    volume: Mapped[Decimal] = mapped_column(Numeric(18, 4), server_default="0")
    open_time: Mapped[datetime | None]
    open_price: Mapped[Decimal | None] = mapped_column(Numeric(20, 6))
    close_time: Mapped[datetime | None]
    close_price: Mapped[Decimal | None] = mapped_column(Numeric(20, 6))
    stop_loss: Mapped[Decimal | None] = mapped_column(Numeric(20, 6))
    take_profit: Mapped[Decimal | None] = mapped_column(Numeric(20, 6))
    profit: Mapped[Decimal] = mapped_column(Money, server_default="0")
    commission: Mapped[Decimal] = mapped_column(Money, server_default="0")
    swap: Mapped[Decimal] = mapped_column(Money, server_default="0")
    taxes: Mapped[Decimal] = mapped_column(Money, server_default="0")
    contract_size: Mapped[Decimal | None] = mapped_column(Numeric(18, 4))
    base_currency: Mapped[str | None]
    quote_currency: Mapped[str | None]
    comment: Mapped[str | None]
    reason: Mapped[str | None]
    raw: Mapped[dict | None] = mapped_column(JSONB)
    first_seen_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now())


class TradingAccountSync(Base):
    """계좌별 MT4 수집 상태 (커서·마지막 성공/실패) (20261119030000)."""

    __tablename__ = "trading_account_sync"

    account_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("core.trading_accounts.id"), primary_key=True
    )
    last_close_time: Mapped[datetime | None]
    last_synced_at: Mapped[datetime | None]
    last_trades_count: Mapped[int] = mapped_column(server_default="0")
    last_error: Mapped[str | None]
    last_error_at: Mapped[datetime | None]
    consecutive_failures: Mapped[int] = mapped_column(server_default="0")
    last_snapshot_at: Mapped[datetime | None]
    inactive_since: Mapped[datetime | None]
    final_synced_at: Mapped[datetime | None]
    # 마지막으로 거래 내역을 받을 때의 잔고 값 (1분 펀디드 수집 변화 감지, 20261217110000)
    last_balance_key: Mapped[str | None]
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now())


class TradingAccountEquitySnapshot(Base):
    """잔고·평가금액 이력 (20261119030000)."""

    __tablename__ = "trading_account_equity_snapshots"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    account_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("core.trading_accounts.id"))
    taken_at: Mapped[datetime] = mapped_column(server_default=func.now())
    balance: Mapped[Decimal] = mapped_column(Money)
    equity: Mapped[Decimal] = mapped_column(Money)
    credit: Mapped[Decimal | None] = mapped_column(Money)
    margin: Mapped[Decimal | None] = mapped_column(Money)
    free_margin: Mapped[Decimal | None] = mapped_column(Money)
    margin_level: Mapped[Decimal | None] = mapped_column(Money)


class ChallengeEvaluation(Base):
    """백오피스 Leaderboard '확인하기' 판정 결과 (20261120010000). 계좌별 마지막 줄이 현재 판정."""

    __tablename__ = "challenge_evaluations"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    account_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("core.trading_accounts.id"))
    challenge_id: Mapped[str] = mapped_column(ForeignKey("core.challenges.id"))
    ruleset_id: Mapped[str | None] = mapped_column(ForeignKey("core.rulesets.id"))
    result: Mapped[str]
    period_start: Mapped[datetime]
    period_end: Mapped[datetime]
    capital: Mapped[Decimal] = mapped_column(Money)
    equity: Mapped[Decimal] = mapped_column(Money)
    profit: Mapped[Decimal] = mapped_column(Money)
    profit_rate: Mapped[Decimal] = mapped_column(Numeric(12, 4))
    trades_count: Mapped[int] = mapped_column(server_default="0")
    open_positions: Mapped[int] = mapped_column(server_default="0")
    checks: Mapped[list] = mapped_column(JSONB, server_default="[]")
    rules_applied: Mapped[int] = mapped_column(server_default="0")
    evaluated_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("core.users.id"))
    # MANUAL: 관리자 '확인하기' | AUTO: 대회 종료 후 Worker 자동 판정 (20261120030000)
    source: Mapped[str] = mapped_column(server_default="MANUAL")
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class AccountRiskState(Base):
    """계좌별 룰 감시 상태 (Max Drawdown 기준선, 진행 중 거래일) (20261120030000)."""

    __tablename__ = "account_risk_state"

    account_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("core.trading_accounts.id"), primary_key=True
    )
    ruleset_id: Mapped[str | None] = mapped_column(ForeignKey("core.rulesets.id"))
    capital: Mapped[Decimal] = mapped_column(Money)
    dd_amount: Mapped[Decimal | None] = mapped_column(Money)
    dd_floor: Mapped[Decimal | None] = mapped_column(Money)
    peak_close_equity: Mapped[Decimal | None] = mapped_column(Money)
    current_trading_date: Mapped[date]
    day_start_balance: Mapped[Decimal] = mapped_column(Money)
    day_start_equity: Mapped[Decimal] = mapped_column(Money)
    last_equity: Mapped[Decimal | None] = mapped_column(Money)
    last_checked_at: Mapped[datetime | None]
    # 마감 순간 값 (20261202010000): 마감 직후 첫 평가금액 조회 값. Max Drawdown은 이 값으로 판정한다.
    close_checked_date: Mapped[date | None]
    close_balance: Mapped[Decimal | None] = mapped_column(Money)
    close_equity: Mapped[Decimal | None] = mapped_column(Money)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())


class AccountDailyStat(Base):
    """계좌 × 거래일 결산 (20261120030000)."""

    __tablename__ = "account_daily_stats"

    account_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("core.trading_accounts.id"), primary_key=True
    )
    trading_date: Mapped[date] = mapped_column(primary_key=True)
    period_start: Mapped[datetime]
    period_end: Mapped[datetime]
    start_balance: Mapped[Decimal] = mapped_column(Money)
    start_equity: Mapped[Decimal] = mapped_column(Money)
    close_balance: Mapped[Decimal] = mapped_column(Money)
    close_equity: Mapped[Decimal] = mapped_column(Money)
    day_pnl: Mapped[Decimal] = mapped_column(Money)
    low_equity: Mapped[Decimal | None] = mapped_column(Money)
    high_equity: Mapped[Decimal | None] = mapped_column(Money)
    fills_count: Mapped[int] = mapped_column(server_default="0")
    is_trading_day: Mapped[bool] = mapped_column(server_default="false")
    dd_floor_before: Mapped[Decimal | None] = mapped_column(Money)
    dd_floor_after: Mapped[Decimal | None] = mapped_column(Money)
    closed_at: Mapped[datetime] = mapped_column(server_default=func.now())


class RuleViolation(Base):
    """룰 위반 기록 (20261120030000)."""

    __tablename__ = "rule_violations"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    account_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("core.trading_accounts.id"))
    challenge_id: Mapped[str | None] = mapped_column(ForeignKey("core.challenges.id"))
    rule_key: Mapped[str]
    severity: Mapped[str]
    trading_date: Mapped[date]
    detected_at: Mapped[datetime] = mapped_column(server_default=func.now())
    observed_value: Mapped[Decimal | None] = mapped_column(Numeric(18, 4))
    limit_value: Mapped[Decimal | None] = mapped_column(Numeric(18, 4))
    detail: Mapped[str | None]
    ruleset_snapshot: Mapped[dict] = mapped_column(JSONB, server_default="{}")
    mode: Mapped[str] = mapped_column(server_default="SHADOW")
    action: Mapped[str] = mapped_column(server_default="NONE")
    status: Mapped[str] = mapped_column(server_default="OPEN")
    reviewed_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("core.users.id"))
    reviewed_at: Mapped[datetime | None]
    review_note: Mapped[str | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class HedgeCheck(Base):
    """계좌 간 양방향 거래 점검 기록, 계좌당 한 줄 (20261204010000)."""

    __tablename__ = "hedge_checks"

    account_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("core.trading_accounts.id"), primary_key=True
    )
    challenge_id: Mapped[str | None] = mapped_column(ForeignKey("core.challenges.id"))
    user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("core.users.id"))
    period_start: Mapped[datetime | None]
    period_end: Mapped[datetime | None]
    pairs_count: Mapped[int] = mapped_column(server_default="0")
    counterpart_accounts: Mapped[int] = mapped_column(server_default="0")
    refreshed_ok: Mapped[int] = mapped_column(server_default="0")
    refreshed_failed: Mapped[int] = mapped_column(server_default="0")
    review_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("core.hedge_reviews.id"))
    checked_at: Mapped[datetime] = mapped_column(server_default=func.now())


class HedgeReview(Base):
    """양방향 거래 검토 건: 짝이 있는 계좌마다 하나 (20261204010000)."""

    __tablename__ = "hedge_reviews"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, server_default=func.gen_random_uuid())
    account_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("core.trading_accounts.id"))
    challenge_id: Mapped[str | None] = mapped_column(ForeignKey("core.challenges.id"))
    user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("core.users.id"))
    status: Mapped[str] = mapped_column(server_default="OPEN")
    mode: Mapped[str] = mapped_column(server_default="SHADOW")
    pairs_count: Mapped[int] = mapped_column(server_default="0")
    counterpart_accounts: Mapped[int] = mapped_column(server_default="0")
    same_user: Mapped[bool] = mapped_column(server_default="false")
    same_ip: Mapped[bool] = mapped_column(server_default="false")
    referral: Mapped[bool] = mapped_column(server_default="false")
    decided_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("core.users.id"))
    decided_at: Mapped[datetime | None]
    decision_reason: Mapped[str | None]
    member_note: Mapped[str | None]
    deadline_at: Mapped[datetime | None]
    info_requested_at: Mapped[datetime | None]
    info_request_message: Mapped[str | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now())


class HedgeReviewPair(Base):
    """양방향 거래 짝 한 건 (20261204010000)."""

    __tablename__ = "hedge_review_pairs"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    review_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("core.hedge_reviews.id"))
    account_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("core.trading_accounts.id"))
    mt4_order: Mapped[int] = mapped_column(BigInteger)
    counter_account_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("core.trading_accounts.id"))
    counter_mt4_order: Mapped[int] = mapped_column(BigInteger)
    counter_user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("core.users.id"))
    counter_challenge_id: Mapped[str | None]
    symbol: Mapped[str | None]
    volume: Mapped[Decimal | None] = mapped_column(Numeric(18, 4))
    action: Mapped[str]
    counter_action: Mapped[str]
    open_time: Mapped[datetime | None]
    counter_open_time: Mapped[datetime | None]
    close_time: Mapped[datetime | None]
    counter_close_time: Mapped[datetime | None]
    profit: Mapped[Decimal | None] = mapped_column(Money)
    counter_profit: Mapped[Decimal | None] = mapped_column(Money)
    open_diff_seconds: Mapped[Decimal] = mapped_column(Numeric(10, 3))
    close_diff_seconds: Mapped[Decimal | None] = mapped_column(Numeric(10, 3))
    close_match: Mapped[bool] = mapped_column(server_default="false")
    pnl_match: Mapped[bool] = mapped_column(server_default="false")
    evidence: Mapped[dict] = mapped_column(JSONB, server_default="{}")
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class HedgeReviewHistory(Base):
    """양방향 거래 검토 처리 이력 (20261204020000)."""

    __tablename__ = "hedge_review_history"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    review_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("core.hedge_reviews.id"))
    action: Mapped[str]
    from_status: Mapped[str | None]
    to_status: Mapped[str | None]
    reason: Mapped[str | None]
    admin_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("core.users.id"))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class EodFlattenRun(Base):
    """장 마감 전 챌린지 포지션 강제 청산 실행 기록, 거래일(MT4 서버 날짜)당 1행 (20261221100000)."""

    __tablename__ = "eod_flatten_runs"

    trading_date: Mapped[date] = mapped_column(primary_key=True)
    started_at: Mapped[datetime] = mapped_column(server_default=func.now())
    finished_at: Mapped[datetime | None]
    claimed_by: Mapped[str | None]
    heartbeat_at: Mapped[datetime] = mapped_column(server_default=func.now())
    targets: Mapped[int] = mapped_column(server_default="0")
    closed: Mapped[int] = mapped_column(server_default="0")
    failed: Mapped[int] = mapped_column(server_default="0")
    skipped: Mapped[int] = mapped_column(server_default="0")
    result: Mapped[dict] = mapped_column(JSONB, server_default="{}")


class EodFlattenAccount(Base):
    """강제 청산 계좌별 호출 기록. started_at~finished_at 사이 청산 체결은 거래일 계산에서 뺀다 (20261221100000)."""

    __tablename__ = "eod_flatten_accounts"

    trading_date: Mapped[date] = mapped_column(ForeignKey("core.eod_flatten_runs.trading_date"), primary_key=True)
    account_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("core.trading_accounts.id"), primary_key=True
    )
    mt4_login: Mapped[int] = mapped_column(BigInteger)
    started_at: Mapped[datetime]
    finished_at: Mapped[datetime | None]
    ok: Mapped[bool | None]
    error: Mapped[str | None]
