"""할인 쿠폰과 사용 내역. 테이블 정의는 supabase/migrations/20261222150000_core_coupons.sql."""

import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import BigInteger, ForeignKey, Identity, Numeric, String, func
from sqlalchemy.dialects.postgresql import ARRAY, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base

Money = Numeric(18, 2)
Rate = Numeric(5, 4)
_UUID = UUID(as_uuid=True)


class Coupon(Base):
    __tablename__ = "coupons"

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    code: Mapped[str] = mapped_column(unique=True)
    name: Mapped[str]
    issuer_type: Mapped[str]
    partner_id: Mapped[uuid.UUID | None] = mapped_column(_UUID, ForeignKey("core.users.id"))
    discount_rate: Mapped[Decimal] = mapped_column(Rate)
    commission_rate: Mapped[Decimal] = mapped_column(Rate, server_default="0")
    applicable_tiers: Mapped[list[str]] = mapped_column(ARRAY(String), server_default="{}")
    max_uses: Mapped[int]
    used_count: Mapped[int] = mapped_column(server_default="0")
    valid_from: Mapped[date]
    valid_until: Mapped[date]
    is_active: Mapped[bool] = mapped_column(server_default="true")
    note: Mapped[str | None]
    created_by: Mapped[uuid.UUID | None] = mapped_column(_UUID, ForeignKey("core.users.id"))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(_UUID, ForeignKey("core.users.id"))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())


class CouponUsage(Base):
    __tablename__ = "coupon_usages"

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    coupon_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("core.coupons.id"))
    user_id: Mapped[uuid.UUID] = mapped_column(_UUID, ForeignKey("core.users.id"))
    order_id: Mapped[str] = mapped_column(ForeignKey("core.challenge_orders.id"), unique=True)
    original_amount: Mapped[Decimal] = mapped_column(Money)
    discount_rate: Mapped[Decimal] = mapped_column(Rate)
    discount_amount: Mapped[Decimal] = mapped_column(Money)
    final_amount: Mapped[Decimal] = mapped_column(Money)
    partner_id: Mapped[uuid.UUID | None] = mapped_column(_UUID, ForeignKey("core.users.id"))
    commission_rate: Mapped[Decimal] = mapped_column(Rate, server_default="0")
    commission_amount: Mapped[Decimal] = mapped_column(Money, server_default="0")
    wallet_tx_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("core.wallet_transactions.id"))
    journal_entry_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("core.journal_entries.id"))
    status: Mapped[str] = mapped_column(server_default="USED")
    refunded_amount: Mapped[Decimal] = mapped_column(Money, server_default="0")
    refunded_discount_amount: Mapped[Decimal] = mapped_column(Money, server_default="0")
    clawed_back_amount: Mapped[Decimal] = mapped_column(Money, server_default="0")
    refunded_at: Mapped[datetime | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())
