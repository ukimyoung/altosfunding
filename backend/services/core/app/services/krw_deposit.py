"""원화(KRW) 입금 — 1단계: 관리자 설정·기준 환율 (2026-12-05 사용자 결정).

회원이 충전할 USDT를 정하면 원화를 계산해 안내하고, 회원이 회사 계좌로 송금하면 관리자가 확인해 승인한다.
이 모듈은 설정(core.platform_config KRW_DEPOSIT.settings)과 기준 환율(core.fx_rates), 원화 계산식을 맡는다.
입금 신청·승인은 2단계에서 core.deposit_requests에 붙인다.

계산식
    적용 환율 = 기준 환율 × (1 + 가산율%)          (소수 둘째 자리 반올림)
    입금 원화 = ⌈USDT × 적용 환율 × (1 + 수수료율%)⌉  (올림 단위 1·10·100원)
    수수료    = USDT × 적용 환율 × 수수료율%          (1원 반올림), 환산 금액 = 입금 원화 − 수수료

기준 환율
    AUTO  : Worker가 FX_RATE_SECONDS(기본 30분, 실패 시 1분 뒤 재시도)마다 업비트 KRW-USDT 현재가를 받아 저장한 가장 최근 값.
            백오피스 '업비트 환율 지금 받기'는 즉시 받는다. FX_RATE_STALE_SECONDS(기본 40분)보다 오래되면 견적을 막는다 (잘못된 환율로 고정되지 않게).
    MANUAL: 관리자가 설정 화면에서 입력한 값.
"""

import logging
import math
from datetime import UTC, datetime, timedelta
from decimal import ROUND_CEILING, ROUND_DOWN, ROUND_HALF_UP, Decimal, InvalidOperation
from zoneinfo import ZoneInfo

import httpx
from sqlalchemy import delete, func, select, text, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.config import settings as app_settings
from app.errors import AppError
from app.models import (
    DepositRequest,
    FxRate,
    PlatformConfig,
    PlatformConfigHistory,
    User,
)
from app.services import service_control
from app.services.wallet import money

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
KST = ZoneInfo("Asia/Seoul")
BANK_KRW = "ASSET:BANK_KRW"
KRW_DEPOSIT_FEE = "REVENUE:KRW_DEPOSIT_FEE"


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


# ── 2단계: 회원 신청·취소, 관리자 승인, 만료 ───────────────────
# 신청은 core.deposit_requests(method='KRW')에 저장한다. 상태와 정산 규칙은
# supabase/migrations/20261205020000_core_krw_deposit_requests.sql 머리말 참고.

KRW = "KRW"
SENDER_NAME_MAX = 20
OPEN_STATUSES = ("PENDING", "APPROVED")  # 하루 한도에 넣는 상태 (만료·취소·반려는 빼고)


def _floor_cent(value: Decimal) -> Decimal:
    return value.quantize(CENT, ROUND_DOWN)


def _kst_day_start(now: datetime) -> datetime:
    local = now.astimezone(KST)
    return local.replace(hour=0, minute=0, second=0, microsecond=0).astimezone(UTC)


def _clean_sender_name(value: str | None) -> str:
    name = " ".join((value or "").split())
    if not name:
        raise AppError(422, "sender_name_required", "송금인 명을 입력해 주세요.")
    if len(name) > SENDER_NAME_MAX:
        raise AppError(422, "invalid_sender_name", f"송금인 명은 {SENDER_NAME_MAX}자 이하로 입력해 주세요.")
    return name


def _unavailable_reason(current: dict, user: User, rate: dict) -> str | None:
    if not current["enabled"]:
        return "disabled"
    if current["eligibility"] == "KYC_APPROVED" and user.kyc_status != "APPROVED":
        return "kyc_required"
    if not rate["available"]:
        return "rate_unavailable"
    return None


