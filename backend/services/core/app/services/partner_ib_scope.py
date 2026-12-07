"""제휴 프로그램(파트너) > 파트너(10power)·파트너(xnsoft) > IB 파트너 관리 (2026-12-07 사용자 결정).

기존 '재무/정산 > 제휴 프로그램 > IB 파트너 관리'와 같은 기능을 제휴사 한 곳의 회원으로 좁힌다.
- 범위 = 그 제휴사의 제휴 회원 (partner_network_scope.in_scope). 탈퇴 회원은 목록·신규 추가 검색에서 뺀다.
- 목록·검색·상단 요약·상세·추가·수정·신규 추가 검색 모두 범위 안 회원만. 범위 밖이면 '찾을 수 없음'.
- 이메일 대신 제휴사 Member ID를 보여 주고(email은 null), 전화는 보내지 않는다.
- Upline·하위 IB에 범위 밖 회원이 있으면 '범위 밖 회원'으로 가린다. 하위 회원 수는 숫자 그대로.
- 검색: 이름·이메일·UID·Member ID.
"""

import uuid

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.errors import AppError
from app.models import IbProfile, MemberRelation, User
from app.services import affiliate
from app.services.affiliate import ACTIVE, BANNED, INACTIVE, _check_status, _like
from app.services.partner_network_scope import (
    MASKED_NAME,
    _member_id_expr,
    _sites,
    in_scope,
)

MASKED = {"user_id": None, "uid": None, "name": MASKED_NAME, "email": None, "partner_member_id": None, "masked": True}


def _keyword_filter(keyword: str):
    pattern = _like(keyword)
    return or_(
        User.uid.ilike(pattern),
        User.email.ilike(pattern),
        _member_id_expr().ilike(pattern),
        User.first_name.ilike(pattern),
        User.last_name.ilike(pattern),
        func.concat(User.first_name, " ", User.last_name).ilike(pattern),
    )


async def _scope_info(session: AsyncSession, ids: set[uuid.UUID]) -> tuple[dict, dict]:
    ids = {i for i in ids if i}
    if not ids:
        return {}, {}
    sites = await _sites(session, list(ids))
    member_ids = {
        uid: mid
        for uid, mid in (await session.execute(select(User.id, _member_id_expr()).where(User.id.in_(ids)))).all()
    }
    return sites, member_ids


def _brief(site: str, brief: dict | None, sites: dict, member_ids: dict) -> dict | None:
    """affiliate._user_brief 결과를 파트너 메뉴용으로: 이메일 → Member ID, 범위 밖이면 가림."""
    if brief is None:
        return None
    uid = uuid.UUID(brief["user_id"])
    if sites.get(uid) != site:
        return dict(MASKED)
    return {**brief, "email": None, "partner_member_id": member_ids.get(uid), "masked": False}


async def _scoped(session: AsyncSession, site: str, items: list[dict]) -> list[dict]:
    ids: set[uuid.UUID] = set()
    for item in items:
        ids.add(uuid.UUID(item["user_id"]))
        for b in [item.get("upline"), *item.get("downline_ibs", [])]:
            if b:
                ids.add(uuid.UUID(b["user_id"]))
    sites, member_ids = await _scope_info(session, ids)
    out = []
    for item in items:
        item = dict(item)
        item.pop("phone", None)
        uid = uuid.UUID(item["user_id"])
        item["email"] = None
        item["partner_member_id"] = member_ids.get(uid)
        item["masked"] = False
        if "upline" in item:
            item["upline"] = _brief(site, item["upline"], sites, member_ids)
        if "downline_ibs" in item:
            item["downline_ibs"] = [_brief(site, b, sites, member_ids) for b in item["downline_ibs"]]
        out.append(item)
    return out


async def _get_ib_in_scope(session: AsyncSession, site: str, user_id: uuid.UUID) -> None:
    found = await session.scalar(
        select(User.id).join(IbProfile, IbProfile.user_id == User.id).where(User.id == user_id, in_scope(site))
    )
    if found is None:
        raise AppError(404, "ib_not_found", "IB 파트너를 찾을 수 없습니다.")


