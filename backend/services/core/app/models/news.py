"""뉴스 발표 일정 (20261214010000_core_news_calendar.sql). 설명은 마이그레이션 주석 참고."""

import uuid
from datetime import date, datetime

from sqlalchemy import BigInteger, ForeignKey, Identity, func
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
