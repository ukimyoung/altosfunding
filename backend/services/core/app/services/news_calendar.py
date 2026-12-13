"""펀디드 뉴스 거래 점검 1단계: 뉴스 발표 일정 (2026-12-14 사용자 결정).

규칙 (Help Center '뉴스 거래'): 펀디드 계좌는 대상 지표 발표 5분 전~5분 후에 관련 종목의 주문이 체결되면 안 된다
(손절·익절·대기 주문 포함). 챌린지는 제한 없음. 점검은 펀디드 출금 신청 때 하고 관리자가 판단한다 (3단계).

일정 넣는 방법: 관리자가 매주 Forex Factory 주간 내보내기 파일을 백오피스에 올린다.
    https://nfs.faireconomy.media/ff_calendar_thisweek.json   (권장, 시각에 뉴욕 시간 오프셋 포함)
    https://nfs.faireconomy.media/ff_calendar_thisweek.xml    (시각은 GMT, All Day·Tentative는 시각 미정)
    '다음 주' 파일은 없다. 새 주 파일은 뉴욕 시간 일요일(한국 월요일 아침)에 나오므로, 그때 올리고 확인한다.
파일은 그 주(뉴욕 시간 일요일~토요일) 일정 전체다. 같은 주 파일을 다시 올리면 바뀐 시각을 고치고,
파일에서 사라진 일정은 지우지 않고 CANCELLED로 바꾼다. 관리자가 직접 고친 일정(manual_override)은 건드리지 않는다.

저장하는 것: 대상 지표(news_event_aliases로 연결된 것) 전부 + 연결 안 된 High 중요도 이벤트(참고용). 나머지는 버린다.
제한 대상 = event_type_id가 있고 그 지표가 사용 중(is_active)인 SCHEDULED 일정.

종목: MT4 심볼의 첫 '.' 앞부분(대문자)으로 news_scope_symbols를 찾는다 (XAUUSD.ao → XAUUSD, HK50.f.ao → HK50).
"""

import hashlib
import json
import math
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.errors import AppError
from app.models import (
    NewsCalendarImport,
    NewsCalendarWeek,
    NewsEvent,
    NewsEventAlias,
    NewsEventHistory,
    NewsEventType,
    NewsScope,
    NewsScopeSymbol,
    PlatformConfig,
    PlatformConfigHistory,
    TradingAccount,
    TradingAccountTrade,
    User,
)

PROVIDER = "FOREX_FACTORY"
NEW_YORK = ZoneInfo("America/New_York")
MAX_FILE_BYTES = 2 * 1024 * 1024
REASON_MAX = 500

SETTINGS_SCOPE = "NEWS_TRADING"
SETTINGS_KEY = "settings"
DEFAULT_SETTINGS = {"before_seconds": 300, "after_seconds": 300}
SETTINGS_DESCRIPTION = "펀디드 뉴스 거래 제한 시간 (발표 전·후 초) — 백오피스 운영 관리 > 뉴스 발표 일정"

CATEGORIES = ("RATE", "EMPLOYMENT", "INFLATION", "GDP", "INVENTORY", "OTHER")
_CODE_RE = re.compile(r"^[A-Z0-9_]{2,40}$")
_SYMBOL_RE = re.compile(r"^[A-Z0-9_\-]{1,40}$")


# ---------------------------------------------------------------- 공통


def symbol_base(symbol: str | None) -> str:
    """MT4 심볼 → 매핑 키. 첫 '.' 앞부분 대문자 (BTCUSD.cm → BTCUSD)."""
    return (symbol or "").split(".", 1)[0].strip().upper()


def week_start_of(moment: datetime) -> date:
    """뉴욕 시간 기준 그 주 일요일 (Forex Factory 주와 같음)."""
    local = moment.astimezone(NEW_YORK).date()
    return local - timedelta(days=(local.weekday() + 1) % 7)


def week_range_utc(week_start: date) -> tuple[datetime, datetime]:
    start = datetime.combine(week_start, time(0), NEW_YORK)
    end = datetime.combine(week_start + timedelta(days=7), time(0), NEW_YORK)
    return start.astimezone(UTC), end.astimezone(UTC)


def _reason(reason: str | None, required: bool = True) -> str | None:
    text = (reason or "").strip()
    if required and not text:
        raise AppError(422, "reason_required", "변경 사유를 입력해 주세요.")
    if len(text) > REASON_MAX:
        raise AppError(422, "reason_too_long", f"사유는 {REASON_MAX}자 이하로 입력해 주세요.")
    return text or None


def _iso(value: datetime | None) -> str | None:
    return value.astimezone(UTC).isoformat() if value else None


def _pages(total: int, page: int, size: int) -> dict:
    return {"total": total, "page": page, "size": size, "pages": math.ceil(total / size) if size else 0}


# ---------------------------------------------------------------- 제한 시간 설정


def _clean_settings(raw: object) -> dict:
    out = dict(DEFAULT_SETTINGS)
    if isinstance(raw, dict):
        for k in out:
            v = raw.get(k)
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                out[k] = int(v)
    return out


