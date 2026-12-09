"""백오피스 '운영 관리 > 입출금 반려 사유 관리' (2026-12-09 사용자 요청).

입출금 상세 팝업의 '반려 사유 선택' 목록. 예전에는 백오피스 코드(constants/status.ts)에 한국어로만 박혀 있었다.
저장 위치는 core.platform_config WALLET_REJECT.reasons (JSON 하나).
    {"items": [{"id", "ko", "en", "applies_to": ALL|DEPOSIT|WITHDRAWAL, "enabled"}]}   목록 순서 = 화면 순서
값이 없으면 DEFAULT_ITEMS(기존 코드의 5개)를 쓴다.

- '직접 입력'은 목록에 넣지 않는다. 백오피스 팝업이 항상 맨 끝에 붙인다.
- 반려할 때 백오피스가 고른 사유의 한국어·영어를 함께 보내고, Core가 신청 행에 그대로 적는다
  (deposit_requests.reject_reason/_en, withdrawal_requests·payout_requests.rejected_reason/_en).
  그래서 나중에 목록을 고치거나 지워도 지난 반려 사유는 바뀌지 않는다.
- 회원에게는 회원 언어로 보여 준다: 메일은 core.users.locale, 웹 거래 내역은 화면 언어. 영어가 비면 한국어.
- 바꿀 때마다 사유가 필요하고, 이전·새 값과 사유가 core.platform_config_history에 남는다.
"""

import math
import secrets

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.errors import AppError
from app.models import PlatformConfig, PlatformConfigHistory, User

SCOPE = "WALLET_REJECT"
KEY = "reasons"
DESCRIPTION = "입출금 반려 사유 목록 — 백오피스 운영 관리 > 입출금 반려 사유 관리"

APPLIES_TO = {"ALL": "입금·출금", "DEPOSIT": "입금만", "WITHDRAWAL": "출금만"}
CUSTOM_LABEL = "직접 입력"  # 팝업이 맨 끝에 붙이는 항목. 같은 이름은 등록할 수 없다.
TEXT_MAX = 200
ITEMS_MAX = 30
REASON_MAX = 500

DEFAULT_ITEMS: list[dict] = [
    {"id": "txid_mismatch", "ko": "TXID 불일치", "en": "TXID mismatch", "applies_to": "ALL", "enabled": True},
    {"id": "amount_mismatch", "ko": "입금 금액 불일치", "en": "Deposit amount mismatch", "applies_to": "ALL", "enabled": True},
    {"id": "wallet_address", "ko": "지갑 주소 오류", "en": "Invalid wallet address", "applies_to": "ALL", "enabled": True},
    {"id": "unsupported_network", "ko": "지원하지 않는 네트워크", "en": "Unsupported network", "applies_to": "ALL", "enabled": True},
    {"id": "kyc_not_verified", "ko": "KYC 미인증", "en": "KYC not verified", "applies_to": "ALL", "enabled": True},
]


def _clean(item: object) -> dict | None:
    if not isinstance(item, dict):
        return None
    ko = str(item.get("ko") or "").strip()
    if not ko:
        return None
    applies_to = item.get("applies_to") if item.get("applies_to") in APPLIES_TO else "ALL"
    return {
        "id": str(item.get("id") or "").strip() or ko,
        "ko": ko,
        "en": str(item.get("en") or "").strip(),
        "applies_to": applies_to,
        "enabled": item.get("enabled") is not False,
    }


def _merge(raw: object) -> list[dict]:
    if not isinstance(raw, dict) or not isinstance(raw.get("items"), list):
        return [dict(i) for i in DEFAULT_ITEMS]
    return [c for c in (_clean(i) for i in raw["items"]) if c is not None]


async def get_items(session: AsyncSession) -> list[dict]:
    raw = await session.scalar(select(PlatformConfig.value).where(PlatformConfig.scope == SCOPE, PlatformConfig.key == KEY))
    return _merge(raw)


async def options_for(session: AsyncSession, direction: str | None) -> list[dict]:
    """반려 팝업에 보일 사유. direction IN=입금, OUT=출금(펀디드 수익 출금 포함), 없으면 모두."""
    items = [i for i in await get_items(session) if i["enabled"]]
    if direction == "IN":
        return [i for i in items if i["applies_to"] in ("ALL", "DEPOSIT")]
    if direction == "OUT":
        return [i for i in items if i["applies_to"] in ("ALL", "WITHDRAWAL")]
    return items


