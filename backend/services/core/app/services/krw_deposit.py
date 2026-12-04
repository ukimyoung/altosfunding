"""원화(KRW) 입금 — 1단계: 관리자 설정·기준 환율 (2026-12-05 사용자 결정).

회원이 충전할 USDT를 정하면 원화를 계산해 안내하고, 회원이 회사 계좌로 송금하면 관리자가 확인해 승인한다.
이 모듈은 설정(core.platform_config KRW_DEPOSIT.settings)과 기준 환율(core.fx_rates), 원화 계산식을 맡는다.
입금 신청·승인은 2단계에서 core.deposit_requests에 붙인다.

계산식
    적용 환율 = 기준 환율 × (1 + 가산율%)          (소수 둘째 자리 반올림)
    입금 원화 = ⌈USDT × 적용 환율 × (1 + 수수료율%)⌉  (올림 단위 1·10·100원)
    수수료    = USDT × 적용 환율 × 수수료율%          (1원 반올림), 환산 금액 = 입금 원화 − 수수료

기준 환율
    AUTO  : Worker가 FX_RATE_SECONDS(기본 60초)마다 업비트 KRW-USDT 현재가를 받아 저장한 가장 최근 값.
            FX_RATE_STALE_SECONDS(기본 5분)보다 오래되면 견적을 막는다 (잘못된 환율로 고정되지 않게).
    MANUAL: 관리자가 설정 화면에서 입력한 값.
"""

import logging
import math
from datetime import UTC, datetime, timedelta
from decimal import ROUND_CEILING, ROUND_HALF_UP, Decimal, InvalidOperation

import httpx
from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.config import settings as app_settings
from app.errors import AppError
from app.models import FxRate, PlatformConfig, PlatformConfigHistory, User

logger = logging.getLogger(__name__)

SCOPE = "KRW_DEPOSIT"
KEY = "settings"
PAIR = "USDT/KRW"

ELIGIBILITIES = ("ALL", "KYC_APPROVED")
RATE_MODES = ("AUTO", "MANUAL")
RATE_SOURCES = ("UPBIT",)
ROUND_UNITS = (1, 10, 100)

DEFAULTS: dict = {
    "enabled": False,
    "eligibility": "ALL",
    "bank": {"bank_name": "", "account_number": "", "account_holder": ""},
    "rate_mode": "AUTO",
    "rate_source": "UPBIT",
    "manual_rate": None,
    "markup_pct": 0.5,
    "fee_pct": 0.0,
    "quote_minutes": 60,
    "min_usdt": 10.0,
    "max_usdt": None,
    "daily_max_usdt": None,
    "round_unit": 1,
    "notice": "",
}

# 변경 이력에 보여 줄 항목 이름
FIELD_LABELS = {
    "enabled": "사용 여부",
    "eligibility": "이용 대상",
    "bank": "입금 계좌",
    "rate_mode": "환율 방식",
    "rate_source": "자동 환율 출처",
    "manual_rate": "수동 환율",
    "markup_pct": "가산율",
    "fee_pct": "수수료율",
    "quote_minutes": "금액 고정 시간",
    "min_usdt": "1회 최소",
    "max_usdt": "1회 최대",
    "daily_max_usdt": "하루 최대",
    "round_unit": "올림 단위",
    "notice": "안내 문구",
}

CENT = Decimal("0.01")


# ── 설정 ────────────────────────────────────────────────────


def _merge(raw: object) -> dict:
    """저장된 값에 빠진 항목은 기본값으로 채운다 (나중에 항목이 늘어도 기존 값이 깨지지 않게)."""
    merged = {**DEFAULTS, "bank": dict(DEFAULTS["bank"])}
    if isinstance(raw, dict):
        for key in DEFAULTS:
            if key in raw:
                merged[key] = raw[key]
        if isinstance(raw.get("bank"), dict):
            merged["bank"] = {k: str(raw["bank"].get(k) or "") for k in DEFAULTS["bank"]}
    return merged


async def get_settings(session: AsyncSession) -> dict:
    raw = await session.scalar(select(PlatformConfig.value).where(PlatformConfig.scope == SCOPE, PlatformConfig.key == KEY))
    return _merge(raw)


