"""원화(KRW) 출금 — 1단계: 관리자 설정·원화 계산식 (2026-12-05 사용자 결정).

회원이 출금할 USDT를 정하면 환율·수수료를 반영해 회사가 보낼 원화를 계산해 보여 주고,
회원이 받을 은행 계좌를 적어 신청하면 관리자가 은행에서 송금한 뒤 승인한다.
이 모듈은 설정(core.platform_config KRW_WITHDRAWAL.settings)과 계산식을 맡는다.
출금 신청·승인은 2단계에서 core.withdrawal_requests에 붙인다.

기준 환율은 원화 입금과 같이 쓴다 (KRW_DEPOSIT 설정의 환율 방식·출처·수동 환율, core.fx_rates).

계산식 (회사가 원화를 내주므로 입금과 반대로 환율을 낮추고 원화는 내림)
    적용 환율 = 기준 환율 × (1 − 차감율%)                     (소수 둘째 자리 내림)
    환산 원화 = ⌊USDT × 적용 환율⌋
    수수료    = USDT × 적용 환율 × 수수료율%                    (1원 반올림)
    받을 원화 = ⌊(환산 원화 − 수수료) / 내림 단위⌋ × 내림 단위   (1·10·100원)
"""

import math
from decimal import ROUND_DOWN, ROUND_FLOOR, ROUND_HALF_UP, Decimal, InvalidOperation

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.errors import AppError
from app.models import PlatformConfig, PlatformConfigHistory, User
from app.services import krw_deposit
from app.services.krw_deposit import _num, _text

SCOPE = "KRW_WITHDRAWAL"
KEY = "settings"

ELIGIBILITIES = krw_deposit.ELIGIBILITIES
ROUND_UNITS = krw_deposit.ROUND_UNITS
CENT = Decimal("0.01")

DEFAULTS: dict = {
    "enabled": False,
    "eligibility": "ALL",
    "markdown_pct": 0.5,
    "fee_pct": 0.0,
    "min_usdt": 10.0,
    "max_usdt": None,
    "daily_max_usdt": None,
    "round_unit": 1,
    "notice": "",
}

FIELD_LABELS = {
    "enabled": "사용 여부",
    "eligibility": "이용 대상",
    "markdown_pct": "차감율",
    "fee_pct": "수수료율",
    "min_usdt": "1회 최소",
    "max_usdt": "1회 최대",
    "daily_max_usdt": "하루 최대",
    "round_unit": "내림 단위",
    "notice": "안내 문구",
}


# ── 설정 ────────────────────────────────────────────────────


def _merge(raw: object) -> dict:
    merged = dict(DEFAULTS)
    if isinstance(raw, dict):
        for key in DEFAULTS:
            if key in raw:
                merged[key] = raw[key]
    return merged


async def get_settings(session: AsyncSession) -> dict:
    raw = await session.scalar(select(PlatformConfig.value).where(PlatformConfig.scope == SCOPE, PlatformConfig.key == KEY))
    return _merge(raw)


def validate_settings(payload: dict) -> dict:
    data = _merge(payload)
    out: dict = {"enabled": bool(data["enabled"])}
    if data["eligibility"] not in ELIGIBILITIES:
        raise AppError(422, "invalid_krw_settings", "이용 대상은 전체 회원 또는 KYC 완료 회원만 중에서 고르세요.")
    out["eligibility"] = data["eligibility"]
    out["markdown_pct"] = _num(data["markdown_pct"], "차감율", low=Decimal(0), high=Decimal(20))
    out["fee_pct"] = _num(data["fee_pct"], "수수료율", low=Decimal(0), high=Decimal(20))

    big = Decimal(10000000)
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
        raise AppError(422, "invalid_krw_settings", "내림 단위가 올바르지 않습니다.") from exc
    unit = int(unit_dec) if unit_dec.is_finite() and unit_dec == unit_dec.to_integral_value() else 0
    if unit not in ROUND_UNITS:
        raise AppError(422, "invalid_krw_settings", "내림 단위는 1원, 10원, 100원 중에서 고르세요.")
    out["round_unit"] = unit
    out["notice"] = _text(data["notice"], "안내 문구", 2000)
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
        .values(scope=SCOPE, key=KEY, value=new, description="원화(KRW) 출금 설정 — 백오피스 운영 관리 > 원화 입출금 설정")
        .on_conflict_do_update(index_elements=["scope", "key"], set_={"value": new, "updated_at": func.now()})
    )
    session.add(PlatformConfigHistory(scope=SCOPE, key=KEY, old_value=old, new_value=new, changed_by=admin.id, reason=reason))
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


# ── 환율·계산 ───────────────────────────────────────────────


def applied_rate(base_rate: Decimal, markdown_pct: float) -> Decimal:
    return (base_rate * (1 - Decimal(str(markdown_pct)) / 100)).quantize(CENT, ROUND_DOWN)


async def rate_status(session: AsyncSession, current: dict | None = None) -> dict:
    """원화 입금과 같은 기준 환율에 출금 차감율을 적용한 값과, 지금 견적을 낼 수 있는지."""
    current = current or await get_settings(session)
    base = await krw_deposit.rate_status(session)
    base_rate = base["base_rate"]
    return {
        "mode": base["mode"],
        "base_rate": base_rate,
        "base_rate_at": base["base_rate_at"],
        "applied_rate": float(applied_rate(Decimal(str(base_rate)), current["markdown_pct"])) if base_rate is not None else None,
        "available": base["available"],
        "auto": base["auto"],
    }


def calc_quote(usdt: Decimal, rate: Decimal, fee_pct: float, round_unit: int) -> dict:
    """출금 USDT → 회원이 받을 원화. rate는 적용 환율(차감율 반영)."""
    converted = usdt * rate
    converted_krw = int(converted.to_integral_value(ROUND_FLOOR))
    fee_krw = int((converted * Decimal(str(fee_pct)) / 100).quantize(Decimal(1), ROUND_HALF_UP))
    unit = Decimal(round_unit)
    payout = int((Decimal(converted_krw - fee_krw) / unit).to_integral_value(ROUND_FLOOR) * unit)
    payout = max(payout, 0)
    return {
        "converted_krw": converted_krw,
        "fee_krw": fee_krw,
        "rounding_krw": converted_krw - fee_krw - payout if payout > 0 else 0,
        "payout_krw": payout,
    }


def fee_usdt(usdt: Decimal, fee_pct: float) -> Decimal:
    """원장에 수수료 수익으로 넣을 USDT (센트 반올림)."""
    return (usdt * Decimal(str(fee_pct)) / 100).quantize(CENT, ROUND_HALF_UP)