def _validate(items: object) -> list[dict]:
    if not isinstance(items, list):
        raise AppError(422, "invalid_value", "사유 목록이 올바르지 않습니다.")
    if len(items) > ITEMS_MAX:
        raise AppError(422, "too_many_reasons", f"반려 사유는 {ITEMS_MAX}개까지 등록할 수 있습니다.")
    out: list[dict] = []
    seen_ko: set[str] = set()
    seen_id: set[str] = set()
    for n, raw in enumerate(items, start=1):
        if not isinstance(raw, dict):
            raise AppError(422, "invalid_value", f"{n}번째 사유가 올바르지 않습니다.")
        ko = str(raw.get("ko") or "").strip()
        en = str(raw.get("en") or "").strip()
        if not ko or not en:
            raise AppError(422, "reason_text_required", f"{n}번째 사유의 한국어와 영어를 모두 입력해 주세요.")
        if len(ko) > TEXT_MAX or len(en) > TEXT_MAX:
            raise AppError(422, "reason_text_too_long", f"사유는 {TEXT_MAX}자 이하로 입력해 주세요 ({n}번째).")
        if ko == CUSTOM_LABEL:
            raise AppError(422, "reserved_reason", f"'{CUSTOM_LABEL}'은 팝업에 항상 붙는 항목이라 등록할 수 없습니다.")
        if ko in seen_ko:
            raise AppError(422, "duplicate_reason", f"같은 사유가 두 번 있습니다: {ko}")
        applies_to = raw.get("applies_to") or "ALL"
        if applies_to not in APPLIES_TO:
            raise AppError(422, "invalid_value", f"{n}번째 사유의 적용 대상이 올바르지 않습니다.")
        enabled = raw.get("enabled", True)
        if not isinstance(enabled, bool):
            raise AppError(422, "invalid_value", f"{n}번째 사유의 사용 여부가 올바르지 않습니다.")
        rid = str(raw.get("id") or "").strip()[:40]
        if not rid or rid in seen_id:
            rid = secrets.token_hex(4)
        seen_ko.add(ko)
        seen_id.add(rid)
        out.append({"id": rid, "ko": ko, "en": en, "applies_to": applies_to, "enabled": enabled})
    return out


def changes(old: list[dict], new: list[dict]) -> list[str]:
    """이력 화면용 한 줄 설명들."""
    old_by = {i["id"]: i for i in old}
    new_by = {i["id"]: i for i in new}
    lines: list[str] = []
    for i in new:
        before = old_by.get(i["id"])
        if before is None:
            lines.append(f"추가: {i['ko']} / {i['en']}")
            continue
        if before["ko"] != i["ko"]:
            lines.append(f"한국어 수정: {before['ko']} → {i['ko']}")
        if before["en"] != i["en"]:
            lines.append(f"영어 수정({i['ko']}): {before['en'] or '-'} → {i['en']}")
        if before["applies_to"] != i["applies_to"]:
            lines.append(f"적용 대상({i['ko']}): {APPLIES_TO[before['applies_to']]} → {APPLIES_TO[i['applies_to']]}")
        if before["enabled"] != i["enabled"]:
            lines.append(f"{'사용' if i['enabled'] else '사용 안 함'}: {i['ko']}")
    for i in old:
        if i["id"] not in new_by:
            lines.append(f"삭제: {i['ko']}")
    kept_old = [i["id"] for i in old if i["id"] in new_by]
    kept_new = [i["id"] for i in new if i["id"] in old_by]
    if kept_old != kept_new:
        lines.append("순서 변경")
    return lines


async def update_items(session: AsyncSession, admin: User, items: object, reason: str | None) -> dict:
    new = _validate(items)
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
    if old == new:
        raise AppError(422, "no_changes", "바뀐 항목이 없습니다.")
    value = {"items": new}
    await session.execute(
        pg_insert(PlatformConfig)
        .values(scope=SCOPE, key=KEY, value=value, description=DESCRIPTION)
        .on_conflict_do_update(index_elements=["scope", "key"], set_={"value": value, "updated_at": func.now()})
    )
    session.add(
        PlatformConfigHistory(
            scope=SCOPE, key=KEY, old_value={"items": old} if old_raw is None else old_raw, new_value=value,
            changed_by=admin.id, reason=reason,
        )
    )
    await session.commit()
    return await admin_view(session)


async def admin_view(session: AsyncSession) -> dict:
    row = (
        await session.execute(
            select(PlatformConfig.value, PlatformConfig.updated_at).where(PlatformConfig.scope == SCOPE, PlatformConfig.key == KEY)
        )
    ).first()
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
        "items": _merge(row[0] if row else None),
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


def clean_reason_pair(ko: str | None, en: str | None) -> tuple[str, str | None]:
    """반려 API가 받은 한국어·영어 사유. 영어는 비면 None (회원에게 한국어를 보여 준다)."""
    ko = (ko or "").strip()
    if not ko:
        raise AppError(422, "reason_required", "반려 사유를 입력해 주세요.")
    en = (en or "").strip() or None
    return ko[:500], (en[:500] if en else None)