def _num(value: object, label: str, *, low: Decimal, high: Decimal, places: int = 2, allow_none: bool = False) -> float | None:
    if value is None or value == "":
        if allow_none:
            return None
        raise AppError(422, "invalid_krw_settings", f"{label}을(를) 입력해 주세요.")
    try:
        number = Decimal(str(value))
    except (InvalidOperation, ValueError) as exc:
        raise AppError(422, "invalid_krw_settings", f"{label} 값이 올바르지 않습니다.") from exc
    if not number.is_finite() or number < low or number > high:
        raise AppError(422, "invalid_krw_settings", f"{label}은(는) {low:f} 이상 {high:f} 이하로 입력해 주세요.")
    if number != number.quantize(Decimal(1).scaleb(-places)):
        raise AppError(422, "invalid_krw_settings", f"{label}은(는) 소수점 {places}자리까지 입력할 수 있습니다.")
    return float(number)


def _text(value: object, label: str, max_len: int) -> str:
    text = str(value or "").strip()
    if len(text) > max_len:
        raise AppError(422, "invalid_krw_settings", f"{label}은(는) {max_len}자 이하로 입력해 주세요.")
    return text


def validate_settings(payload: dict) -> dict:
    """화면에서 받은 설정을 검사해 저장할 형태로 만든다."""
    data = _merge(payload)
    out: dict = {}
    out["enabled"] = bool(data["enabled"])

    if data["eligibility"] not in ELIGIBILITIES:
        raise AppError(422, "invalid_krw_settings", "이용 대상은 전체 회원 또는 KYC 완료 회원만 중에서 고르세요.")
    out["eligibility"] = data["eligibility"]

    bank = data["bank"]
    out["bank"] = {
        "bank_name": _text(bank.get("bank_name"), "은행명", 50),
        "account_number": _text(bank.get("account_number"), "계좌번호", 50),
        "account_holder": _text(bank.get("account_holder"), "예금주", 50),
    }

    if data["rate_mode"] not in RATE_MODES:
        raise AppError(422, "invalid_krw_settings", "환율 방식은 자동 또는 수동 중에서 고르세요.")
    out["rate_mode"] = data["rate_mode"]
    if data["rate_source"] not in RATE_SOURCES:
        raise AppError(422, "invalid_krw_settings", "지원하지 않는 환율 출처입니다.")
    out["rate_source"] = data["rate_source"]
    out["manual_rate"] = _num(
        data["manual_rate"], "수동 환율", low=Decimal("1"), high=Decimal("100000"), allow_none=out["rate_mode"] == "AUTO"
    )

    out["markup_pct"] = _num(data["markup_pct"], "가산율", low=Decimal("0"), high=Decimal("20"))
    out["fee_pct"] = _num(data["fee_pct"], "수수료율", low=Decimal("0"), high=Decimal("20"))

    try:
        minutes_dec = Decimal(str(data["quote_minutes"]))
    except (InvalidOperation, ValueError) as exc:
        raise AppError(422, "invalid_krw_settings", "금액 고정 시간(분)이 올바르지 않습니다.") from exc
    if not minutes_dec.is_finite() or minutes_dec != minutes_dec.to_integral_value():
        raise AppError(422, "invalid_krw_settings", "금액 고정 시간은 분 단위 정수로 입력해 주세요.")
    minutes = int(minutes_dec)
    if not 5 <= minutes <= 1440:
        raise AppError(422, "invalid_krw_settings", "금액 고정 시간은 5분 이상 1,440분(24시간) 이하로 입력해 주세요.")
    out["quote_minutes"] = minutes

    big = Decimal("10000000")
    out["min_usdt"] = _num(data["min_usdt"], "1회 최소 금액", low=CENT, high=big)
    out["max_usdt"] = _num(data["max_usdt"], "1회 최대 금액", low=CENT, high=big, allow_none=True)
    out["daily_max_usdt"] = _num(data["daily_max_usdt"], "하루 최대 금액", low=CENT, high=big, allow_none=True)
    if out["max_usdt"] is not None and out["max_usdt"] < out["min_usdt"]:
        raise AppError(422, "invalid_krw_settings", "1회 최대 금액은 1회 최소 금액보다 작을 수 없습니다.")
    if out["daily_max_usdt"] is not None and out["daily_max_usdt"] < out["min_usdt"]:
        raise AppError(422, "invalid_krw_settings", "하루 최대 금액은 1회 최소 금액보다 작을 수 없습니다.")

    try:
        unit_dec = Decimal(str(data["round_unit"]))
    except (InvalidOperation, ValueError) as exc:
        raise AppError(422, "invalid_krw_settings", "올림 단위가 올바르지 않습니다.") from exc
    unit = int(unit_dec) if unit_dec.is_finite() and unit_dec == unit_dec.to_integral_value() else 0
    if unit not in ROUND_UNITS:
        raise AppError(422, "invalid_krw_settings", "올림 단위는 1원, 10원, 100원 중에서 고르세요.")
    out["round_unit"] = unit

    out["notice"] = _text(data["notice"], "안내 문구", 2000)

    if out["enabled"] and not all(out["bank"].values()):
        raise AppError(422, "invalid_krw_settings", "원화 입금을 켜려면 은행명·계좌번호·예금주를 모두 입력해 주세요.")
    return out