UNAVAILABLE = {
    "disabled": (403, "krw_deposit_disabled", "지금은 원화 입금을 이용할 수 없습니다."),
    "kyc_required": (403, "kyc_required", "원화 입금은 본인 인증(KYC)을 마친 회원만 이용할 수 있습니다."),
    "rate_unavailable": (503, "fx_rate_unavailable", "환율 정보를 불러오지 못했습니다. 잠시 후 다시 시도해 주세요."),
}


async def _used_today(session: AsyncSession, user_id, now: datetime) -> Decimal:
    value = await session.scalar(
        select(func.coalesce(func.sum(DepositRequest.requested_usdt), 0)).where(
            DepositRequest.user_id == user_id,
            DepositRequest.method == KRW,
            DepositRequest.status.in_(OPEN_STATUSES),
            DepositRequest.created_at >= _kst_day_start(now),
        )
    )
    return Decimal(value or 0)


async def open_request(session: AsyncSession, user_id, now: datetime | None = None) -> DepositRequest | None:
    """회원의 진행 중인 원화 신청 (기한 안의 PENDING). 한 번에 하나만 둘 수 있다."""
    now = now or datetime.now(UTC)
    return await session.scalar(
        select(DepositRequest)
        .where(
            DepositRequest.user_id == user_id,
            DepositRequest.method == KRW,
            DepositRequest.status == "PENDING",
            DepositRequest.quote_expires_at > now,
        )
        .order_by(DepositRequest.created_at.desc())
        .limit(1)
    )


async def member_config(session: AsyncSession, user: User) -> dict:
    """웹 원화 입금 탭에 필요한 값. 계좌 정보는 신청한 뒤에만 보여 준다."""
    now = datetime.now(UTC)
    current = await get_settings(session)
    rate = await rate_status(session, current, now)
    reason = _unavailable_reason(current, user, rate)
    used = await _used_today(session, user.id, now)
    daily_max = current["daily_max_usdt"]
    pending = await open_request(session, user.id, now)
    return {
        "enabled": current["enabled"],
        "available": reason is None,
        "unavailable_reason": reason,
        "applied_rate": rate["applied_rate"],
        "rate_at": rate["base_rate_at"],
        "fee_pct": current["fee_pct"],
        "round_unit": current["round_unit"],
        "quote_minutes": current["quote_minutes"],
        "min_usdt": current["min_usdt"],
        "max_usdt": current["max_usdt"],
        "daily_max_usdt": daily_max,
        "daily_remaining_usdt": None if daily_max is None else float(max(Decimal(str(daily_max)) - used, Decimal(0))),
        "notice": [line.strip() for line in current["notice"].splitlines() if line.strip()],
        "open_request": request_out(pending) if pending else None,
    }


def _check_amount(current: dict, amount: object) -> Decimal:
    value = money(amount, "충전 금액")
    minimum = Decimal(str(current["min_usdt"]))
    if value < minimum:
        raise AppError(400, "amount_below_minimum", f"최소 충전 금액은 {minimum:,.2f} USDT입니다.", {"min_usdt": float(minimum)})
    if current["max_usdt"] is not None and value > Decimal(str(current["max_usdt"])):
        raise AppError(
            400, "amount_above_maximum", f"1회 최대 충전 금액은 {current['max_usdt']:,.2f} USDT입니다.",
            {"max_usdt": current["max_usdt"]},
        )
    return value


async def _quote_context(session: AsyncSession, user: User, now: datetime) -> tuple[dict, dict]:
    current = await get_settings(session)
    rate = await rate_status(session, current, now)
    reason = _unavailable_reason(current, user, rate)
    if reason:
        status, code, message = UNAVAILABLE[reason]
        raise AppError(status, code, message)
    return current, rate


def _quote_out(usdt: Decimal, rate: dict, current: dict) -> dict:
    quote = calc_quote(usdt, Decimal(str(rate["applied_rate"])), current["fee_pct"], current["round_unit"])
    return {
        "usdt": float(usdt),
        "applied_rate": rate["applied_rate"],
        "rate_at": rate["base_rate_at"],
        "fee_pct": current["fee_pct"],
        **quote,
        "quote_minutes": current["quote_minutes"],
    }