async def get_settings(session: AsyncSession) -> dict:
    raw = await session.scalar(
        select(PlatformConfig.value).where(PlatformConfig.scope == SETTINGS_SCOPE, PlatformConfig.key == SETTINGS_KEY)
    )
    return _clean_settings(raw)


async def update_settings(session: AsyncSession, admin: User, before_seconds: int, after_seconds: int, reason: str | None) -> dict:
    for name, v in (("발표 전", before_seconds), ("발표 후", after_seconds)):
        if v < 0 or v > 3600:
            raise AppError(422, "invalid_window", f"{name} 제한 시간은 0초 이상 3600초 이하로 입력해 주세요.")
    text = _reason(reason)
    old = await get_settings(session)
    new = {"before_seconds": int(before_seconds), "after_seconds": int(after_seconds)}
    if new != old:
        await session.execute(
            pg_insert(PlatformConfig)
            .values(scope=SETTINGS_SCOPE, key=SETTINGS_KEY, value=new, description=SETTINGS_DESCRIPTION)
            .on_conflict_do_update(index_elements=["scope", "key"], set_={"value": new})
        )
        session.add(
            PlatformConfigHistory(
                scope=SETTINGS_SCOPE, key=SETTINGS_KEY, old_value=old, new_value=new, changed_by=admin.id, reason=text
            )
        )
        await session.commit()
    return await get_settings(session)


async def settings_history(session: AsyncSession, page: int, size: int) -> dict:
    cond = (PlatformConfigHistory.scope == SETTINGS_SCOPE, PlatformConfigHistory.key == SETTINGS_KEY)
    total = await session.scalar(select(func.count()).select_from(PlatformConfigHistory).where(*cond)) or 0
    rows = (
        await session.execute(
            select(PlatformConfigHistory, User.email)
            .outerjoin(User, User.id == PlatformConfigHistory.changed_by)
            .where(*cond)
            .order_by(PlatformConfigHistory.created_at.desc(), PlatformConfigHistory.id.desc())
            .offset((page - 1) * size)
            .limit(size)
        )
    ).all()
    items = [
        {
            "id": h.id,
            "old_value": _clean_settings(h.old_value) if h.old_value is not None else None,
            "new_value": _clean_settings(h.new_value),
            "reason": h.reason,
            "admin_email": email,
            "changed_at": h.created_at,
        }
        for h, email in rows
    ]
    return {"items": items, **_pages(total, page, size)}


# ---------------------------------------------------------------- 제한 범위·대상 지표


async def list_scopes(session: AsyncSession) -> list[dict]:
    rows = (await session.scalars(select(NewsScope).order_by(NewsScope.sort, NewsScope.code))).all()
    return [{"code": s.code, "name_ko": s.name_ko, "name_en": s.name_en, "description": s.description} for s in rows]


async def _scope_codes(session: AsyncSession) -> set[str]:
    return set((await session.scalars(select(NewsScope.code))).all())


def _type_out(t: NewsEventType, aliases: list[NewsEventAlias]) -> dict:
    return {
        "id": t.id,
        "code": t.code,
        "scope_code": t.scope_code,
        "name_ko": t.name_ko,
        "name_en": t.name_en,
        "category": t.category,
        "is_active": t.is_active,
        "sort": t.sort,
        "aliases": [{"id": a.id, "provider": a.provider, "country": a.country, "title": a.title} for a in aliases],
        "updated_at": t.updated_at,
    }


async def list_event_types(session: AsyncSession) -> list[dict]:
    types = (await session.scalars(select(NewsEventType).order_by(NewsEventType.sort, NewsEventType.id))).all()
    aliases = (await session.scalars(select(NewsEventAlias).order_by(NewsEventAlias.id))).all()
    by_type: dict[int, list[NewsEventAlias]] = {}
    for a in aliases:
        by_type.setdefault(a.event_type_id, []).append(a)
    return [_type_out(t, by_type.get(t.id, [])) for t in types]


def _clean_aliases(raw: list[dict] | None) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    seen: set[tuple[str, str]] = set()
    for item in raw or []:
        country = str(item.get("country") or "").strip().upper()
        title = re.sub(r"\s+", " ", str(item.get("title") or "")).strip()
        if not country or not title:
            raise AppError(422, "invalid_alias", "Forex Factory 이름은 통화(country)와 이벤트 이름(title)을 모두 입력해 주세요.")
        if len(country) > 10 or len(title) > 200:
            raise AppError(422, "invalid_alias", "Forex Factory 이름이 너무 깁니다.")
        key = (country, title.lower())
        if key in seen:
            continue
        seen.add(key)
        out.append((country, title))
    return out


async def _replace_aliases(session: AsyncSession, type_id: int, aliases: list[tuple[str, str]]) -> None:
    for country, title in aliases:
        other = await session.scalar(
            select(NewsEventAlias.event_type_id).where(
                NewsEventAlias.provider == PROVIDER,
                func.upper(NewsEventAlias.country) == country,
                func.lower(NewsEventAlias.title) == title.lower(),
                NewsEventAlias.event_type_id != type_id,
            )
        )
        if other is not None:
            code = await session.scalar(select(NewsEventType.code).where(NewsEventType.id == other))
            raise AppError(409, "alias_in_use", f"'{country} {title}'은(는) 이미 다른 지표({code})에 연결되어 있습니다.")
    await session.execute(NewsEventAlias.__table__.delete().where(NewsEventAlias.event_type_id == type_id))
    for country, title in aliases:
        session.add(NewsEventAlias(event_type_id=type_id, provider=PROVIDER, country=country, title=title))