def changed_fields(old: dict | None, new: dict) -> list[str]:
    old = _merge(old) if old is not None else {}
    return [FIELD_LABELS[k] for k in DEFAULTS if old.get(k) != new.get(k)]


async def update_settings(session: AsyncSession, admin: User, payload: dict, reason: str) -> dict:
    reason = (reason or "").strip()
    if not reason:
        raise AppError(422, "reason_required", "변경 사유를 입력해 주세요.")
    if len(reason) > 500:
        raise AppError(422, "reason_too_long", "변경 사유는 500자 이하로 입력해 주세요.")
    new = validate_settings(payload)
    # 동시에 두 관리자가 저장해도 이력의 이전 값이 맞도록 행을 잠근다
    old_raw = await session.scalar(
        select(PlatformConfig.value)
        .where(PlatformConfig.scope == SCOPE, PlatformConfig.key == KEY)
        .with_for_update()
    )
    old = _merge(old_raw)
    if old == new:
        raise AppError(422, "no_changes", "바뀐 항목이 없습니다.")
    await session.execute(
        pg_insert(PlatformConfig)
        .values(scope=SCOPE, key=KEY, value=new, description="원화(KRW) 입금 설정 — 백오피스 운영 관리 > 원화 입금 설정")
        .on_conflict_do_update(index_elements=["scope", "key"], set_={"value": new, "updated_at": func.now()})
    )
    session.add(
        PlatformConfigHistory(scope=SCOPE, key=KEY, old_value=old, new_value=new, changed_by=admin.id, reason=reason)
    )
    await session.commit()
    return new


async def settings_history(session: AsyncSession, page: int, size: int) -> dict:
    cond = (PlatformConfigHistory.scope == SCOPE, PlatformConfigHistory.key == KEY)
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
            "changes": changed_fields(h.old_value, _merge(h.new_value)),
            "old_value": _merge(h.old_value) if h.old_value is not None else None,
            "new_value": _merge(h.new_value),
            "reason": h.reason,
            "admin_email": email,
            "changed_at": h.created_at,
        }
        for h, email in rows
    ]
    return {"items": items, "total": total, "page": page, "size": size, "pages": math.ceil(total / size) if size else 0}


# ── 환율 ────────────────────────────────────────────────────


async def latest_rate(session: AsyncSession, source: str) -> FxRate | None:
    return await session.scalar(
        select(FxRate)
        .where(FxRate.source == source, FxRate.pair == PAIR)
        .order_by(FxRate.fetched_at.desc(), FxRate.id.desc())
        .limit(1)
    )


def applied_rate(base_rate: Decimal, markup_pct: float) -> Decimal:
    return (base_rate * (1 + Decimal(str(markup_pct)) / 100)).quantize(CENT, ROUND_HALF_UP)