async def list_partners(
    session: AsyncSession, site: str, *, keyword: str | None, status: str | None, page: int, size: int
) -> dict:
    conditions = [User.status != "WITHDRAWN", in_scope(site)]
    if status:
        conditions.append(IbProfile.status == _check_status(status))
    keyword = (keyword or "").strip()
    if keyword:
        # Upline으로도 찾는다 (범위 안 Upline만: 범위 밖 회원의 정보로 찾을 수 없게)
        upline = aliased(User)
        pattern = _like(keyword)
        upline_match = (
            select(MemberRelation.member_id)
            .join(upline, upline.id == MemberRelation.placement_parent_id)
            .where(
                in_scope(site, upline),
                or_(upline.uid.ilike(pattern), _member_id_expr(upline).ilike(pattern)),
            )
        )
        conditions.append(or_(_keyword_filter(keyword), User.id.in_(upline_match)))
    base = select(IbProfile, User).join(User, User.id == IbProfile.user_id).where(*conditions)
    total = await session.scalar(select(func.count()).select_from(base.subquery())) or 0
    rows = (
        await session.execute(
            base.order_by(IbProfile.created_at.desc(), IbProfile.user_id).offset((page - 1) * size).limit(size)
        )
    ).all()
    summary_rows = (
        await session.execute(
            select(IbProfile.status, func.count())
            .join(User, User.id == IbProfile.user_id)
            .where(User.status != "WITHDRAWN", in_scope(site))
            .group_by(IbProfile.status)
        )
    ).all()
    by_status = {s: n for s, n in summary_rows}
    items = await affiliate._partner_items(session, [tuple(r) for r in rows])
    return {
        "items": await _scoped(session, site, items),
        "total": total,
        "page": page,
        "size": size,
        "summary": {
            "total": sum(by_status.values()),
            "active": by_status.get(ACTIVE, 0),
            "inactive": by_status.get(INACTIVE, 0),
            "banned": by_status.get(BANNED, 0),
        },
    }


async def partner_detail(session: AsyncSession, site: str, user_id: uuid.UUID) -> dict:
    await _get_ib_in_scope(session, site, user_id)
    item = await affiliate.partner_detail(session, user_id)
    return (await _scoped(session, site, [item]))[0]


async def candidates(session: AsyncSession, site: str, keyword: str, limit: int = 20) -> list[dict]:
    """신규 IB 추가 검색: 그 제휴사 회원(탈퇴 제외)만. 현재 placement Upline도 같이 (범위 밖이면 가림)."""
    keyword = keyword.strip()
    if not keyword:
        return []
    rows = (
        await session.execute(
            select(User, MemberRelation.placement_parent_id, IbProfile.user_id)
            .outerjoin(MemberRelation, MemberRelation.member_id == User.id)
            .outerjoin(IbProfile, IbProfile.user_id == User.id)
            .where(User.status != "WITHDRAWN", in_scope(site), _keyword_filter(keyword))
            .order_by(User.created_at.desc())
            .limit(limit)
        )
    ).all()
    parent_ids = {p for _, p, _ in rows if p}
    parents = {u.id: u for u in await session.scalars(select(User).where(User.id.in_(parent_ids)))} if parent_ids else {}
    sites, member_ids = await _scope_info(session, {u.id for u, _, _ in rows} | parent_ids)
    return [
        {
            **_brief(site, affiliate._user_brief(user), sites, member_ids),
            "is_ib": ib is not None,
            "upline": _brief(site, affiliate._user_brief(parents.get(parent)), sites, member_ids),
        }
        for user, parent, ib in rows
    ]


async def add_partner(session: AsyncSession, site: str, *, user_id: uuid.UUID, level: int, status: str, actor: User) -> None:
    found = await session.scalar(
        select(User.id).where(User.id == user_id, in_scope(site), User.status != "WITHDRAWN")
    )
    if found is None:
        raise AppError(404, "user_not_found", "회원을 찾을 수 없습니다.")
    await affiliate.add_partner(session, user_id=user_id, level=level, status=status, actor=actor)


async def update_partner(
    session: AsyncSession, site: str, *, user_id: uuid.UUID, level: int | None, status: str | None,
    reason: str | None, actor: User,
) -> None:
    await _get_ib_in_scope(session, site, user_id)
    await affiliate.update_partner(session, user_id=user_id, level=level, status=status, reason=reason, actor=actor)