async def _validate_type_fields(session: AsyncSession, data: dict) -> None:
    if "scope_code" in data and data["scope_code"] not in await _scope_codes(session):
        raise AppError(422, "invalid_scope", "제한 범위를 다시 선택해 주세요.")
    if "category" in data and data["category"] not in CATEGORIES:
        raise AppError(422, "invalid_category", "분류를 다시 선택해 주세요.")
    for k in ("name_ko", "name_en"):
        if k in data and not str(data[k] or "").strip():
            raise AppError(422, "name_required", "지표 이름(한국어·영어)을 입력해 주세요.")


async def create_event_type(session: AsyncSession, admin: User, data: dict) -> dict:
    code = str(data.get("code") or "").strip().upper()
    if not _CODE_RE.match(code):
        raise AppError(422, "invalid_code", "코드는 영문 대문자·숫자·밑줄 2~40자로 입력해 주세요 (예: US_PPI).")
    if await session.scalar(select(NewsEventType.id).where(NewsEventType.code == code)) is not None:
        raise AppError(409, "code_in_use", "같은 코드의 지표가 이미 있습니다.")
    fields = {k: data[k] for k in ("scope_code", "name_ko", "name_en", "category") if k in data}
    for k in ("scope_code", "name_ko", "name_en"):
        if k not in fields:
            raise AppError(422, "field_required", "제한 범위와 지표 이름(한국어·영어)을 입력해 주세요.")
    await _validate_type_fields(session, fields)
    t = NewsEventType(
        code=code,
        scope_code=fields["scope_code"],
        name_ko=str(fields["name_ko"]).strip(),
        name_en=str(fields["name_en"]).strip(),
        category=fields.get("category") or "OTHER",
        is_active=data.get("is_active") is not False,
        sort=int(data.get("sort") or 0),
        updated_by=admin.id,
    )
    session.add(t)
    await session.flush()
    await _replace_aliases(session, t.id, _clean_aliases(data.get("aliases")))
    await session.commit()
    return next(x for x in await list_event_types(session) if x["id"] == t.id)


async def update_event_type(session: AsyncSession, admin: User, type_id: int, data: dict) -> dict:
    t = await session.get(NewsEventType, type_id)
    if t is None:
        raise AppError(404, "event_type_not_found", "대상 지표를 찾을 수 없습니다.")
    await _validate_type_fields(session, data)
    for k in ("scope_code", "category"):
        if k in data and data[k] is not None:
            setattr(t, k, data[k])
    for k in ("name_ko", "name_en"):
        if k in data and data[k] is not None:
            setattr(t, k, str(data[k]).strip())
    if data.get("is_active") is not None:
        t.is_active = bool(data["is_active"])
    if data.get("sort") is not None:
        t.sort = int(data["sort"])
    t.updated_by = admin.id
    t.updated_at = func.now()
    if data.get("aliases") is not None:
        await _replace_aliases(session, t.id, _clean_aliases(data["aliases"]))
    await session.commit()
    return next(x for x in await list_event_types(session) if x["id"] == t.id)


# ---------------------------------------------------------------- 종목 매핑


async def list_symbols(session: AsyncSession) -> dict:
    rows = (
        await session.execute(
            select(NewsScopeSymbol, User.email)
            .outerjoin(User, User.id == NewsScopeSymbol.updated_by)
            .order_by(NewsScopeSymbol.symbol_base)
        )
    ).all()
    mapped = {s.symbol_base for s, _ in rows}
    # 펀디드 계좌가 거래한 심볼 중 매핑이 없는 것 (점검 때 '매핑 없음'으로 표시될 종목)
    base = func.upper(func.split_part(TradingAccountTrade.symbol, ".", 1))
    traded = (
        await session.execute(
            select(base.label("b"), func.count().label("n"), func.max(TradingAccountTrade.open_time).label("last"))
            .join(TradingAccount, TradingAccount.id == TradingAccountTrade.account_id)
            .where(TradingAccount.tier == "FUNDED", TradingAccountTrade.symbol.is_not(None), TradingAccountTrade.symbol != "")
            .group_by(base)
        )
    ).all()
    unmapped = [
        {"symbol_base": b, "trade_count": n, "last_trade_at": last} for b, n, last in traded if b and b not in mapped
    ]
    unmapped.sort(key=lambda x: -x["trade_count"])
    return {
        "items": [
            {
                "symbol_base": s.symbol_base,
                "scope_codes": list(s.scope_codes or []),
                "note": s.note,
                "updated_at": s.updated_at,
                "updated_by_email": email,
            }
            for s, email in rows
        ],
        "unmapped": unmapped,
    }


