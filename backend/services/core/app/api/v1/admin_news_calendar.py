"""뉴스 발표 일정 관리자 API (펀디드 뉴스 거래 점검 1단계, 2026-12-14).

    GET  /admin/news/settings                       제한 시간(발표 전·후 초)
    PUT  /admin/news/settings                       제한 시간 저장 (사유 필수)
    GET  /admin/news/settings/history               제한 시간 변경 이력
    GET  /admin/news/scopes                         제한 범위 8개
    GET  /admin/news/event-types                    대상 지표 + Forex Factory 이름
    POST /admin/news/event-types                    대상 지표 추가
    PATCH /admin/news/event-types/{id}              대상 지표 수정 (사용 여부·이름·Forex Factory 이름 목록)
    GET  /admin/news/symbols                        종목 매핑 + 매핑 없는 펀디드 거래 심볼
    PUT  /admin/news/symbols/{symbol}               종목 매핑 저장
    DELETE /admin/news/symbols/{symbol}             종목 매핑 삭제
    POST /admin/news/imports                        Forex Factory 주간 파일 올리기 (dry_run=true면 미리보기)
    GET  /admin/news/imports                        올리기 기록
    GET  /admin/news/weeks                          주별 올리기·확인 상태
    POST /admin/news/weeks/{week_start}/confirm     그 주 일정 확인
    POST /admin/news/weeks/{week_start}/unconfirm   확인 취소 (사유 필수)
    GET  /admin/news/events                         일정 목록 (UTC 기간)
    POST /admin/news/events                         일정 직접 추가 (사유 필수)
    PATCH /admin/news/events/{id}                   시각·상태·지표 수정 (사유 필수)
    GET  /admin/news/events/{id}/history            일정 변경 이력
"""

from datetime import UTC, date, datetime, timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, File, Form, Query, UploadFile
from pydantic import BaseModel, Field

from app.deps import RequirePerm, Session
from app.models import User
from app.permissions import P
from app.services import news_calendar as svc

admin_router = APIRouter(prefix="/admin/news", tags=["admin-news-calendar"])

Page = Annotated[int, Query(ge=1)]
Size = Annotated[int, Query(ge=1, le=500)]
View = Annotated[User, RequirePerm(P.NEWS_CALENDAR_VIEW)]
Edit = Annotated[User, RequirePerm(P.NEWS_CALENDAR_UPDATE)]


# ---- 제한 시간


class NewsSettings(BaseModel):
    before_seconds: int = Field(description="발표 전 제한 시간 (초)")
    after_seconds: int = Field(description="발표 후 제한 시간 (초)")


class NewsSettingsUpdate(NewsSettings):
    reason: str


class SettingsHistoryItem(BaseModel):
    id: int
    old_value: NewsSettings | None = None
    new_value: NewsSettings
    reason: str | None = None
    admin_email: str | None = None
    changed_at: datetime


class SettingsHistoryPage(BaseModel):
    items: list[SettingsHistoryItem]
    total: int
    page: int
    size: int
    pages: int


@admin_router.get("/settings", response_model=NewsSettings, summary="뉴스 거래 제한 시간")
async def get_settings(admin: View, session: Session) -> dict:
    return await svc.get_settings(session)


@admin_router.put("/settings", response_model=NewsSettings, summary="뉴스 거래 제한 시간 저장 (사유 필수)")
async def put_settings(body: NewsSettingsUpdate, admin: Edit, session: Session) -> dict:
    return await svc.update_settings(session, admin, body.before_seconds, body.after_seconds, body.reason)


@admin_router.get("/settings/history", response_model=SettingsHistoryPage, summary="제한 시간 변경 이력")
async def get_settings_history(admin: View, session: Session, page: Page = 1, size: Size = 20) -> dict:
    return await svc.settings_history(session, page, size)


# ---- 제한 범위·대상 지표


class Scope(BaseModel):
    code: str
    name_ko: str
    name_en: str
    description: str | None = None


class Alias(BaseModel):
    country: str = Field(description="Forex Factory 통화 (USD 등)")
    title: str = Field(description="Forex Factory 이벤트 이름 (대소문자 무시, 예: Non-Farm Employment Change)")


class AliasOut(Alias):
    id: int
    provider: str


class EventType(BaseModel):
    id: int
    code: str
    scope_code: str
    name_ko: str
    name_en: str
    category: str
    is_active: bool
    sort: int
    aliases: list[AliasOut]
    updated_at: datetime


Category = Literal["RATE", "EMPLOYMENT", "INFLATION", "GDP", "INVENTORY", "OTHER"]


class EventTypeCreate(BaseModel):
    code: str
    scope_code: str
    name_ko: str
    name_en: str
    category: Category = "OTHER"
    is_active: bool = True
    sort: int = 0
    aliases: list[Alias] = []