async def quote(session: AsyncSession, user: User, amount: object) -> dict:
    """화면 미리보기용 계산 (저장하지 않음)."""
    await service_control.ensure_open(session, "deposit")  # 긴급 점검: 입금
    now = datetime.now(UTC)
    current, rate = await _quote_context(session, user, now)
    return _quote_out(_check_amount(current, amount), rate, current)


async def create_request(
    session: AsyncSession, user: User, amount: object, sender_name: str | None, expected_total_krw: int | None
) -> DepositRequest:
    await service_control.ensure_open(session, "deposit")  # 긴급 점검: 입금
    now = datetime.now(UTC)
    name = _clean_sender_name(sender_name)
    current, rate = await _quote_context(session, user, now)
    usdt = _check_amount(current, amount)

    # 같은 회원이 동시에 신청해도 하루 한도·진행 중 신청 검사가 어긋나지 않게 회원별로 줄 세운다
    await session.execute(
        text("select pg_advisory_xact_lock(hashtext('core.krw_deposit:' || :uid))"), {"uid": str(user.id)}
    )
    pending = await open_request(session, user.id, now)
    if pending is not None:
        raise AppError(
            409, "krw_deposit_in_progress", "진행 중인 원화 입금 신청이 있습니다. 송금을 마치거나 신청을 취소한 뒤 다시 신청해 주세요.",
            {"request_id": pending.id},
        )
    if current["daily_max_usdt"] is not None:
        remaining = Decimal(str(current["daily_max_usdt"])) - await _used_today(session, user.id, now)
        if usdt > remaining:
            raise AppError(
                400, "daily_limit_exceeded", f"오늘 원화로 충전할 수 있는 금액은 {max(remaining, Decimal(0)):f} USDT 남았습니다.",
                {"daily_remaining_usdt": float(max(remaining, Decimal(0)))},
            )

    q = _quote_out(usdt, rate, current)
    if expected_total_krw is not None and expected_total_krw != q["total_krw"]:
        # 화면에 보여 준 금액과 달라졌으면(환율·설정 변경) 새 금액을 보여 주고 다시 확인받는다
        raise AppError(409, "quote_changed", "환율이 바뀌어 입금할 금액이 달라졌습니다. 새 금액을 확인해 주세요.", {"quote": q})

    req = DepositRequest(
        user_id=user.id,
        method=KRW,
        amount=usdt,
        requested_usdt=usdt,
        status="PENDING",
        krw_amount=q["total_krw"],
        krw_converted=q["converted_krw"],
        krw_fee=q["fee_krw"],
        base_rate=Decimal(str(rate["base_rate"])),
        applied_rate=Decimal(str(rate["applied_rate"])),
        rate_source=current["rate_source"] if current["rate_mode"] == "AUTO" else "MANUAL",
        markup_pct=Decimal(str(current["markup_pct"])),
        fee_pct=Decimal(str(current["fee_pct"])),
        sender_name=name,
        bank_snapshot=dict(current["bank"]),
        quote_expires_at=now + timedelta(minutes=current["quote_minutes"]),
    )
    session.add(req)
    await session.commit()
    await session.refresh(req)
    return req


async def get_my_request(session: AsyncSession, user: User, request_id: int) -> DepositRequest:
    req = await session.scalar(
        select(DepositRequest).where(
            DepositRequest.id == request_id, DepositRequest.user_id == user.id, DepositRequest.method == KRW
        )
    )
    if req is None:
        raise AppError(404, "request_not_found", "원화 입금 신청을 찾을 수 없습니다.")
    return req


async def get_request(session: AsyncSession, request_id: int) -> DepositRequest:
    req = await session.get(DepositRequest, request_id)
    if req is None or req.method != KRW:
        raise AppError(404, "request_not_found", "원화 입금 신청을 찾을 수 없습니다.")
    return req