async def upsert_symbol(session: AsyncSession, admin: User, symbol: str, scope_codes: list[str], note: str | None) -> dict:
    key = symbol_base(symbol)
    if not _SYMBOL_RE.match(key):
        raise AppError(422, "invalid_symbol", "종목 이름은 영문·숫자·밑줄로 입력해 주세요 (접미사 '.' 뒤는 빼고).")
    valid = await _scope_codes(session)
    codes = sorted({c.strip().upper() for c in scope_codes if c and c.strip()})
    bad = [c for c in codes if c not in valid]
    if bad:
        raise AppError(422, "invalid_scope", f"알 수 없는 제한 범위: {', '.join(bad)}")
    note_text = (note or "").strip()[:200] or None
    await session.execute(
        pg_insert(NewsScopeSymbol)
        .values(symbol_base=key, scope_codes=codes, note=note_text, updated_by=admin.id)
        .on_conflict_do_update(
            index_elements=["symbol_base"],
            set_={"scope_codes": codes, "note": note_text, "updated_by": admin.id, "updated_at": func.now()},
        )
    )
    await session.commit()
    return next(x for x in (await list_symbols(session))["items"] if x["symbol_base"] == key)


async def delete_symbol(session: AsyncSession, symbol: str) -> None:
    key = symbol_base(symbol)
    result = await session.execute(NewsScopeSymbol.__table__.delete().where(NewsScopeSymbol.symbol_base == key))
    if not result.rowcount:
        raise AppError(404, "symbol_not_found", "종목 매핑을 찾을 수 없습니다.")
    await session.commit()


# ---------------------------------------------------------------- 파일 읽기


@dataclass
class ParsedRow:
    country: str
    title: str
    impact: str | None
    scheduled_at: datetime
    time_unknown: bool = False


@dataclass
class ParsedFile:
    file_format: str
    rows: list[ParsedRow] = field(default_factory=list)
    skipped: int = 0  # 날짜를 읽을 수 없어 뺀 행


def _norm_title(title: str) -> str:
    return re.sub(r"\s+", " ", title or "").strip()


def _parse_json(text: str) -> ParsedFile:
    try:
        data = json.loads(text)
    except ValueError as exc:
        raise AppError(422, "invalid_file", "JSON 파일을 읽을 수 없습니다.") from exc
    if not isinstance(data, list):
        raise AppError(422, "invalid_file", "Forex Factory 주간 JSON 형식이 아닙니다.")
    out = ParsedFile("JSON")
    for item in data:
        if not isinstance(item, dict):
            out.skipped += 1
            continue
        title, country, raw_date = _norm_title(str(item.get("title") or "")), str(item.get("country") or "").strip().upper(), item.get("date")
        try:
            when = datetime.fromisoformat(str(raw_date))
        except ValueError:
            when = None
        if not title or not country or when is None or when.tzinfo is None:
            out.skipped += 1
            continue
        impact = str(item.get("impact") or "").strip() or None
        out.rows.append(ParsedRow(country, title, impact, when.astimezone(UTC)))
    return out


_XML_TIME = re.compile(r"^(\d{1,2}):(\d{2})\s*([ap]m)$", re.I)


def _parse_xml(text: str) -> ParsedFile:
    if "<!DOCTYPE" in text or "<!ENTITY" in text:
        raise AppError(422, "invalid_file", "XML 파일을 읽을 수 없습니다.")
    try:
        root = ET.fromstring(text)
    except ET.ParseError as exc:
        raise AppError(422, "invalid_file", "XML 파일을 읽을 수 없습니다.") from exc
    if root.tag != "weeklyevents":
        raise AppError(422, "invalid_file", "Forex Factory 주간 XML 형식이 아닙니다.")
    out = ParsedFile("XML")
    for ev in root.findall("event"):
        def val(tag: str) -> str:
            node = ev.find(tag)
            return (node.text or "").strip() if node is not None and node.text else ""

        title, country = _norm_title(val("title")), val("country").upper()
        try:
            day = datetime.strptime(val("date"), "%m-%d-%Y").date()
        except ValueError:
            out.skipped += 1
            continue
        if not title or not country:
            out.skipped += 1
            continue
        # XML 시각은 GMT. All Day·Tentative·빈 값은 시각 미정(그날 00:00 UTC로 저장)
        m = _XML_TIME.match(val("time"))
        unknown = m is None
        if m:
            hour = int(m.group(1)) % 12 + (12 if m.group(3).lower() == "pm" else 0)
            when = datetime.combine(day, time(hour, int(m.group(2))), UTC)
        else:
            when = datetime.combine(day, time(0), UTC)
        out.rows.append(ParsedRow(country, title, val("impact") or None, when, unknown))
    return out


def parse_file(content: bytes) -> ParsedFile:
    if len(content) > MAX_FILE_BYTES:
        raise AppError(413, "file_too_large", "파일이 너무 큽니다 (2MB 이하).")
    try:
        text = content.decode("utf-8-sig").strip()
    except UnicodeDecodeError as exc:
        raise AppError(422, "invalid_file", "UTF-8 텍스트 파일이 아닙니다.") from exc
    if text.startswith("["):
        parsed = _parse_json(text)
    elif text.startswith("<"):
        parsed = _parse_xml(text)
    else:
        raise AppError(422, "invalid_file", "Forex Factory 주간 내보내기 JSON 또는 XML 파일을 올려 주세요.")
    if not parsed.rows:
        raise AppError(422, "empty_file", "파일에 일정이 없습니다.")
    return parsed


