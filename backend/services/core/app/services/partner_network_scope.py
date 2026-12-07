"""제휴 프로그램(파트너) > 파트너(10power)·파트너(xnsoft) > 네트워크 및 조직도 관리 (2026-12-07 사용자 결정).

제휴사 한 곳의 회원만 보고 재배치한다. 기존 '제휴 프로그램 > 네트워크 및 조직도 관리'(전체 회원)와 같은
placement 트리를 쓰되 범위를 서버에서 거른다.
- 범위 = 그 제휴사의 제휴 회원 (users.partner_member_id, 탈퇴 회원은 withdrawn_partner_member_id → partner_members.site).
  제휴 회원의 추천 코드로 가입한 일반 회원은 범위 밖이다.
- 트리 중간의 범위 밖 회원은 '범위 밖 회원'으로 가리고(이름·UID·이메일·커미션 없음), 그 아래 범위 안 회원은 계속 보인다.
- 조직도 시작 회원·검색·재배치 대상은 모두 범위 안이어야 한다. 범위 밖이면 '찾을 수 없음'(존재 여부를 알리지 않음).
- 재배치는 하위에 범위 밖 회원이 있어도 허용한다.
- 이동 대상은 IB가 아닌 일반 제휴 회원도 된다. 새 Upline은 IB만 (2026-12-07 사용자 결정, 파트너 메뉴만).
- 이메일은 회원 개인정보 권한(member_pii.view)이 없으면 가린다.
"""

import uuid

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.errors import AppError
from app.models import IbProfile, MemberRelation, PartnerMember, User
from app.services import affiliate, member_relations, pii
from app.services.affiliate import _SUBTREE, ACTIVE, MAX_TREE_NODES, _like, _name

MASKED_NAME = "범위 밖 회원"


def _member_id_expr(user=User):
    return func.coalesce(user.partner_member_id, user.withdrawn_partner_member_id)


def _site_expr(user=User):
    """회원의 제휴사 코드 (제휴 회원이 아니면 null)."""
    return (
        select(PartnerMember.site)
        .where(PartnerMember.member_id == _member_id_expr(user))
        .correlate(user)
        .scalar_subquery()
    )


def in_scope(site: str, user=User):
    return _site_expr(user) == site


async def _sites(session: AsyncSession, ids: list[uuid.UUID]) -> dict[uuid.UUID, str | None]:
    if not ids:
        return {}
    rows = await session.execute(select(User.id, _site_expr()).where(User.id.in_(ids)))
    return {uid: site for uid, site in rows.all()}


async def get_in_scope(session: AsyncSession, site: str, user_id: uuid.UUID) -> User:
    user = await session.scalar(select(User).where(User.id == user_id, in_scope(site)))
    if user is None:
        raise AppError(404, "user_not_found", "회원을 찾을 수 없습니다.")
    return user


async def find_member(session: AsyncSession, site: str, keyword: str) -> User | None:
    """이름·이메일·UID·Member ID로 범위 안 회원 1명 (IB 먼저)."""
    keyword = keyword.strip()
    if not keyword:
        return None
    try:
        return await session.scalar(select(User).where(User.id == uuid.UUID(keyword), in_scope(site)))
    except ValueError:
        pass
    exact = await session.scalar(
        select(User).where(
            in_scope(site),
            or_(
                User.uid == keyword,
                func.lower(User.email) == keyword.lower(),
                func.lower(_member_id_expr()) == keyword.lower(),
            ),
        ).limit(1)
    )
    if exact:
        return exact
    pattern = _like(keyword)
    return await session.scalar(
        select(User)
        .outerjoin(IbProfile, IbProfile.user_id == User.id)
        .where(
            in_scope(site),
            User.status != "WITHDRAWN",
            or_(
                User.uid.ilike(pattern),
                User.email.ilike(pattern),
                _member_id_expr().ilike(pattern),
                func.concat(User.first_name, " ", User.last_name).ilike(pattern),
            ),
        )
        .order_by(IbProfile.user_id.is_(None), User.created_at)
        .limit(1)
    )


async def default_root(session: AsyncSession, site: str) -> User | None:
    """처음 화면: 범위 안 IB 중 Upline이 없거나 Upline이 범위 밖인 첫 IB."""
    parent = aliased(User)
    return await session.scalar(
        select(User)
        .join(IbProfile, IbProfile.user_id == User.id)
        .join(MemberRelation, MemberRelation.member_id == User.id)
        .outerjoin(parent, parent.id == MemberRelation.placement_parent_id)
        .where(
            in_scope(site),
            or_(MemberRelation.placement_parent_id.is_(None), or_(_site_expr(parent).is_(None), _site_expr(parent) != site)),
        )
        .order_by(IbProfile.created_at, User.created_at)
        .limit(1)
    )