async def cancel_request(session: AsyncSession, user: User, request_id: int) -> DepositRequest:
    req = await session.scalar(
        select(DepositRequest)
        .where(DepositRequest.id == request_id, DepositRequest.user_id == user.id, DepositRequest.method == KRW)
        .with_for_update()
    )
    if req is None:
        raise AppError(404, "request_not_found", "원화 입금 신청을 찾을 수 없습니다.")
    if req.status != "PENDING":
        raise AppError(409, "invalid_status", "이미 처리되었거나 만료된 신청은 취소할 수 없습니다.")
    req.status = "CANCELLED"
    req.cancelled_at = datetime.now(UTC)
    await session.commit()
    return req


def request_out(req: DepositRequest) -> dict:
    """회원에게 보여 주는 원화 신청 (송금 안내 화면을 다시 열 때도 쓴다)."""
    return {
        "request_id": req.id,
        "status": req.status,
        "usdt": float(req.requested_usdt),
        "credited_usdt": float(req.amount) if req.status == "APPROVED" else None,
        "total_krw": req.krw_amount,
        "converted_krw": req.krw_converted,
        "fee_krw": req.krw_fee,
        "fee_pct": float(req.fee_pct) if req.fee_pct is not None else 0.0,
        "applied_rate": float(req.applied_rate),
        "sender_name": req.sender_name,
        "bank": req.bank_snapshot or {},
        "expires_at": req.quote_expires_at,
        "created_at": req.created_at,
        "reject_reason": req.reject_reason,
        "reject_reason_en": req.reject_reason_en,
    }


async def expire_due(session: AsyncSession, now: datetime | None = None) -> dict:
    """Worker 주기 작업: 기한이 지난 PENDING 원화 신청을 EXPIRED로 바꾼다."""
    now = now or datetime.now(UTC)
    result = await session.execute(
        update(DepositRequest)
        .where(DepositRequest.method == KRW, DepositRequest.status == "PENDING", DepositRequest.quote_expires_at <= now)
        .values(status="EXPIRED", updated_at=func.now())
    )
    await session.commit()
    return {"expired": result.rowcount} if result.rowcount else {}


# ── 관리자 승인 정산 ────────────────────────────────────────


async def settle(
    session: AsyncSession, req: DepositRequest, received_krw: int, received_at: datetime | None, now: datetime | None = None
) -> dict:
    """실제 받은 원화로 적립할 USDT를 계산한다 (저장하지 않음).

    - 기한 안에 들어옴: 신청 때 적용 환율. 금액까지 같으면 신청한 USDT 그대로.
    - 기한 지나 들어옴: 지금(승인 시점) 적용 환율로 다시 계산 (2026-12-05 사용자 결정).
    - 금액이 다름: 받은 원화 ÷ (환율 × (1 + 수수료율)), 소수 둘째 자리 내림.
    수수료율은 신청 때 값을 쓴다.
    """
    now = now or datetime.now(UTC)
    if req.method != KRW:
        raise AppError(400, "not_krw_deposit", "원화 입금 신청이 아닙니다.")
    try:
        krw = int(received_krw)
    except (TypeError, ValueError) as exc:
        raise AppError(422, "invalid_received_krw", "실제 입금 금액(원)을 입력해 주세요.") from exc
    if krw <= 0 or krw != received_krw:
        raise AppError(422, "invalid_received_krw", "실제 입금 금액은 1원 이상 정수로 입력해 주세요.")
    at = received_at or now
    if at.tzinfo is None:
        at = at.replace(tzinfo=UTC)
    if at > now + timedelta(minutes=5):
        raise AppError(422, "invalid_received_at", "입금 시각이 현재보다 늦을 수 없습니다.")

    on_time = at <= req.quote_expires_at
    if on_time:
        rate, basis = req.applied_rate, "QUOTE"
    else:
        current = await get_settings(session)
        status = await rate_status(session, current, now)
        if not status["available"]:
            raise AppError(
                409, "fx_rate_unavailable",
                "기한이 지난 입금은 지금 환율로 계산해야 하는데, 현재 환율을 쓸 수 없습니다. 환율을 확인하거나 수동 환율을 입력해 주세요.",
            )
        rate, basis = Decimal(str(status["applied_rate"])), "CURRENT"
    fee_ratio = (req.fee_pct or Decimal(0)) / 100

    if on_time and krw == req.krw_amount:
        credited = req.requested_usdt
        fee_usdt = (Decimal(req.krw_fee or 0) / rate).quantize(CENT, ROUND_HALF_UP)
    else:
        gross = _floor_cent(Decimal(krw) / rate)
        credited = _floor_cent(Decimal(krw) / (rate * (1 + fee_ratio)))
        fee_usdt = gross - credited
    if credited < CENT:
        raise AppError(422, "amount_too_small", "입금 금액이 너무 적어 적립할 USDT가 없습니다.")
    return {
        "received_krw": krw,
        "received_at": at,
        "on_time": on_time,
        "rate": float(rate),
        "rate_basis": basis,
        "credited_usdt": float(credited),
        "fee_usdt": float(fee_usdt),
        "requested_usdt": float(req.requested_usdt),
        "difference_krw": krw - req.krw_amount,
        "_credited": credited,
        "_fee": fee_usdt,
        "_rate": rate,
    }