# ---------------------------------------------------------------- 파일 반영 (미리보기·적용)


async def _alias_map(session: AsyncSession) -> dict[tuple[str, str], NewsEventType]:
    rows = (
        await session.execute(
            select(NewsEventAlias.country, NewsEventAlias.title, NewsEventType)
            .join(NewsEventType, NewsEventType.id == NewsEventAlias.event_type_id)
            .where(NewsEventAlias.provider == PROVIDER)
        )
    ).all()
    return {(c.upper(), t.lower()): et for c, t, et in rows}


def _snapshot(e: NewsEvent) -> dict:
    return {
        "scheduled_at": _iso(e.scheduled_at),
        "status": e.status,
        "impact": e.impact,
        "event_type_id": e.event_type_id,
        "time_unknown": e.time_unknown,
    }


def _plan_item(action: str, row: ParsedRow | None, existing: NewsEvent | None, et: NewsEventType | None) -> dict:
    src = row or existing
    return {
        "action": action,
        "event_id": existing.id if existing else None,
        "country": src.country,
        "title": src.title,
        "impact": row.impact if row else existing.impact,
        "scheduled_at": row.scheduled_at if row else existing.scheduled_at,
        "previous_scheduled_at": existing.scheduled_at if existing and row and existing.scheduled_at != row.scheduled_at else None,
        "time_unknown": row.time_unknown if row else existing.time_unknown,
        "restricted": bool(et and et.is_active),
        "event_type_id": et.id if et else None,
        "event_type_name": et.name_ko if et else None,
        "scope_code": et.scope_code if et else None,
    }


