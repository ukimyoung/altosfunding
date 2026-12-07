"""제휴 프로그램(파트너) > 파트너(10power)·파트너(xnsoft) > IB 파트너 관리 API.

{site} = 제휴사 코드(10power·xnsoft). 권한은 제휴사마다 따로 (partner_{site}_ib.view·create·update).
범위 규칙은 app/services/partner_ib_scope.py 참고.
"""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.api.v1.admin_affiliate import PartnerCreate, PartnerUpdate
from app.deps import Session, require_partner_ib_perm
from app.models import User
from app.services import partner_ib_scope as svc

router = APIRouter(prefix="/admin/partner-ib/{site}", tags=["admin-partner-ib"])

ViewAdmin = Annotated[User, Depends(require_partner_ib_perm("view"))]
CreateAdmin = Annotated[User, Depends(require_partner_ib_perm("create"))]
UpdateAdmin = Annotated[User, Depends(require_partner_ib_perm("update"))]


@router.get("/partners", summary="제휴사 IB 파트너 목록 (검색·상태·요약, 그 제휴사 회원만)")
async def list_partners(
    site: str,
    admin: ViewAdmin,
    session: Session,
    keyword: str | None = None,
    status: str | None = None,
    page: Annotated[int, Query(ge=1)] = 1,
    size: Annotated[int, Query(ge=1, le=200)] = 20,
) -> dict:
    return await svc.list_partners(session, site, keyword=keyword, status=status, page=page, size=size)


@router.get("/partners/candidates", summary="신규 IB 추가 검색 (그 제휴사 회원만, 탈퇴 제외)")
async def partner_candidates(site: str, admin: CreateAdmin, session: Session, keyword: str) -> dict:
    return {"items": await svc.candidates(session, site, keyword)}


@router.get("/partners/{user_id}", summary="제휴사 IB 파트너 상세 (변경 이력 포함)")
async def get_partner(site: str, user_id: uuid.UUID, admin: ViewAdmin, session: Session) -> dict:
    return await svc.partner_detail(session, site, user_id)


@router.post("/partners", summary="제휴사 IB 파트너 추가")
async def add_partner(site: str, body: PartnerCreate, admin: CreateAdmin, session: Session) -> dict:
    await svc.add_partner(session, site, user_id=body.user_id, level=body.level, status=body.status, actor=admin)
    await session.commit()
    return await svc.partner_detail(session, site, body.user_id)


@router.patch("/partners/{user_id}", summary="제휴사 IB 레벨·상태 변경 (영구정지는 되돌릴 수 없음)")
async def update_partner(site: str, user_id: uuid.UUID, body: PartnerUpdate, admin: UpdateAdmin, session: Session) -> dict:
    await svc.update_partner(
        session, site, user_id=user_id, level=body.level, status=body.status, reason=body.reason, actor=admin
    )
    await session.commit()
    return await svc.partner_detail(session, site, user_id)