class EventTypeUpdate(BaseModel):
    scope_code: str | None = None
    name_ko: str | None = None
    name_en: str | None = None
    category: Category | None = None
    is_active: bool | None = None
    sort: int | None = None
    aliases: list[Alias] | None = Field(default=None, description="보내면 목록 전체를 바꾼다")


@admin_router.get("/scopes", response_model=list[Scope], summary="제한 범위 목록")
async def get_scopes(admin: View, session: Session) -> list[dict]:
    return await svc.list_scopes(session)


@admin_router.get("/event-types", response_model=list[EventType], summary="대상 지표 목록")
async def get_event_types(admin: View, session: Session) -> list[dict]:
    return await svc.list_event_types(session)


@admin_router.post("/event-types", response_model=EventType, status_code=201, summary="대상 지표 추가")
async def post_event_type(body: EventTypeCreate, admin: Edit, session: Session) -> dict:
    return await svc.create_event_type(session, admin, body.model_dump())


@admin_router.patch("/event-types/{type_id}", response_model=EventType, summary="대상 지표 수정")
async def patch_event_type(type_id: int, body: EventTypeUpdate, admin: Edit, session: Session) -> dict:
    return await svc.update_event_type(session, admin, type_id, body.model_dump(exclude_unset=True))


# ---- 종목 매핑


class SymbolMapping(BaseModel):
    symbol_base: str
    scope_codes: list[str]
    note: str | None = None
    updated_at: datetime
    updated_by_email: str | None = None


class UnmappedSymbol(BaseModel):
    symbol_base: str
    trade_count: int
    last_trade_at: datetime | None = None


class SymbolList(BaseModel):
    items: list[SymbolMapping]
    unmapped: list[UnmappedSymbol] = Field(description="펀디드 계좌가 거래했는데 매핑이 없는 심볼")


class SymbolUpdate(BaseModel):
    scope_codes: list[str] = Field(description="빈 목록이면 어떤 발표에도 걸리지 않음")
    note: str | None = None


@admin_router.get("/symbols", response_model=SymbolList, summary="종목 매핑 목록")
async def get_symbols(admin: View, session: Session) -> dict:
    return await svc.list_symbols(session)


@admin_router.put("/symbols/{symbol}", response_model=SymbolMapping, summary="종목 매핑 저장 ('.' 뒤 접미사는 무시)")
async def put_symbol(symbol: str, body: SymbolUpdate, admin: Edit, session: Session) -> dict:
    return await svc.upsert_symbol(session, admin, symbol, body.scope_codes, body.note)


@admin_router.delete("/symbols/{symbol}", status_code=204, summary="종목 매핑 삭제")
async def delete_symbol(symbol: str, admin: Edit, session: Session) -> None:
    await svc.delete_symbol(session, symbol)


# ---- 파일 올리기


class ImportItem(BaseModel):
    action: Literal["NEW", "TIME_CHANGED", "UNCHANGED", "RESTORED", "CANCELLED", "KEPT_MANUAL"]
    event_id: int | None = None
    country: str
    title: str
    impact: str | None = None
    scheduled_at: datetime
    previous_scheduled_at: datetime | None = None
    time_unknown: bool
    restricted: bool
    event_type_id: int | None = None
    event_type_name: str | None = None
    scope_code: str | None = None


class ImportResult(BaseModel):
    dry_run: bool
    import_id: int | None = None
    file_format: str
    week_start: date
    week_end: date
    total_rows: int
    skipped_rows: int
    restricted_rows: int
    reference_rows: int
    counts: dict[str, int]
    unconfirms_week: bool = Field(description="적용하면 이 주의 '확인'이 풀린다 (제한 대상 일정이 바뀜)")
    items: list[ImportItem]


class ImportLog(BaseModel):
    id: int
    file_name: str | None = None
    file_format: str
    week_start: date
    total_rows: int
    restricted_rows: int
    reference_rows: int
    inserted: int
    updated: int
    cancelled: int
    restored: int
    kept_manual: int
    uploaded_by_email: str | None = None
    created_at: datetime


class ImportLogPage(BaseModel):
    items: list[ImportLog]
    total: int
    page: int
    size: int
    pages: int


@admin_router.post("/imports", response_model=ImportResult, summary="Forex Factory 주간 파일 올리기 (JSON·XML)")
async def post_import(
    admin: Edit,
    session: Session,
    file: Annotated[UploadFile, File(description="ff_calendar_thisweek.json 또는 .xml")],
    dry_run: Annotated[bool, Form(description="true면 저장하지 않고 바뀔 내용만 돌려준다")] = True,
) -> dict:
    content = await file.read(svc.MAX_FILE_BYTES + 1)
    return await svc.import_file(session, admin, content, file.filename, dry_run=dry_run)


@admin_router.get("/imports", response_model=ImportLogPage, summary="파일 올리기 기록")
async def get_imports(admin: View, session: Session, page: Page = 1, size: Size = 20) -> dict:
    return await svc.list_imports(session, page, size)