async def import_file(
    session: AsyncSession, admin: User, content: bytes, file_name: str | None, *, dry_run: bool
) -> dict:
    """Forex Factory 주간 파일 반영. dry_run=True면 바뀔 내용만 돌려준다.

    같은 주의 Forex Factory 일정과 (통화, 이름, 그 주 안에서 몇 번째) 순서로 짝을 지어
    NEW(새로 추가)·TIME_CHANGED(시각·중요도·지표 연결 바뀜)·UNCHANGED·RESTORED(취소됐다 다시 나옴)·
    CANCELLED(파일에서 사라짐)·KEPT_MANUAL(관리자가 고친 일정이라 그대로 둠)로 나눈다.
    """
    parsed = parse_file(content)
    weeks = {week_start_of(r.scheduled_at) for r in parsed.rows if not r.time_unknown} or {
        week_start_of(datetime.combine(r.scheduled_at.date(), time(12), UTC)) for r in parsed.rows
    }
    if len(weeks) != 1:
        raise AppError(422, "multiple_weeks", "한 파일에는 한 주(뉴욕 시간 일요일~토요일) 일정만 있어야 합니다.")
    week = weeks.pop()
    week_from, week_to = week_range_utc(week)

    aliases = await _alias_map(session)
    keep: list[tuple[ParsedRow, NewsEventType | None]] = []
    seen: set[tuple[str, str, datetime]] = set()
    for r in parsed.rows:
        if not r.time_unknown and not (week_from <= r.scheduled_at < week_to):
            continue
        et = aliases.get((r.country, r.title.lower()))
        if et is None and (r.impact or "").lower() != "high":
            continue
        key = (r.country, r.title.lower(), r.scheduled_at)
        if key in seen:
            continue
        seen.add(key)
        keep.append((r, et))

    existing = (
        await session.scalars(
            select(NewsEvent)
            .where(NewsEvent.week_start == week, NewsEvent.source == PROVIDER)
            .order_by(NewsEvent.scheduled_at, NewsEvent.id)
        )
    ).all()
    old_groups: dict[tuple[str, str], list[NewsEvent]] = {}
    for e in existing:
        old_groups.setdefault((e.country.upper(), e.title.lower()), []).append(e)
    new_groups: dict[tuple[str, str], list[tuple[ParsedRow, NewsEventType | None]]] = {}
    for r, et in sorted(keep, key=lambda x: x[0].scheduled_at):
        new_groups.setdefault((r.country, r.title.lower()), []).append((r, et))

    plan: list[tuple[str, ParsedRow | None, NewsEvent | None, NewsEventType | None]] = []
    for key in sorted(set(old_groups) | set(new_groups)):
        olds, news = old_groups.get(key, []), new_groups.get(key, [])
        for i in range(max(len(olds), len(news))):
            old = olds[i] if i < len(olds) else None
            new_row, et = news[i] if i < len(news) else (None, None)
            if old is None:
                plan.append(("NEW", new_row, None, et))
            elif new_row is None:
                if old.manual_override:
                    plan.append(("KEPT_MANUAL", None, old, aliases.get((old.country.upper(), old.title.lower()))))
                elif old.status != "CANCELLED":
                    plan.append(("CANCELLED", None, old, aliases.get((old.country.upper(), old.title.lower()))))
            elif old.manual_override:
                plan.append(("KEPT_MANUAL", new_row, old, et))
            elif old.status == "CANCELLED":
                plan.append(("RESTORED", new_row, old, et))
            elif (
                old.scheduled_at != new_row.scheduled_at
                or (old.impact or None) != new_row.impact
                or old.event_type_id != (et.id if et else None)
                or old.time_unknown != new_row.time_unknown
            ):
                plan.append(("TIME_CHANGED", new_row, old, et))
            else:
                plan.append(("UNCHANGED", new_row, old, et))

    counts = {a: 0 for a in ("NEW", "TIME_CHANGED", "UNCHANGED", "RESTORED", "CANCELLED", "KEPT_MANUAL")}
    for action, *_ in plan:
        counts[action] += 1
    restricted_rows = sum(1 for _, et in keep if et and et.is_active)
    items = [_plan_item(a, r, o, et) for a, r, o, et in plan]
    items.sort(key=lambda x: (not x["restricted"], x["scheduled_at"], x["country"], x["title"]))
    restricted_changed = any(i["restricted"] and i["action"] not in ("UNCHANGED", "KEPT_MANUAL") for i in items)

    week_row = await session.get(NewsCalendarWeek, week)
    result = {
        "dry_run": dry_run,
        "import_id": None,
        "file_format": parsed.file_format,
        "week_start": week,
        "week_end": week + timedelta(days=6),
        "total_rows": len(parsed.rows) + parsed.skipped,
        "skipped_rows": parsed.skipped,
        "restricted_rows": restricted_rows,
        "reference_rows": len(keep) - restricted_rows,
        "counts": counts,
        "unconfirms_week": bool(week_row and week_row.confirmed_at and restricted_changed),
        "items": items,
    }
    if dry_run:
        return result

    imp = NewsCalendarImport(
        provider=PROVIDER,
        file_name=(file_name or "")[:200] or None,
        file_format=parsed.file_format,
        file_sha256=hashlib.sha256(content).hexdigest(),
        week_start=week,
        total_rows=result["total_rows"],
        restricted_rows=restricted_rows,
        reference_rows=result["reference_rows"],
        inserted=counts["NEW"],
        updated=counts["TIME_CHANGED"],
        cancelled=counts["CANCELLED"],
        restored=counts["RESTORED"],
        kept_manual=counts["KEPT_MANUAL"],
        uploaded_by=admin.id,
    )
    session.add(imp)
    await session.flush()

    now = datetime.now(UTC)
    for action, row, old, et in plan:
        if action == "NEW":
            e = NewsEvent(
                event_type_id=et.id if et else None,
                source=PROVIDER,
                country=row.country,
                title=row.title,
                impact=row.impact,
                scheduled_at=row.scheduled_at,
                time_unknown=row.time_unknown,
                week_start=week,
                import_id=imp.id,
                created_by=admin.id,
                updated_by=admin.id,
            )
            session.add(e)
            await session.flush()
            session.add(NewsEventHistory(event_id=e.id, action="CREATED", after=_snapshot(e), import_id=imp.id, changed_by=admin.id))
        elif action in ("TIME_CHANGED", "RESTORED"):
            before = _snapshot(old)
            old.scheduled_at = row.scheduled_at
            old.impact = row.impact
            old.event_type_id = et.id if et else None
            old.time_unknown = row.time_unknown
            old.status = "SCHEDULED"
            old.import_id = imp.id
            old.updated_by = admin.id
            old.updated_at = now
            history_action = "RESTORED" if action == "RESTORED" else (
                "TIME_CHANGED" if before["scheduled_at"] != _iso(row.scheduled_at) else "UPDATED"
            )
            session.add(
                NewsEventHistory(event_id=old.id, action=history_action, before=before, after=_snapshot(old), import_id=imp.id, changed_by=admin.id)
            )
        elif action == "CANCELLED":
            before = _snapshot(old)
            old.status = "CANCELLED"
            old.import_id = imp.id
            old.updated_by = admin.id
            old.updated_at = now
            session.add(
                NewsEventHistory(
                    event_id=old.id, action="CANCELLED", before=before, after=_snapshot(old),
                    reason="올린 파일에 없음", import_id=imp.id, changed_by=admin.id,
                )
            )

    values = {"last_import_id": imp.id, "last_imported_at": now, "updated_at": now}
    if result["unconfirms_week"]:
        values.update(confirmed_at=None, confirmed_by=None, note="파일을 다시 올려 제한 대상 일정이 바뀌어 확인이 풀림")
    await session.execute(
        pg_insert(NewsCalendarWeek).values(week_start=week, **values).on_conflict_do_update(index_elements=["week_start"], set_=values)
    )
    await session.commit()
    result["import_id"] = imp.id
    return result


async def list_imports(session: AsyncSession, page: int, size: int) -> dict:
    total = await session.scalar(select(func.count()).select_from(NewsCalendarImport)) or 0
    rows = (
        await session.execute(
            select(NewsCalendarImport, User.email)
            .outerjoin(User, User.id == NewsCalendarImport.uploaded_by)
            .order_by(NewsCalendarImport.created_at.desc(), NewsCalendarImport.id.desc())
            .offset((page - 1) * size)
            .limit(size)
        )
    ).all()
    items = [
        {
            "id": i.id,
            "file_name": i.file_name,
            "file_format": i.file_format,
            "week_start": i.week_start,
            "total_rows": i.total_rows,
            "restricted_rows": i.restricted_rows,
            "reference_rows": i.reference_rows,
            "inserted": i.inserted,
            "updated": i.updated,
            "cancelled": i.cancelled,
            "restored": i.restored,
            "kept_manual": i.kept_manual,
            "uploaded_by_email": email,
            "created_at": i.created_at,
        }
        for i, email in rows
    ]
    return {"items": items, **_pages(total, page, size)}


