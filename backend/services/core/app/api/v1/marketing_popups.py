"""마케팅 팝업 API. 경로·요청 형식은 기존 서버와 같고, 게시 기간(start_at·end_at)과 언어(language)를 더했다.

관리자 (백오피스 '운영 관리 > 마케팅 팝업 관리')
  GET    /admin/marketing-popups              전체 목록 (노출 순서대로)
  POST   /admin/marketing-popups              등록 (multipart: title·image·landing_url·exposure_location·language·status·display_order·start_at·end_at)
  PATCH  /admin/marketing-popups/reorder      노출 순서 일괄 변경 [{id, display_order}]
  PUT    /admin/marketing-popups/{id}         수정 (JSON, 이미지는 못 바꿈)
  DELETE /admin/marketing-popups/{id}         삭제

공개 (웹, 로그인 없이)
  GET    /marketing-popups/active?location=BEFORE_LOGIN|AFTER_LOGIN&lang=en|ko
"""

from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, File, Form, Query, Request, Response, UploadFile
from pydantic import AwareDatetime, BaseModel, Field

from app.deps import RequirePerm, Session
from app.errors import AppError
from app.models import User
from app.permissions import P
from app.services import files
from app.services import marketing_popup as svc

admin_router = APIRouter(prefix="/admin/marketing-popups", tags=["admin-marketing-popup"])
public_router = APIRouter(prefix="/marketing-popups", tags=["marketing-popup"])

Location = Literal["BEFORE_LOGIN", "AFTER_LOGIN", "ALL"]
Language = Literal["ALL", "en", "ko"]
Status = Literal["PUBLISHED", "DRAFT"]


class MarketingPopupOut(BaseModel):
    id: int
    title: str
    image_url: str
    landing_url: str | None
    exposure_location: Location
    language: Language
    status: Status
    display_order: int
    start_at: datetime | None
    end_at: datetime | None
    display_state: Literal["DRAFT", "SCHEDULED", "ACTIVE", "EXPIRED"] = Field(
        description="DRAFT=비공개, SCHEDULED=게시 예정, ACTIVE=지금 웹에 보임, EXPIRED=게시 기간 지남"
    )
    created_at: datetime
    updated_at: datetime | None


class MarketingPopupUpdate(BaseModel):
    title: str | None = Field(None, max_length=100)
    landing_url: str | None = Field(None, max_length=500)
    exposure_location: Location | None = None
    language: Language | None = None
    status: Status | None = None
    display_order: int | None = None
    start_at: AwareDatetime | None = None
    end_at: AwareDatetime | None = None


class MarketingPopupReorder(BaseModel):
    id: int
    display_order: int


def _base(request: Request) -> str:
    return files.public_base_url(str(request.base_url))


def _parse_dt(value: str | None, field: str) -> datetime | None:
    value = (value or "").strip()
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        raise AppError(422, "invalid_period", f"{field} 형식이 올바르지 않습니다.") from None
    if dt.tzinfo is None:
        raise AppError(422, "invalid_period", "게시 기간은 시간대(예: +09:00)를 포함해야 합니다.")
    return dt


@admin_router.get("", response_model=list[MarketingPopupOut], summary="마케팅 팝업 목록")
async def list_popups(
    request: Request, admin: Annotated[User, RequirePerm(P.POPUP_VIEW)], session: Session
) -> list[dict]:
    base = _base(request)
    return [svc.to_out(p, base) for p in await svc.list_admin(session)]


@admin_router.post("", response_model=MarketingPopupOut, status_code=201, summary="마케팅 팝업 등록")
async def create_popup(
    request: Request,
    admin: Annotated[User, RequirePerm(P.POPUP_CREATE)],
    session: Session,
    title: Annotated[str, Form()],
    exposure_location: Annotated[Location, Form()],
    image: Annotated[UploadFile, File(description="JPG·PNG, 5MB까지 (권장 4:5)")],
    status: Annotated[Status, Form()] = "DRAFT",
    display_order: Annotated[int, Form()] = 0,
    landing_url: Annotated[str | None, Form()] = None,
    language: Annotated[Language, Form()] = "ALL",
    start_at: Annotated[str | None, Form(description="ISO 8601, 시간대 포함. 비우면 바로")] = None,
    end_at: Annotated[str | None, Form(description="ISO 8601, 시간대 포함. 비우면 끝 없음")] = None,
) -> dict:
    data = await image.read(files.MAX_IMAGE_BYTES + 1)
    popup = await svc.create(
        session,
        admin,
        title=title,
        image_name=image.filename or "popup",
        image_data=data,
        landing_url=landing_url,
        exposure_location=exposure_location,
        language=language,
        status=status,
        display_order=display_order,
        start_at=_parse_dt(start_at, "게시 시작 시각"),
        end_at=_parse_dt(end_at, "게시 종료 시각"),
    )
    out = svc.to_out(popup, _base(request))
    await session.commit()
    return out


@admin_router.patch("/reorder", summary="노출 순서 일괄 변경")
async def reorder_popups(
    payload: list[MarketingPopupReorder], admin: Annotated[User, RequirePerm(P.POPUP_UPDATE)], session: Session
) -> dict:
    await svc.reorder(session, admin, [(i.id, i.display_order) for i in payload])
    await session.commit()
    return {"message": "노출 순서가 변경되었습니다."}


@admin_router.put("/{popup_id}", response_model=MarketingPopupOut, summary="마케팅 팝업 수정")
async def update_popup(
    popup_id: int,
    body: MarketingPopupUpdate,
    request: Request,
    admin: Annotated[User, RequirePerm(P.POPUP_UPDATE)],
    session: Session,
) -> dict:
    """보낸 항목만 바꾼다. start_at·end_at에 null을 보내면 그 제한을 없앤다. 이미지는 바꿀 수 없다."""
    popup = await svc.update(session, admin, popup_id, body.model_dump(exclude_unset=True))
    out = svc.to_out(popup, _base(request))
    await session.commit()
    return out


@admin_router.delete("/{popup_id}", status_code=204, summary="마케팅 팝업 삭제")
async def delete_popup(
    popup_id: int, admin: Annotated[User, RequirePerm(P.POPUP_DELETE)], session: Session
) -> Response:
    await svc.delete(session, popup_id)
    await session.commit()
    return Response(status_code=204)


@public_router.get("/active", response_model=list[MarketingPopupOut], summary="지금 보여줄 팝업")
async def active_popups(
    request: Request,
    session: Session,
    location: Annotated[Location, Query(description="BEFORE_LOGIN(로그인 전) 또는 AFTER_LOGIN(로그인 후)")],
    lang: Annotated[Literal["en", "ko"], Query(description="사이트 언어")] = "en",
) -> list[dict]:
    """게시 중이고, 노출 위치·언어가 맞고(또는 ALL), 지금이 게시 기간 안인 팝업."""
    base = _base(request)
    return [svc.to_out(p, base) for p in await svc.list_active(session, location, lang)]