def public_settlement(result: dict) -> dict:
    return {k: v for k, v in result.items() if not k.startswith("_")}


async def approve(
    session: AsyncSession, admin: User, req: DepositRequest, received_krw: int | None, received_at: datetime | None
) -> DepositRequest:
    """원화 입금 승인. req는 with_for_update로 잠근 상태여야 한다 (wallet.approve_deposit에서 부른다)."""
    from app.services import wallet as wallet_svc

    if req.status not in ("PENDING", "EXPIRED"):
        raise AppError(409, "invalid_status", f"이미 처리된 요청입니다 ({req.status}).")
    if received_krw is None:
        raise AppError(422, "invalid_received_krw", "실제 입금 금액(원)을 입력해 주세요.")
    result = await settle(session, req, received_krw, received_at)
    credited, fee = result["_credited"], result["_fee"]

    wallet = await wallet_svc.get_wallet(session, req.user_id, lock=True)
    journal = await wallet_svc._post_journal(
        session,
        entry_type="DEPOSIT_APPROVED",
        description=(
            f"원화 입금 승인 — {result['received_krw']:,}원 → {credited} USDT "
            f"(환율 {result['rate']:,.2f}, {'신청 환율' if result['rate_basis'] == 'QUOTE' else '승인 시점 환율'}, 수수료 {fee} USDT)"
        ),
        lines=[
            wallet_svc.Line(BANK_KRW, debit=credited + fee),
            wallet_svc.Line(wallet_svc.USER_WALLET, credit=credited, user_id=req.user_id),
            wallet_svc.Line(KRW_DEPOSIT_FEE, credit=fee),
        ],
        reference_type="deposit_request",
        reference_id=req.id,
        created_by=admin.id,
    )
    tx = await wallet_svc._change_balance(
        session, wallet, tx_type="DEPOSIT", direction="IN", amount=credited,
        description=f"원화 입금 승인 (요청 #{req.id}, {result['received_krw']:,}원)", journal=journal,
        reference_type="deposit_request", reference_id=req.id,
    )
    req.amount = credited
    req.received_krw = result["received_krw"]
    req.received_at = result["received_at"]
    req.settled_rate = result["_rate"]
    req.settled_rate_basis = result["rate_basis"]
    req.fee_usdt = fee
    req.status = "APPROVED"
    req.processed_by = admin.id
    req.processed_at = datetime.now(UTC)
    req.wallet_tx_id = tx.id
    await session.commit()
    return req