# ---------------------------------------------------------------- 주별 확인


async def list_weeks(session: AsyncSession, date_from: date, date_to: date) -> list[dict]:
    """date_from~date_to에 걸친 주를 모두 보여 준다 (올리지 않은 주도 빈 행으로)."""
    first, last = week_start_of(datetime.combine(date_from, time(12), NEW_YORK)), week_start_of(datetime.combine(date_to, time(12), NEW_YORK))
    if (last - first).days > 7 * 60:
        raise AppError(422, "range_too_long", "한 번에 60주까지 볼 수 있습니다.")
    stored = {
        w.week_start: (w, email)
        for w, email in (
            await session.execute(
                select(NewsCalendarWeek, User.email)
                .outerjoin(User, User.id == NewsCalendarWeek.confirmed_by)
                .where(NewsCalendarWeek.week_start.between(first, last))
                .execution_options(populate_existing=True)
            )
        ).all()
    }
    restricted = _restricted_condition()
    counts = dict(
        (
            await session.execute(
                select(NewsEvent.week_start, func.count())
                .outerjoin(NewsEventType, NewsEventType.id == NewsEvent.event_type_id)
                .where(NewsEvent.week_start.between(first, last), NewsEvent.status == "SCHEDULED", restricted)
                .group_by(NewsEvent.week_start)
            )
        ).all()
    )
    out = []
    week = last
    while week >= first:
        w, email = stored.get(week, (None, None))
        out.append(
            {
                "week_start": week,
                "week_end": week + timedelta(days=6),
                "restricted_events": counts.get(week, 0),
                "last_import_id": w.last_import_id if w else None,
                "last_imported_at": w.last_imported_at if w else None,
                "confirmed_at": w.confirmed_at if w else None,
                "confirmed_by_email": email,
                "note": w.note if w else None,
            }
        )
        week -= timedelta(days=7)
    return out


def _check_week_start(week: date) -> None:
    if week.weekday() != 6:
        raise AppError(422, "invalid_week", "주 시작일은 일요일(뉴욕 시간)이어야 합니다.")


async def confirm_week(session: AsyncSession, admin: User, week: date, note: str | None) -> dict:
    _check_week_start(week)
    w = await session.get(NewsCalendarWeek, week)
    has_events = await session.scalar(select(func.count()).select_from(NewsEvent).where(NewsEvent.week_start == week)) or 0
    if (w is None or w.last_import_id is None) and not has_events:
        raise AppError(409, "week_empty", "이 주에는 올린 파일도 일정도 없습니다. 파일을 먼저 올려 주세요.")
    now = datetime.now(UTC)
    values = {"confirmed_by": admin.id, "confirmed_at": now, "note": (note or "").strip()[:500] or None, "updated_at": now}
    await session.execute(
        pg_insert(NewsCalendarWeek).values(week_start=week, **values).on_conflict_do_update(index_elements=["week_start"], set_=values)
    )
    await session.commit()
    return (await list_weeks(session, week, week))[0]


async def unconfirm_week(session: AsyncSession, admin: User, week: date, reason: str | None) -> dict:
    _check_week_start(week)
    text = _reason(reason)
    w = await session.get(NewsCalendarWeek, week)
    if w is None or w.confirmed_at is None:
        raise AppError(409, "week_not_confirmed", "확인되지 않은 주입니다.")
    w.confirmed_at, w.confirmed_by, w.note, w.updated_at = None, None, f"확인 취소: {text}", datetime.now(UTC)
    await session.commit()
    return (await list_weeks(session, week, week))[0]


# ---------------------------------------------------------------- 일정 조회·직접 입력·수정


def _restricted_condition():
    return (NewsEvent.event_type_id.is_not(None)) & (NewsEventType.is_active.is_(True))


def _event_out(e: NewsEvent, t: NewsEventType | None) -> dict:
    return {
        "id": e.id,
        "event_type_id": e.event_type_id,
        "event_type_code": t.code if t else None,
        "event_type_name": t.name_ko if t else None,
        "scope_code": t.scope_code if t else None,
        "restricted": bool(t and t.is_active),
        "source": e.source,
        "country": e.country,
        "title": e.title,
        "impact": e.impact,
        "scheduled_at": e.scheduled_at,
        "time_unknown": e.time_unknown,
        "week_start": e.week_start,
        "status": e.status,
        "manual_override": e.manual_override,
        "updated_at": e.updated_at,
    }


