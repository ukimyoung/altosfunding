"""지갑·원장·입출금 요청·펀디드 수익 출금.

테이블 정의는 supabase/migrations/20261116050000_core_wallet_ledger.sql, 20261129010000_core_payout_requests.sql.
"""

import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import BigInteger, ForeignKey, Identity, Numeric, Sequence, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base

Money = Numeric(18, 2)
REQUEST_ID_SEQ = Sequence("wallet_request_id_seq", schema="core")


class LedgerAccount(Base):
    __tablename__ = "ledger_accounts"

    code: Mapped[str] = mapped_column(primary_key=True)
    name: Mapped[str]
    account_type: Mapped[str]
    description: Mapped[str | None]
    is_active: Mapped[bool] = mapped_column(server_default="true")
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class JournalEntry(Base):
    __tablename__ = "journal_entries"

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    entry_type: Mapped[str]
    reference_type: Mapped[str | None]
    reference_id: Mapped[str | None]
    description: Mapped[str]
    is_reversal: Mapped[bool] = mapped_column(server_default="false")
    reversed_entry_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("core.journal_entries.id"))
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("core.users.id"))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class JournalLine(Base):
    __tablename__ = "journal_lines"

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    journal_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("core.journal_entries.id"))
    account_code: Mapped[str] = mapped_column(ForeignKey("core.ledger_accounts.code"))
    user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("core.users.id"))
    debit: Mapped[Decimal] = mapped_column(Money, server_default="0")
    credit: Mapped[Decimal] = mapped_column(Money, server_default="0")
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class Wallet(Base):
    __tablename__ = "wallets"

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("core.users.id"))
    wallet_type: Mapped[str] = mapped_column(server_default="INTEGRATED")
    balance_usdt: Mapped[Decimal] = mapped_column(Money, server_default="0")
    is_active: Mapped[bool] = mapped_column(server_default="true")
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())


class WalletTransaction(Base):
    __tablename__ = "wallet_transactions"

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    wallet_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("core.wallets.id"))
    tx_type: Mapped[str]
    direction: Mapped[str]
    amount: Mapped[Decimal] = mapped_column(Money)
    balance_before: Mapped[Decimal] = mapped_column(Money)
    balance_after: Mapped[Decimal] = mapped_column(Money)
    counterpart_wallet_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("core.wallets.id"))
    tx_hash: Mapped[str | None]
    reference_type: Mapped[str | None]
    reference_id: Mapped[str | None]
    journal_entry_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("core.journal_entries.id"))
    description: Mapped[str]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class DepositRequest(Base):
    __tablename__ = "deposit_requests"

    id: Mapped[int] = mapped_column(BigInteger, REQUEST_ID_SEQ, primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("core.users.id"))
    amount: Mapped[Decimal] = mapped_column(Money)
    # USDT | KRW (20261205020000_core_krw_deposit_requests.sql). 원화 입금은 tx_hash·network가 없다.
    method: Mapped[str] = mapped_column(server_default="USDT")
    tx_hash: Mapped[str | None]
    network: Mapped[str | None]
    # USDT 입금 신청 때 회원 화면에 보인 입금 주소 (20261208010000_core_crypto_deposit_address.sql)
    deposit_address: Mapped[str | None]
    # PENDING | APPROVED | REJECTED | EXPIRED(원화 견적 기한 지남) | CANCELLED(회원 취소)
    status: Mapped[str] = mapped_column(server_default="PENDING")
    reject_reason: Mapped[str | None]
    # 반려 사유(영어). 비면 회원에게 한국어를 보여 준다 (20261209020000_core_wallet_reject_reasons.sql)
    reject_reason_en: Mapped[str | None]
    processed_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("core.users.id"))
    processed_at: Mapped[datetime | None]
    wallet_tx_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("core.wallet_transactions.id"))
    # ── 원화 입금 견적 (신청 때 고정) ──
    requested_usdt: Mapped[Decimal | None] = mapped_column(Money)
    krw_amount: Mapped[int | None] = mapped_column(BigInteger)
    krw_converted: Mapped[int | None] = mapped_column(BigInteger)
    krw_fee: Mapped[int | None] = mapped_column(BigInteger)
    base_rate: Mapped[Decimal | None] = mapped_column(Numeric(18, 4))
    applied_rate: Mapped[Decimal | None] = mapped_column(Numeric(18, 2))
    rate_source: Mapped[str | None]
    markup_pct: Mapped[Decimal | None] = mapped_column(Numeric(6, 2))
    fee_pct: Mapped[Decimal | None] = mapped_column(Numeric(6, 2))
    sender_name: Mapped[str | None]
    bank_snapshot: Mapped[dict | None] = mapped_column(JSONB)
    quote_expires_at: Mapped[datetime | None]
    # ── 원화 입금 승인 (관리자 확인값과 정산 결과) ──
    received_krw: Mapped[int | None] = mapped_column(BigInteger)
    received_at: Mapped[datetime | None]
    settled_rate: Mapped[Decimal | None] = mapped_column(Numeric(18, 2))
    settled_rate_basis: Mapped[str | None]
    fee_usdt: Mapped[Decimal | None] = mapped_column(Money)
    cancelled_at: Mapped[datetime | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())