# ---- 주별 확인


class Week(BaseModel):
    week_start: date = Field(description="뉴욕 시간 일요일")
    week_end: date
    restricted_events: int
    last_import_id: int | None = None
    last_imported_at: datetime | None = None
    confirmed_at: datetime | None = None
    confirmed_by_email: str | None = None
    note: str | None = None


class WeekConfirm(BaseModel):
    note: str | None = None


class WeekUnconfirm(BaseModel):
    reason: str


@admin_router.get("/weeks", response_model=list[Week], summary="주별 올리기·확인 상태 (최근 주가 먼저)")
async def get_weeks(
    admin: View,
    session: Session,
    date_from: Annotated[date | None, Query(description="기본: 8주 전")] = None,
    date_to: Annotated[date | None, Query(description="기본: 다음 주")] = None,
) -> list[dict]:
    today = datetime.now(UTC).date()
    return await svc.list_weeks(session, date_from or today - timedelta(weeks=8), date_to or today + timedelta(weeks=1))


@admin_router.post("/weeks/{week_start}/confirm", response_model=Week, summary="그 주 일정 확인")
async def post_confirm(week_start: date, body: WeekConfirm, admin: Edit, session: Session) -> dict:
    return await svc.confirm_week(session, admin, week_start, body.note)


@admin_router.post("/weeks/{week_start}/unconfirm", response_model=Week, summary="확인 취소 (사유 필수)")
async def post_unconfirm(week_start: date, body: WeekUnconfirm, admin: Edit, session: Session) -> dict:
    return await svc.unconfirm_week(session, admin, week_start, body.reason)


# ---- 일정


class NewsEventOut(BaseModel):
    id: int
    event_type_id: int | None = None
    event_type_code: str | None = None
    event_type_name: str | None = None
    scope_code: str | None = None
    restricted: bool = Field(description="제한 대상 (사용 중인 대상 지표에 연결됨)")
    source: Literal["FOREX_FACTORY", "ADMIN"]
    country: str
    title: str
    impact: str | None = None
    scheduled_at: datetime
    time_unknown: bool
    week_start: date
    status: Literal["SCHEDULED", "CANCELLED"]
    manual_override: bool
    updated_at: datetime


class NewsEventPage(BaseModel):
    items: list[NewsEventOut]
    total: int
    page: int
    size: int
    pages: int


class NewsEventCreate(BaseModel):
    event_type_id: int
    scheduled_at: datetime = Field(description="발표 시각 (시간대 포함, 예: 2026-12-16T13:30:00Z)")
    reason: str


class NewsEventUpdate(BaseModel):
    scheduled_at: datetime | None = None
    status: Literal["SCHEDULED", "CANCELLED"] | None = None
    event_type_id: int | None = Field(default=None, description="null을 보내면 연결을 끊어 참고용으로 바꾼다")
    reason: str


class NewsEventHistoryOut(BaseModel):
    id: int
    action: str
    before: dict | None = None
    after: dict | None = None
    reason: str | None = None
    import_id: int | None = None
    admin_email: str | None = None
    changed_at: datetime


@admin_router.get("/events", response_model=NewsEventPage, summary="일정 목록")
async def get_events(
    admin: View,
    session: Session,
    date_from: Annotated[datetime | None, Query(description="UTC 시작 (기본: 오늘 0시 UTC)")] = None,
    date_to: Annotated[datetime | None, Query(description="UTC 끝(미포함) (기본: 시작+14일)")] = None,
    restricted_only: bool = True,
    include_cancelled: bool = False,
    scope_code: str | None = None,
    page: Page = 1,
    size: Size = 200,
) -> dict:
    start = date_from or datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
    if start.tzinfo is None:
        start = start.replace(tzinfo=UTC)
    end = date_to or start + timedelta(days=14)
    if end.tzinfo is None:
        end = end.replace(tzinfo=UTC)
    return await svc.list_events(
        session, start, end, restricted_only=restricted_only, include_cancelled=include_cancelled,
        scope_code=scope_code, page=page, size=size,
    )


@admin_router.post("/events", response_model=NewsEventOut, status_code=201, summary="일정 직접 추가 (사유 필수)")
async def post_event(body: NewsEventCreate, admin: Edit, session: Session) -> dict:
    return await svc.create_event(session, admin, body.event_type_id, body.scheduled_at, body.reason)


@admin_router.patch("/events/{event_id}", response_model=NewsEventOut, summary="일정 수정 (사유 필수)")
async def patch_event(event_id: int, body: NewsEventUpdate, admin: Edit, session: Session) -> dict:
    return await svc.update_event(session, admin, event_id, body.model_dump(exclude_unset=True))


@admin_router.get("/events/{event_id}/history", response_model=list[NewsEventHistoryOut], summary="일정 변경 이력")
async def get_event_history(event_id: int, admin: View, session: Session) -> list[dict]:
    return await svc.event_history(session, event_id)
