"""백오피스 '운영 관리 > 긴급 점검': 큰 장애 때 회원의 챌린지 구매·입금·출금을 멈추는 스위치 (2026-12-09 사용자 결정).

저장 위치는 core.platform_config SERVICE_CONTROL.emergency (JSON 하나).
    {purchase_enabled, deposit_enabled, withdraw_enabled, message_ko, message_en}
값이 없으면 모두 켜짐(정상 운영)으로 본다.

- 꺼진 기능은 서버에서도 막는다 (503 service_paused). 버튼만 끄면 오래 열린 화면·직접 호출로 들어올 수 있기 때문.
  구매 = POST /challenges/{id}/join
  입금 = USDT 입금 신청 + 원화 입금 견적·신청
  출금 = USDT 출금 신청 + 원화 출금 견적·신청
  펀디드 수익 출금(/payouts/request)은 통합 지갑 적립이라 이번엔 막지 않는다.
- 이미 들어온 건(관리자 승인·반려, 회원의 대기 신청 취소, 결제된 계좌 발급)은 그대로 진행된다.
- 바꿀 때마다 사유가 필요하고, 이전·새 값과 사유가 core.platform_config_history에 남는다.
- 끄기(차단)는 장애 때 빨리 해야 하므로 사유만 받는다. 다시 켜기(재개)는 돈이 다시 움직이는 일이라 재인증(OTP/비밀번호)이 필요하다.
- 웹은 GET /service-status를 화면 진입·탭 복귀·버튼 클릭 때만 읽는다 (주기 확인 없음). 이 응답만 메모리에 잠깐 담아 둔다.
"""

import math
import time

from fastapi import Request
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app import deps
from app.config import settings
from app.errors import AppError
from app.models import PlatformConfig, PlatformConfigHistory, User

SCOPE = "SERVICE_CONTROL"
KEY = "emergency"
DESCRIPTION = "긴급 점검 — 백오피스 운영 관리 > 긴급 점검 (구매·입금·출금 차단)"

# 기능 → (설정 키, 이름)
FEATURES: dict[str, tuple[str, str]] = {
    "purchase": ("purchase_enabled", "결제 진행하기(챌린지 구매)"),
    "deposit": ("deposit_enabled", "입금"),
    "withdraw": ("withdraw_enabled", "출금"),
}
SWITCH_KEYS = tuple(key for key, _ in FEATURES.values())

DEFAULT_MESSAGE_KO = "현재 긴급 점검 중으로 일시적으로 이용할 수 없습니다."
DEFAULT_MESSAGE_EN = "This service is temporarily unavailable due to emergency maintenance."
MESSAGE_MAX = 300
REASON_MAX = 500

DEFAULTS: dict = {
    "purchase_enabled": True,
    "deposit_enabled": True,
    "withdraw_enabled": True,
    "message_ko": DEFAULT_MESSAGE_KO,
    "message_en": DEFAULT_MESSAGE_EN,
}

FIELD_LABELS = {
    "purchase_enabled": "결제 진행하기",
    "deposit_enabled": "입금",
    "withdraw_enabled": "출금",
    "message_ko": "안내 문구(한국어)",
    "message_en": "안내 문구(영어)",
}

# 공개 상태 캐시: (만료 시각, 값)
_cache: tuple[float, dict] | None = None


def _merge(raw: object) -> dict:
    out = dict(DEFAULTS)
    if isinstance(raw, dict):
        for k in SWITCH_KEYS:
            if isinstance(raw.get(k), bool):
                out[k] = raw[k]
        for k in ("message_ko", "message_en"):
            text = str(raw.get(k) or "").strip()
            if text:
                out[k] = text
    return out


async def get_settings(session: AsyncSession) -> dict:
    raw = await session.scalar(
        select(PlatformConfig.value).where(PlatformConfig.scope == SCOPE, PlatformConfig.key == KEY)
    )
    return _merge(raw)


def _public(current: dict) -> dict:
    return {
        "purchase_enabled": current["purchase_enabled"],
        "deposit_enabled": current["deposit_enabled"],
        "withdraw_enabled": current["withdraw_enabled"],
        "message_ko": current["message_ko"],
        "message_en": current["message_en"],
    }


async def public_status(session: AsyncSession) -> dict:
    """회원 화면용 상태. service_status_cache_seconds 동안 메모리에 담아 둔다."""
    global _cache
    ttl = settings.service_status_cache_seconds
    now = time.monotonic()
    if ttl > 0 and _cache is not None and _cache[0] > now:
        return _cache[1]
    value = _public(await get_settings(session))
    if ttl > 0:
        _cache = (now + ttl, value)
    return value


