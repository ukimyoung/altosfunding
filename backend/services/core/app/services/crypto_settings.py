"""백오피스 '운영 관리 > 암호화폐 입출금 설정': 네트워크별 USDT 입금 주소와 출금 수수료 (2026-12-08 사용자 결정).

저장 위치는 core.platform_config PAYOUT.network_fees (웹 입금·출금 팝업이 읽는 목록).
항목: {name, desc, fee, is_active, deposit_address}

- 입금 주소는 네트워크별 형식을 검사한다 (wallet.validate_address와 같은 규칙).
- 입금 주소가 하나라도 추가·수정·삭제되면 사유가 필수이고 재인증(OTP/비밀번호)이 필요하다.
  수수료·설명만 바꾸면 재인증 없이 저장한다.
- 바뀐 것이 있으면 이전·새 목록과 사유를 core.platform_config_history에 남긴다.
- 네트워크 이름은 입금·출금 기록과 이어진 키라 화면에서는 바꾸지 않는다 (서버는 다른 이름 = 삭제 + 추가로 본다).
"""

import math

from fastapi import Request
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app import deps
from app.errors import AppError
from app.models import PlatformConfig, PlatformConfigHistory, User
from app.services.wallet import get_network_fees, normalize_network, validate_address

SCOPE = "PAYOUT"
KEY = "network_fees"
DESCRIPTION = "네트워크별 입금 주소와 출금 수수료"


def _clean(networks: list[dict]) -> list[dict]:
    rows: list[dict] = []
    seen: set[str] = set()
    for item in networks:
        name = str(item.get("name") or "").strip()
        if not name:
            raise AppError(422, "invalid_network", "네트워크 이름을 입력해 주세요.")
        key = normalize_network(name)
        if key in seen:
            raise AppError(422, "duplicate_network", f"네트워크 이름이 중복되었습니다: {name}")
        seen.add(key)
        fee = float(item.get("fee") or 0)
        if fee < 0 or round(fee, 2) != fee:
            raise AppError(422, "invalid_network", f"{name} 수수료는 0 이상, 소수점 둘째 자리까지 입력할 수 있습니다.")
        address = str(item.get("deposit_address") or "").strip() or None
        if address:
            try:
                address = validate_address(name, address)
            except AppError as exc:
                raise AppError(
                    422, "invalid_deposit_address", f"{name} 네트워크 입금 주소 형식이 올바르지 않습니다.", {"network": name}
                ) from exc
        rows.append(
            {
                "name": name,
                "desc": str(item.get("desc") or "").strip(),
                "fee": fee,
                "is_active": bool(item.get("is_active", True)),
                "deposit_address": address,
            }
        )
    return rows


def diff(old: list[dict] | None, new: list[dict]) -> list[dict]:
    """두 목록의 차이: [{network, field, old, new}]. field = ADDED|REMOVED|DEPOSIT_ADDRESS|FEE|DESC|ACTIVE"""
    old_map = {normalize_network(str(n.get("name") or "")): n for n in (old or []) if isinstance(n, dict)}
    new_map = {normalize_network(str(n.get("name") or "")): n for n in new if isinstance(n, dict)}
    changes: list[dict] = []
    for key, n in new_map.items():
        name = str(n.get("name") or "")
        o = old_map.get(key)
        if o is None:
            changes.append({"network": name, "field": "ADDED", "old": None, "new": None})
            if n.get("deposit_address"):
                changes.append({"network": name, "field": "DEPOSIT_ADDRESS", "old": None, "new": n["deposit_address"]})
            continue
        if (o.get("deposit_address") or None) != (n.get("deposit_address") or None):
            changes.append(
                {"network": name, "field": "DEPOSIT_ADDRESS", "old": o.get("deposit_address") or None,
                 "new": n.get("deposit_address") or None}
            )
        if float(o.get("fee") or 0) != float(n.get("fee") or 0):
            changes.append({"network": name, "field": "FEE", "old": float(o.get("fee") or 0), "new": float(n.get("fee") or 0)})
        if str(o.get("desc") or "") != str(n.get("desc") or ""):
            changes.append({"network": name, "field": "DESC", "old": str(o.get("desc") or ""), "new": str(n.get("desc") or "")})
        if bool(o.get("is_active", True)) != bool(n.get("is_active", True)):
            changes.append(
                {"network": name, "field": "ACTIVE", "old": bool(o.get("is_active", True)), "new": bool(n.get("is_active", True))}
            )
    for key, o in old_map.items():
        if key not in new_map:
            name = str(o.get("name") or "")
            changes.append({"network": name, "field": "REMOVED", "old": None, "new": None})
            if o.get("deposit_address"):
                changes.append({"network": name, "field": "DEPOSIT_ADDRESS", "old": o["deposit_address"], "new": None})
    return changes


async def save_networks(
    session: AsyncSession, request: Request, admin: User, networks: list[dict], reason: str | None
) -> list[dict]:
    rows = _clean(networks)
    old = await get_network_fees(session)
    changes = diff(old, rows)
    if not changes:
        return old
    reason = (reason or "").strip() or None
    address_changed = any(c["field"] == "DEPOSIT_ADDRESS" for c in changes)
    if address_changed:
        if not reason:
            raise AppError(422, "reason_required", "입금 주소를 바꿀 때는 변경 사유를 입력해 주세요.")
        # 검사가 모두 끝난 뒤에 재인증을 요구한다 (OTP를 넣은 뒤 형식 오류로 다시 하지 않도록).
        deps.ensure_reauth(request, admin)
    await session.execute(
        pg_insert(PlatformConfig)
        .values(scope=SCOPE, key=KEY, value=rows, description=DESCRIPTION)
        .on_conflict_do_update(index_elements=["scope", "key"], set_={"value": rows})
    )
    session.add(
        PlatformConfigHistory(scope=SCOPE, key=KEY, old_value=old, new_value=rows, changed_by=admin.id, reason=reason)
    )
    await session.commit()
    return await get_network_fees(session)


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
            "changes": diff(h.old_value if isinstance(h.old_value, list) else [], h.new_value if isinstance(h.new_value, list) else []),
            "reason": h.reason,
            "admin_email": email,
            "changed_at": h.created_at,
        }
        for h, email in rows
    ]
    return {"items": items, "total": total, "page": page, "size": size, "pages": math.ceil(total / size) if size else 0}


async def current_deposit_addresses(session: AsyncSession) -> dict[str, str]:
    """정규화한 네트워크 이름 → 지금 입금 주소 (입금 상세에서 '이전 주소' 표시용)"""
    return {
        normalize_network(n["name"]): n["deposit_address"]
        for n in await get_network_fees(session)
        if n.get("deposit_address")
    }