async def rate_status(session: AsyncSession, current: dict | None = None, now: datetime | None = None) -> dict:
    """지금 견적에 쓸 기준 환율·적용 환율과, 견적을 낼 수 있는지."""
    current = current or await get_settings(session)
    now = now or datetime.now(UTC)
    latest = await latest_rate(session, current["rate_source"])
    auto = {
        "source": current["rate_source"],
        "rate": float(latest.rate) if latest else None,
        "fetched_at": latest.fetched_at if latest else None,
        "stale": latest is None
        or (now - latest.fetched_at) > timedelta(seconds=app_settings.fx_rate_stale_seconds),
    }
    if current["rate_mode"] == "MANUAL":
        base = Decimal(str(current["manual_rate"])) if current["manual_rate"] else None
        base_at = None
        available = base is not None
    else:
        base = latest.rate if latest else None
        base_at = auto["fetched_at"]
        available = base is not None and not auto["stale"]
    return {
        "mode": current["rate_mode"],
        "base_rate": float(base) if base is not None else None,
        "base_rate_at": base_at,
        "applied_rate": float(applied_rate(Decimal(base), current["markup_pct"])) if base is not None else None,
        "available": available,
        "auto": auto,
    }


def calc_quote(usdt: Decimal, rate: Decimal, fee_pct: float, round_unit: int) -> dict:
    """USDT 금액 → 입금할 원화. rate는 적용 환율(가산율 포함)."""
    fee_ratio = Decimal(str(fee_pct)) / 100
    converted = usdt * rate
    unit = Decimal(round_unit)
    total = ((converted * (1 + fee_ratio)) / unit).to_integral_value(ROUND_CEILING) * unit
    fee = (converted * fee_ratio).quantize(Decimal(1), ROUND_HALF_UP)
    return {"converted_krw": int(total - fee), "fee_krw": int(fee), "total_krw": int(total)}


async def fetch_upbit_rate() -> Decimal:
    """업비트 공개 시세 API의 KRW-USDT 현재가 (키 불필요)."""
    url = f"{app_settings.upbit_api_url.rstrip('/')}/v1/ticker"
    async with httpx.AsyncClient(timeout=app_settings.fx_rate_http_timeout_seconds) as client:
        response = await client.get(url, params={"markets": "KRW-USDT"}, headers={"Accept": "application/json"})
        response.raise_for_status()
        data = response.json()
    try:
        price = Decimal(str(data[0]["trade_price"]))
    except (KeyError, IndexError, TypeError, InvalidOperation) as exc:
        raise ValueError(f"업비트 응답 형식이 올바르지 않습니다: {str(data)[:200]}") from exc
    if not price.is_finite() or price <= 0:
        raise ValueError(f"업비트 환율이 올바르지 않습니다: {price}")
    return price.quantize(Decimal("0.0001"))


FETCHERS = {"UPBIT": fetch_upbit_rate}


async def refresh_rate(session: AsyncSession, source: str = "UPBIT") -> FxRate:
    try:
        rate = await FETCHERS[source]()
    except (httpx.HTTPError, ValueError) as exc:
        logger.warning("기준 환율(%s) 받기 실패: %s", source, exc)
        raise AppError(502, "fx_rate_unavailable", "기준 환율을 받지 못했습니다. 잠시 후 다시 시도하거나 수동 환율을 쓰세요.") from exc
    row = FxRate(source=source, pair=PAIR, rate=rate)
    session.add(row)
    await session.commit()
    await session.refresh(row)
    return row


async def collect(sessionmaker: async_sessionmaker[AsyncSession]) -> dict:
    """Worker 주기 작업: 자동 환율 출처에서 현재가를 받아 저장하고, 오래된 이력을 지운다."""
    async with sessionmaker() as session:
        current = await get_settings(session)
        row = await refresh_rate(session, current["rate_source"])
        cutoff = datetime.now(UTC) - timedelta(days=app_settings.fx_rate_retention_days)
        deleted = (await session.execute(delete(FxRate).where(FxRate.fetched_at < cutoff))).rowcount
        await session.commit()
    result: dict = {"rate": float(row.rate)}
    if deleted:
        result["deleted"] = deleted
    return result