def _email(user: User, show_pii: bool) -> str | None:
    return user.email if show_pii else pii.mask_email(user.email)


def _brief(user: User, show_pii: bool) -> dict:
    return {
        "user_id": str(user.id),
        "uid": user.uid,
        "name": _name(user),
        "email": _email(user, show_pii),
        "partner_member_id": user.partner_member_id or user.withdrawn_partner_member_id,
    }


async def network(session: AsyncSession, site: str, root: User, *, show_pii: bool) -> dict:
    rows = (await session.execute(_SUBTREE, {"root": str(root.id), "limit": MAX_TREE_NODES + 1})).all()
    truncated = len(rows) > MAX_TREE_NODES
    rows = rows[:MAX_TREE_NODES]
    ids = [uuid.UUID(str(r.id)) for r in rows]
    users = {u.id: u for u in await session.scalars(select(User).where(User.id.in_(ids)))}
    sites = await _sites(session, ids)
    scoped = [i for i in ids if sites.get(i) == site]
    profiles = {p.user_id: p for p in await session.scalars(select(IbProfile).where(IbProfile.user_id.in_(scoped)))} if scoped else {}
    from app.services import ib_commission  # 순환 import 방지

    commissions = await ib_commission.totals_by_member(session, scoped)
    nodes: dict[uuid.UUID, dict] = {}
    for r in rows:
        uid = uuid.UUID(str(r.id))
        if sites.get(uid) == site:
            user, profile = users[uid], profiles.get(uid)
            node = {
                **_brief(user, show_pii),
                "masked": False,
                "depth": r.depth,
                "is_ib": profile is not None,
                "level": profile.level if profile else None,
                "ib_status": profile.status if profile else None,
                "member_status": user.status,
                "commission_total": float(commissions.get(uid, 0)),
                "children": [],
            }
        else:
            # 범위 밖 회원: 자리만 보여 주고 누구인지는 알리지 않는다
            node = {
                "user_id": None, "uid": None, "name": MASKED_NAME, "email": None, "partner_member_id": None,
                "masked": True, "depth": r.depth, "is_ib": False, "level": None, "ib_status": None,
                "member_status": None, "commission_total": 0.0, "children": [],
            }
        nodes[uid] = node
        if r.parent_id is not None:
            parent = nodes.get(uuid.UUID(str(r.parent_id)))
            if parent is not None:
                parent["children"].append(node)
    visible = [n for n in nodes.values() if not n["masked"]]
    return {
        "root": nodes[root.id],
        "total": len(visible),
        "active": sum(1 for n in visible if n["member_status"] == "ACTIVE" and n["ib_status"] in (None, ACTIVE)),
        "truncated": truncated,
    }


async def members(
    session: AsyncSession, site: str, keyword: str | None, *, ib_only: bool, show_pii: bool, limit: int = 50
) -> list[dict]:
    """재배치 검색: '새 Upline 선택'은 범위 안 IB만(ib_only), '이동 대상 멤버'는 범위 안 회원 전체(IB 먼저)."""
    stmt = (
        select(User, IbProfile)
        .outerjoin(IbProfile, IbProfile.user_id == User.id)
        .where(in_scope(site), User.status != "WITHDRAWN")
    )
    if ib_only:
        stmt = stmt.where(IbProfile.user_id.is_not(None))
    keyword = (keyword or "").strip()
    if keyword:
        pattern = _like(keyword)
        stmt = stmt.where(
            or_(
                User.uid.ilike(pattern),
                User.email.ilike(pattern),
                _member_id_expr().ilike(pattern),
                func.concat(User.first_name, " ", User.last_name).ilike(pattern),
            )
        )
    rows = (
        await session.execute(
            stmt.order_by(IbProfile.user_id.is_(None), IbProfile.created_at, User.created_at).limit(limit)
        )
    ).all()
    return [
        {
            **_brief(user, show_pii),
            "is_ib": profile is not None,
            "level": profile.level if profile else None,
            "status": profile.status if profile else None,
        }
        for user, profile in rows
    ]


async def relocate(
    session: AsyncSession, site: str, *, member_id: uuid.UUID, new_parent_id: uuid.UUID, reason: str | None, actor: User
) -> None:
    reason = (reason or "").strip()
    if not reason:
        raise AppError(422, "reason_required", "재배치 사유를 입력해 주세요.")
    await get_in_scope(session, site, member_id)  # 일반 회원도 옮길 수 있다
    await get_in_scope(session, site, new_parent_id)
    if not await affiliate.is_ib(session, new_parent_id):
        raise AppError(422, "relocate_parent_not_ib", "새 Upline은 IB 파트너여야 합니다.")
    await member_relations.set_placement_parent(session, member_id, new_parent_id, actor_id=actor.id, reason=reason)