class WithdrawalRequest(Base):
    __tablename__ = "withdrawal_requests"

    id: Mapped[int] = mapped_column(BigInteger, REQUEST_ID_SEQ, primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("core.users.id"))
    amount: Mapped[Decimal] = mapped_column(Money)
    fee: Mapped[Decimal] = mapped_column(Money, server_default="0")
    # USDT | KRW (20261205040000_core_krw_withdrawal_requests.sql). 원화 출금은 network·wallet_address가 없다.
    method: Mapped[str] = mapped_column(server_default="USDT")
    network: Mapped[str | None]
    wallet_address: Mapped[str | None]
    # REQUESTED | APPROVED | REJECTED | CANCELLED(원화 출금 회원 취소)
    status: Mapped[str] = mapped_column(server_default="REQUESTED")
    tx_hash: Mapped[str | None]
    rejected_reason: Mapped[str | None]
    rejected_reason_en: Mapped[str | None]
    processed_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("core.users.id"))
    processed_at: Mapped[datetime | None]
    hold_wallet_tx_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("core.wallet_transactions.id"))
    refund_wallet_tx_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("core.wallet_transactions.id"))
    # ── 원화 출금: 받는 계좌·견적 (신청 때 고정) ──
    bank_name: Mapped[str | None]
    account_number: Mapped[str | None]
    account_holder: Mapped[str | None]
    payout_krw: Mapped[int | None] = mapped_column(BigInteger)
    krw_converted: Mapped[int | None] = mapped_column(BigInteger)
    krw_fee: Mapped[int | None] = mapped_column(BigInteger)
    base_rate: Mapped[Decimal | None] = mapped_column(Numeric(18, 4))
    applied_rate: Mapped[Decimal | None] = mapped_column(Numeric(18, 2))
    rate_source: Mapped[str | None]
    markdown_pct: Mapped[Decimal | None] = mapped_column(Numeric(6, 2))
    fee_pct: Mapped[Decimal | None] = mapped_column(Numeric(6, 2))
    round_unit: Mapped[int | None]
    sent_at: Mapped[datetime | None]
    admin_memo: Mapped[str | None]
    cancelled_at: Mapped[datetime | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())


class UserBankAccount(Base):
    """회원이 마지막으로 쓴 원화 출금 계좌 (회원당 1개)."""

    __tablename__ = "user_bank_accounts"

    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("core.users.id"), primary_key=True)
    bank_name: Mapped[str]
    account_number: Mapped[str]
    account_holder: Mapped[str]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())


class PlatformConfigHistory(Base):
    __tablename__ = "platform_config_history"

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    scope: Mapped[str]
    key: Mapped[str]
    old_value: Mapped[object | None] = mapped_column(JSONB)
    new_value: Mapped[object] = mapped_column(JSONB)
    changed_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("core.users.id"))
    # 원화 입금 설정처럼 사유를 받는 설정만 채운다 (20261205010000_core_krw_deposit_settings.sql)
    reason: Mapped[str | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class FxRate(Base):
    """Worker가 모은 기준 환율 (1 USDT당 원). 원화 입금 견적에 쓴다."""

    __tablename__ = "fx_rates"

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    source: Mapped[str]
    pair: Mapped[str] = mapped_column(server_default="USDT/KRW")
    rate: Mapped[Decimal] = mapped_column(Numeric(18, 4))
    fetched_at: Mapped[datetime] = mapped_column(server_default=func.now())


class PayoutRequest(Base):
    """펀디드 수익 출금 신청 (REQUESTED → APPROVED → EXECUTED | REJECTED | FAILED)."""

    __tablename__ = "payout_requests"

    id: Mapped[int] = mapped_column(BigInteger, REQUEST_ID_SEQ, primary_key=True)
    account_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("core.trading_accounts.id"))
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("core.users.id"))
    mt4_login: Mapped[int] = mapped_column(BigInteger)
    capital: Mapped[Decimal] = mapped_column(Money)
    balance_at_request: Mapped[Decimal] = mapped_column(Money)
    gross_profit: Mapped[Decimal] = mapped_column(Money)
    profit_split_pct: Mapped[Decimal] = mapped_column(Numeric(9, 4))
    trader_share: Mapped[Decimal] = mapped_column(Money)
    fee: Mapped[Decimal] = mapped_column(Money, server_default="0")
    amount: Mapped[Decimal] = mapped_column(Money)
    currency: Mapped[str] = mapped_column(server_default="USDT")
    network: Mapped[str | None]
    wallet_address: Mapped[str | None]
    status: Mapped[str] = mapped_column(server_default="REQUESTED")
    approved_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("core.users.id"))
    approved_at: Mapped[datetime | None]
    rejected_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("core.users.id"))
    rejected_at: Mapped[datetime | None]
    rejected_reason: Mapped[str | None]
    rejected_reason_en: Mapped[str | None]
    mt4_ticket: Mapped[int | None] = mapped_column(BigInteger)
    mt4_deducted_at: Mapped[datetime | None]
    executed_at: Mapped[datetime | None]
    wallet_tx_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("core.wallet_transactions.id"))
    journal_entry_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("core.journal_entries.id"))
    last_error: Mapped[str | None]
    # 승인 방식 (20261214030000): FULL | EXCLUDE_NEWS(뉴스·양방 점검에 걸린 거래 이익을 빼고 지급, 양방은 20261214040000부터)
    payout_mode: Mapped[str] = mapped_column(server_default="FULL")
    excluded_profit: Mapped[Decimal] = mapped_column(Money, server_default="0")
    news_check_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("core.payout_news_checks.id"))
    approve_note: Mapped[str | None]
    # 양방(헤지) 거래 점검 (20261214040000): 승인 때 본 결과, 소명 요청
    hedge_check_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("core.payout_hedge_checks.id"))
    info_requested_at: Mapped[datetime | None]
    info_requested_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("core.users.id"))
    info_request_message: Mapped[str | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())


class PayoutRequestHistory(Base):
    __tablename__ = "payout_request_history"

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    payout_request_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("core.payout_requests.id"))
    from_status: Mapped[str | None]
    to_status: Mapped[str]
    actor_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("core.users.id"))
    note: Mapped[str | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
