"""제휴 프로그램(파트너) > 파트너(10power)·파트너(xnsoft) > 네트워크 및 조직도 관리 API.

{site} = 제휴사 코드(10power·xnsoft). 권한은 제휴사마다 따로 (partner_{site}_network.view·update).
범위 규칙은 app/services/partner_network_scope.py 참고.
"""

import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel

from app.deps import Session, require_partner_network_perm
from app.errors import AppError
from app.models import User
from app.services import partner_network_scope as svc
from app.services import pii, rbac

router = APIRouter(prefix="/admin/partner-network/{site}", tags=["admin-partner-network"])

ViewAdmin = Annotated[User, Depends(require_partner_network_perm(write=False))]
UpdateAdmin = Annotated[User, Depends(require_partner_network_perm(write=True))]


class RelocateBody(BaseModel):
    member_id: uuid.UUID
    new_parent_id: uuid.UUID
    reason: str | None = None


async def _show_pii(session, admin: User) -> bool:
    return pii.can_view(await rbac.load_grant(session, admin.id))


@router.get("/network", summary="제휴사 회원 조직도 (범위 밖 회원은 가림, 시작 회원 없으면 첫 최상위 IB)")
async def get_network(
    site: str, admin: ViewAdmin, session: Session, user_id: uuid.UUID | None = None, keyword: str | None = None
) -> dict:
    if user_id is not None:
        root = await svc.get_in_scope(session, site, user_id)
    elif keyword:
        root = await svc.find_member(session, site, keyword)
        if root is None:
            raise AppError(404, "user_not_found", "회원을 찾을 수 없습니다.")
    else:
        root = await svc.default_root(session, site)
        if root is None:
            return {"root": None, "total": 0, "active": 0, "truncated": False}
    return await svc.network(session, site, root, show_pii=await _show_pii(session, admin))


@router.get("/members", summary="재배치 검색: for=member 이동 대상(그 제휴사 회원 전체), for=upline 새 Upline(그 제휴사 IB만)")
async def search_members(
    site: str, admin: ViewAdmin, session: Session, keyword: str | None = None,
    purpose: Literal["member", "upline"] = Query(default="upline", alias="for"),
) -> dict:
    items = await svc.members(
        session, site, keyword, ib_only=purpose == "upline", show_pii=await _show_pii(session, admin)
    )
    return {"items": items}


@router.post("/relocate", summary="재배치 (이동 대상=그 제휴사 회원, 새 Upline=그 제휴사 IB, 사유 필수)")
async def relocate(site: str, body: RelocateBody, admin: UpdateAdmin, session: Session) -> dict:
    await svc.relocate(
        session, site, member_id=body.member_id, new_parent_id=body.new_parent_id, reason=body.reason, actor=admin
    )
    await session.commit()
    return {"ok": True}