async def list_events(
    session: AsyncSession,
    date_from: datetime,
    date_to: datetime,
    *,
    restricted_only: bool,
    include_cancelled: bool,
    scope_code: str | None,
    page: int,
    size: int,
) -> dict:
    cond = [NewsEvent.scheduled_at >= date_from, NewsEvent.scheduled_at < date_to]
    if restricted_only:
        cond.append(_restricted_condition())
    if not include_cancelled:
        cond.append(NewsEvent.status == "SCHEDULED")
    if scope_code:
        cond.append(NewsEventType.scope_code == scope_code)
    base = select(NewsEvent, NewsEventType).outerjoin(NewsEventType, NewsEventType.id == NewsEvent.event_type_id).where(*cond)
    total = await session.scalar(select(func.count()).select_from(base.subquery())) or 0
    rows = (
        await session.execute(base.order_by(NewsEvent.scheduled_at, NewsEvent.id).offset((page - 1) * size).limit(size))
    ).all()
    return {"items": [_event_out(e, t) for e, t in rows], **_pages(total, page, size)}


async def _event_with_type(session: AsyncSession, event_id: int) -> tuple[NewsEvent, NewsEventType | None]:
    e = await session.get(NewsEvent, event_id)
    if e is None:
        raise AppError(404, "news_event_not_found", "일정을 찾을 수 없습니다.")
    t = await session.get(NewsEventType, e.event_type_id) if e.event_type_id else None
    return e, t


def _aware(value: datetime) -> datetime:
    if value.tzinfo is None:
        raise AppError(422, "timezone_required", "발표 시각은 시간대가 붙은 값(UTC)으로 보내 주세요.")
    return value.astimezone(UTC)


async def create_event(
    session: AsyncSession, admin: User, event_type_id: int, scheduled_at: datetime, reason: str | None
) -> dict:
    """관리자 직접 입력. 대상 지표를 골라 넣는다 (참고용 일정은 파일로만 들어온다)."""
    text = _reason(reason)
    t = await session.get(NewsEventType, event_type_id)
    if t is None:
        raise AppError(404, "event_type_not_found", "대상 지표를 찾을 수 없습니다.")
    when = _aware(scheduled_at)
    country = "USD" if t.scope_code == "OIL" else t.scope_code
    e = NewsEvent(
        event_type_id=t.id,
        source="ADMIN",
        country=country,
        title=t.name_en,
        impact=None,
        scheduled_at=when,
        week_start=week_start_of(when),
        manual_override=True,
        created_by=admin.id,
        updated_by=admin.id,
    )
    session.add(e)
    await session.flush()
    session.add(NewsEventHistory(event_id=e.id, action="CREATED", after=_snapshot(e), reason=text, changed_by=admin.id))
    await session.commit()
    return _event_out(e, t)


async def update_event(session: AsyncSession, admin: User, event_id: int, data: dict) -> dict:
    """시각·상태·지표 연결 수정. 수정한 일정은 manual_override가 되어 파일을 다시 올려도 바뀌지 않는다."""
    text = _reason(data.get("reason"))
    e, t = await _event_with_type(session, event_id)
    before = _snapshot(e)
    changed = False
    if data.get("scheduled_at") is not None:
        when = _aware(data["scheduled_at"])
        if when != e.scheduled_at:
            e.scheduled_at, e.week_start, e.time_unknown, changed = when, week_start_of(when), False, True
    if data.get("event_type_id", "unset") != "unset":
        new_type_id = data.get("event_type_id")
        if new_type_id is not None:
            t = await session.get(NewsEventType, new_type_id)
            if t is None:
                raise AppError(404, "event_type_not_found", "대상 지표를 찾을 수 없습니다.")
        else:
            t = None
        if e.event_type_id != new_type_id:
            e.event_type_id, changed = new_type_id, True
    status = data.get("status")
    if status is not None:
        if status not in ("SCHEDULED", "CANCELLED"):
            raise AppError(422, "invalid_status", "상태는 SCHEDULED 또는 CANCELLED입니다.")
        if status != e.status:
            e.status, changed = status, True
    if not changed:
        raise AppError(422, "nothing_changed", "바뀐 내용이 없습니다.")
    e.manual_override = True
    e.updated_by = admin.id
    e.updated_at = datetime.now(UTC)
    if before["status"] != e.status:
        action = "CANCELLED" if e.status == "CANCELLED" else "RESTORED"
    elif before["scheduled_at"] != _iso(e.scheduled_at):
        action = "TIME_CHANGED"
    else:
        action = "UPDATED"
    session.add(NewsEventHistory(event_id=e.id, action=action, before=before, after=_snapshot(e), reason=text, changed_by=admin.id))
    await session.commit()
    return _event_out(e, t)


async def event_history(session: AsyncSession, event_id: int) -> list[dict]:
    await _event_with_type(session, event_id)
    rows = (
        await session.execute(
            select(NewsEventHistory, User.email)
            .outerjoin(User, User.id == NewsEventHistory.changed_by)
            .where(NewsEventHistory.event_id == event_id)
            .order_by(NewsEventHistory.changed_at.desc(), NewsEventHistory.id.desc())
        )
    ).all()
    return [
        {
            "id": h.id,
            "action": h.action,
            "before": h.before,
            "after": h.after,
            "reason": h.reason,
            "import_id": h.import_id,
            "admin_email": email,
            "changed_at": h.changed_at,
        }
        for h, email in rows
    ]
