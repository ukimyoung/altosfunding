"""뉴스 발표 일정 (20261214010000_core_news_calendar.sql). 설명은 마이그레이션 주석 참고."""

import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import BigInteger, Date, ForeignKey, Identity, Numeric, func
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, TEXT, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base

_UUID = UUID(as_uuid=True)


class NewsScope(Base):
    __tablename__ = "news_scopes"

    code: Mapped[str] = mapped_column(primary_key=True)
    name_ko: Mapped[str]
    name_en: Mapped[str]
    description: Mapped[str | None]
    sort: Mapped[int] = mapped_column(server_default="0")


class NewsEventType(Base):
    __tablename__ = "news_event_types"

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    code: Mapped[str]
    scope_code: Mapped[str] = mapped_column(ForeignKey("core.news_scopes.code"))
    name_ko: Mapped[str]
    name_en: Mapped[str]
    category: Mapped[str] = mapped_column(server_default="OTHER")
    is_active: Mapped[bool] = mapped_column(server_default="true")
    sort: Mapped[int] = mapped_column(server_default="0")
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_by: Mapped[uuid.UUID | None] = mapped_column(_UUID, ForeignKey("core.users.id"))


class NewsEventAlias(Base):
    __tablename__ = "news_event_aliases"

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    event_type_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("core.news_event_types.id", ondelete="CASCADE"))
    provider: Mapped[str] = mapped_column(server_default="FOREX_FACTORY")
    country: Mapped[str]
    title: Mapped[str]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class NewsScopeSymbol(Base):
    __tablename__ = "news_scope_symbols"

    symbol_base: Mapped[str] = mapped_column(primary_key=True)
    scope_codes: Mapped[list[str]] = mapped_column(ARRAY(TEXT), server_default="{}")
    note: Mapped[str | None]
    updated_by: Mapped[uuid.UUID | None] = mapped_column(_UUID, ForeignKey("core.users.id"))
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now())


class NewsCalendarImport(Base):
    __tablename__ = "news_calendar_imports"

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    provider: Mapped[str] = mapped_column(server_default="FOREX_FACTORY")
    file_name: Mapped[str | None]
    file_format: Mapped[str]
    file_sha256: Mapped[str]
    week_start: Mapped[date]
    total_rows: Mapped[int] = mapped_column(server_default="0")
    restricted_rows: Mapped[int] = mapped_column(server_default="0")
    reference_rows: Mapped[int] = mapped_column(server_default="0")
    inserted: Mapped[int] = mapped_column(server_default="0")
    updated: Mapped[int] = mapped_column(server_default="0")
    cancelled: Mapped[int] = mapped_column(server_default="0")
    restored: Mapped[int] = mapped_column(server_default="0")
    kept_manual: Mapped[int] = mapped_column(server_default="0")
    uploaded_by: Mapped[uuid.UUID | None] = mapped_column(_UUID, ForeignKey("core.users.id"))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class NewsCalendarWeek(Base):
    __tablename__ = "news_calendar_weeks"

    week_start: Mapped[date] = mapped_column(primary_key=True)
    last_import_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("core.news_calendar_imports.id"))
    last_imported_at: Mapped[datetime | None]
    confirmed_by: Mapped[uuid.UUID | None] = mapped_column(_UUID, ForeignKey("core.users.id"))
    confirmed_at: Mapped[datetime | None]
    note: Mapped[str | None]
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now())


class NewsEvent(Base):
    __tablename__ = "news_events"

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    event_type_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("core.news_event_types.id"))
    source: Mapped[str]
    country: Mapped[str]
    title: Mapped[str]
    impact: Mapped[str | None]
    scheduled_at: Mapped[datetime]
    time_unknown: Mapped[bool] = mapped_column(server_default="false")
    week_start: Mapped[date]
    status: Mapped[str] = mapped_column(server_default="SCHEDULED")
    manual_override: Mapped[bool] = mapped_column(server_default="false")
    import_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("core.news_calendar_imports.id"))
    created_by: Mapped[uuid.UUID | None] = mapped_column(_UUID, ForeignKey("core.users.id"))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(_UUID, ForeignKey("core.users.id"))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now())


class NewsEventHistory(Base):
    __tablename__ = "news_event_history"

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    event_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("core.news_events.id", ondelete="CASCADE"))
    action: Mapped[str]
    before: Mapped[dict | None] = mapped_column(JSONB)
    after: Mapped[dict | None] = mapped_column(JSONB)
    reason: Mapped[str | None]
    import_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("core.news_calendar_imports.id"))
    changed_by: Mapped[uuid.UUID | None] = mapped_column(_UUID, ForeignKey("core.users.id"))
    changed_at: Mapped[datetime] = mapped_column(server_default=func.now())


class PayoutNewsCheck(Base):
    """출금 신청 1건의 뉴스 거래 점검 (20261214020000_core_payout_news_checks.sql)."""

    __tablename__ = "payout_news_checks"

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    payout_request_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("core.payout_requests.id"))
    account_id: Mapped[uuid.UUID] = mapped_column(_UUID, ForeignKey("core.trading_accounts.id"))
    period_from: Mapped[datetime]
    period_to: Mapped[datetime]
    before_seconds: Mapped[int]
    after_seconds: Mapped[int]
    status: Mapped[str] = mapped_column(server_default="WAITING")
    complete: Mapped[bool | None]
    incomplete_reasons: Mapped[list] = mapped_column(JSONB, server_default="[]")
    events_count: Mapped[int] = mapped_column(server_default="0")
    trades_count: Mapped[int] = mapped_column(server_default="0")
    hit_trades_count: Mapped[int] = mapped_column(server_default="0")
    hits_count: Mapped[int] = mapped_column(server_default="0")
    hit_profit: Mapped[Decimal] = mapped_column(Numeric(20, 2), server_default="0")
    unmapped_symbols: Mapped[list[str]] = mapped_column(ARRAY(TEXT), server_default="{}")
    empty_weeks: Mapped[list[date]] = mapped_column(ARRAY(Date), server_default="{}")
    unconfirmed_weeks: Mapped[list[date]] = mapped_column(ARRAY(Date), server_default="{}")
    trades_synced_at: Mapped[datetime | None]
    is_current: Mapped[bool] = mapped_column(server_default="true")
    requested_by: Mapped[uuid.UUID | None] = mapped_column(_UUID, ForeignKey("core.users.id"))
    request_reason: Mapped[str | None]
    last_error: Mapped[str | None]
    checked_at: Mapped[datetime | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now())


class PayoutNewsHit(Base):
    """점검에 걸린 거래 체결 1건 × 발표 1건."""

    __tablename__ = "payout_news_hits"

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    check_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("core.payout_news_checks.id"))
    mt4_order: Mapped[int] = mapped_column(BigInteger)
    symbol: Mapped[str | None]
    symbol_base: Mapped[str]
    trade_type: Mapped[str | None]
    volume: Mapped[Decimal | None] = mapped_column(Numeric(18, 4))
    leg: Mapped[str]
    exec_time: Mapped[datetime]
    close_reason: Mapped[str | None]
    trade_profit: Mapped[Decimal] = mapped_column(Numeric(20, 2), server_default="0")
    event_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("core.news_events.id"))
    event_type_code: Mapped[str | None]
    event_name: Mapped[str | None]
    scope_code: Mapped[str | None]
    scheduled_at: Mapped[datetime]
    offset_seconds: Mapped[int]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