def clear_cache() -> None:
    global _cache
    _cache = None


async def ensure_open(session: AsyncSession, feature: str) -> None:
    """기능이 꺼져 있으면 503 service_paused. 매번 DB를 읽는다 (캐시 없음)."""
    key, _ = FEATURES[feature]
    current = await get_settings(session)
    if current[key]:
        return
    raise AppError(
        503,
        "service_paused",
        current["message_ko"],
        {"feature": feature, "message_ko": current["message_ko"], "message_en": current["message_en"]},
    )


def _validate(payload: dict) -> dict:
    out: dict = {}
    for k in SWITCH_KEYS:
        value = payload.get(k)
        if not isinstance(value, bool):
            raise AppError(422, "invalid_value", f"{FIELD_LABELS[k]} 값이 올바르지 않습니다.")
        out[k] = value
    for k in ("message_ko", "message_en"):
        text = str(payload.get(k) or "").strip()
        if len(text) > MESSAGE_MAX:
            raise AppError(422, "message_too_long", f"{FIELD_LABELS[k]}는 {MESSAGE_MAX}자 이하로 입력해 주세요.")
        out[k] = text or DEFAULTS[k]
    return out


def changes(old: dict, new: dict) -> list[dict]:
    """[{field, label, old, new}]"""
    return [
        {"field": k, "label": FIELD_LABELS[k], "old": old.get(k), "new": new.get(k)}
        for k in DEFAULTS
        if old.get(k) != new.get(k)
    ]


async def update_settings(session: AsyncSession, request: Request, admin: User, payload: dict, reason: str | None) -> dict:
    new = _validate(payload)
    reason = (reason or "").strip()
    if not reason:
        raise AppError(422, "reason_required", "변경 사유를 입력해 주세요.")
    if len(reason) > REASON_MAX:
        raise AppError(422, "reason_too_long", f"변경 사유는 {REASON_MAX}자 이하로 입력해 주세요.")
    # 동시에 두 관리자가 저장해도 이력의 이전 값이 맞도록 행을 잠근다
    old_raw = await session.scalar(
        select(PlatformConfig.value).where(PlatformConfig.scope == SCOPE, PlatformConfig.key == KEY).with_for_update()
    )
    old = _merge(old_raw)
    diff = changes(old, new)
    if not diff:
        raise AppError(422, "no_changes", "바뀐 항목이 없습니다.")
    # 다시 켜기(꺼짐 → 켜짐)만 재인증. 검사가 모두 끝난 뒤에 요구한다 (OTP를 넣은 뒤 입력 오류로 다시 하지 않도록).
    if any(not old[k] and new[k] for k in SWITCH_KEYS):
        deps.ensure_reauth(request, admin)
    await session.execute(
        pg_insert(PlatformConfig)
        .values(scope=SCOPE, key=KEY, value=new, description=DESCRIPTION)
        .on_conflict_do_update(index_elements=["scope", "key"], set_={"value": new, "updated_at": func.now()})
    )
    session.add(
        PlatformConfigHistory(
            scope=SCOPE, key=KEY, old_value=old if old_raw is not None else None, new_value=new,
            changed_by=admin.id, reason=reason,
        )
    )
    await session.commit()
    clear_cache()
    return await admin_view(session)


async def admin_view(session: AsyncSession) -> dict:
    row = (
        await session.execute(
            select(PlatformConfig.value, PlatformConfig.updated_at).where(
                PlatformConfig.scope == SCOPE, PlatformConfig.key == KEY
            )
        )
    ).first()
    current = _merge(row[0] if row else None)
    last = (
        await session.execute(
            select(PlatformConfigHistory, User.email)
            .outerjoin(User, User.id == PlatformConfigHistory.changed_by)
            .where(PlatformConfigHistory.scope == SCOPE, PlatformConfigHistory.key == KEY)
            .order_by(PlatformConfigHistory.created_at.desc(), PlatformConfigHistory.id.desc())
            .limit(1)
        )
    ).first()
    return {
        **current,
        "default_message_ko": DEFAULT_MESSAGE_KO,
        "default_message_en": DEFAULT_MESSAGE_EN,
        "updated_at": row[1] if row else None,
        "updated_by_email": last[1] if last else None,
        "last_reason": last[0].reason if last else None,
    }


async def history(session: AsyncSession, page: int, size: int) -> dict:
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
            "changes": changes(_merge(h.old_value), _merge(h.new_value)),
            "reason": h.reason,
            "admin_email": email,
            "changed_at": h.created_at,
        }
        for h, email in rows
    ]
    return {"items": items, "total": total, "page": page, "size": size, "pages": math.ceil(total / size) if size else 0}
