"""할인 쿠폰.

사용자
    POST   /coupons/validate                 결제 창 할인코드 확인 (할인액·결제 금액 미리 계산, 저장 안 함)
관리자 (백오피스 '운영 관리 > 마케팅 관리 > 쿠폰 관리')
    GET    /admin/coupons                    목록 (쿠폰 코드·쿠폰명·파트너 검색, 상태 필터)
    GET    /admin/coupons/stats              상단 요약 카드
    POST   /admin/coupons                    발행 (회사 발행 또는 담당 파트너 발행)
    GET    /admin/coupons/{id}               상세 (누적 금액 포함)
    PATCH  /admin/coupons/{id}               수정 (보낸 값만, 쿠폰 코드는 못 바꿈)
    DELETE /admin/coupons/{id}               삭제 (사용 이력이 없을 때만)
    GET    /admin/coupons/{id}/usages        사용 내역
    GET    /admin/users/{user_id}/partner-stats  회원 상세 '파트너 실적'
"""

import uuid
from datetime import date, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Query, Response
from pydantic import BaseModel, Field

from app.deps import CurrentUser, RequirePerm, Session
from app.errors import AppError
from app.models import User
from app.permissions import P
from app.services import coupon as svc

router = APIRouter(prefix="/coupons", tags=["coupons"])
admin_router = APIRouter(prefix="/admin", tags=["admin-coupons"])

Page = Annotated[int, Query(ge=1)]
Size = Annotated[int, Query(ge=1, le=100)]
Issuer = Literal["COMPANY", "PARTNER"]
CouponStatus = Literal["ACTIVE", "INACTIVE", "EXPIRED", "EXHAUSTED"]


class CouponValidateRequest(BaseModel):
    coupon_code: str = Field(min_length=1, max_length=30)
    challenge_id: str
    quantity: int = Field(1, ge=1, le=10)


class CouponValidateOut(BaseModel):
    valid: bool
    coupon_code: str
    discount_rate: float
    unit_price: float
    quantity: int
    total_price: float
    discount_amount: float
    final_amount: float


class CouponCreate(BaseModel):
    code: str = Field(max_length=30, description="영문·숫자·-·_ 3~30자. 대문자로 저장")
    name: str = Field(max_length=100)
    issuer_type: Issuer
    partner_id: uuid.UUID | None = Field(None, description="담당 파트너 회원 ID (PARTNER일 때 필수, COMPANY면 무시)")
    commission_rate: float | None = Field(None, description="담당 파트너 커미션율 0.05 = 5% (PARTNER일 때 필수)")
    discount_rate: float = Field(description="할인율 0.1 = 10%")
    applicable_tiers: list[str] = Field(default_factory=list, description="STARTER·PROFESSIONAL·ELITE·PRIME, 비우면 전체")
    max_uses: int = Field(ge=1, le=1_000_000)
    valid_from: date = Field(description="사용 시작일 (한국 날짜)")
    valid_until: date = Field(description="사용 종료일 (한국 날짜, 그날 23:59:59까지)")
    is_active: bool = True
    note: str | None = Field(None, max_length=500)


class CouponUpdate(BaseModel):
    name: str | None = Field(None, max_length=100)
    issuer_type: Issuer | None = None
    partner_id: uuid.UUID | None = None
    commission_rate: float | None = None
    discount_rate: float | None = None
    applicable_tiers: list[str] | None = None
    max_uses: int | None = Field(None, ge=1, le=1_000_000)
    valid_from: date | None = None
    valid_until: date | None = None
    is_active: bool | None = None
    note: str | None = Field(None, max_length=500)


class CouponOut(BaseModel):
    id: int
    code: str
    name: str
    issuer_type: Issuer
    partner_id: str | None
    partner_email: str | None
    partner_name: str | None
    discount_rate: float
    commission_rate: float
    applicable_tiers: list[str]
    max_uses: int
    used_count: int
    per_user_limit: int
    valid_from: date
    valid_until: date
    is_active: bool
    note: str | None
    status: CouponStatus
    created_at: datetime
    updated_at: datetime


class CouponSummary(BaseModel):
    history_count: int = Field(description="사용 내역 전체 건수 (환불 포함)")
    refunded_count: int
    # 아래 금액은 환불분을 뺀 값
    total_final_amount: float
    total_discount_amount: float
    total_commission_amount: float


class CouponDetailOut(CouponOut):
    summary: CouponSummary


class CouponPage(BaseModel):
    items: list[CouponOut]
    total: int
    page: int
    size: int
    pages: int


class CouponStatsOut(BaseModel):
    total_coupons: int
    active_coupons: int
    total_usage_count: int
    total_discount_amount: float


class CouponUsageOut(BaseModel):
    id: int
    user_id: str
    user_email: str
    user_name: str
    order_id: str
    product_name: str
    quantity: int
    original_amount: float
    discount_rate: float
    discount_amount: float
    final_amount: float
    commission_amount: float
    clawed_back_amount: float
    refunded_amount: float
    status: Literal["USED", "PARTIAL_REFUND", "REFUNDED"]
    used_at: datetime


class CouponUsagePage(BaseModel):
    coupon_id: int
    coupon_code: str
    items: list[CouponUsageOut]
    total: int
    page: int
    size: int
    pages: int


@router.post("/validate", response_model=CouponValidateOut, summary="할인코드 확인")
async def validate_coupon(body: CouponValidateRequest, user: CurrentUser, session: Session) -> dict:
    return await svc.preview(session, user, body.challenge_id, body.quantity, body.coupon_code)


@admin_router.get("/coupons", response_model=CouponPage, summary="쿠폰 목록")
async def list_coupons(
    admin: Annotated[User, RequirePerm(P.COUPON_VIEW)],
    session: Session,
    keyword: Annotated[str | None, Query(description="쿠폰 코드, 쿠폰명, 담당 파트너 이름·이메일")] = None,
    status: CouponStatus | None = None,
    partner_id: uuid.UUID | None = None,
    page: Page = 1,
    size: Size = 20,
) -> dict:
    return await svc.list_coupons(session, keyword=keyword, status=status, partner_id=partner_id, page=page, size=size)


@admin_router.get("/coupons/stats", response_model=CouponStatsOut, summary="쿠폰 요약")
async def coupon_stats(admin: Annotated[User, RequirePerm(P.COUPON_VIEW)], session: Session) -> dict:
    return await svc.stats(session)


@admin_router.post("/coupons", response_model=CouponOut, status_code=201, summary="쿠폰 발행")
async def create_coupon(body: CouponCreate, admin: Annotated[User, RequirePerm(P.COUPON_CREATE)], session: Session) -> dict:
    coupon = await svc.create(session, admin, body.code, body.model_dump(exclude={"code"}))
    out = await svc.out(session, coupon)
    await session.commit()
    return out


@admin_router.get("/coupons/{coupon_id}", response_model=CouponDetailOut, summary="쿠폰 상세")
async def get_coupon(coupon_id: int, admin: Annotated[User, RequirePerm(P.COUPON_VIEW)], session: Session) -> dict:
    return await svc.detail(session, coupon_id)


@admin_router.patch("/coupons/{coupon_id}", response_model=CouponOut, summary="쿠폰 수정")
async def update_coupon(
    coupon_id: int, body: CouponUpdate, admin: Annotated[User, RequirePerm(P.COUPON_UPDATE)], session: Session
) -> dict:
    data = body.model_dump(exclude_unset=True)
    if not data:
        raise AppError(422, "empty_update", "수정할 값이 없습니다.")
    coupon = await svc.update(session, admin, coupon_id, data)
    await session.refresh(coupon)
    out = await svc.out(session, coupon)
    await session.commit()
    return out


@admin_router.delete("/coupons/{coupon_id}", status_code=204, summary="쿠폰 삭제 (사용 이력이 없을 때만)")
async def delete_coupon(coupon_id: int, admin: Annotated[User, RequirePerm(P.COUPON_DELETE)], session: Session) -> Response:
    await svc.delete(session, coupon_id)
    await session.commit()
    return Response(status_code=204)


@admin_router.get("/coupons/{coupon_id}/usages", response_model=CouponUsagePage, summary="쿠폰 사용 내역")
async def coupon_usages(
    coupon_id: int,
    admin: Annotated[User, RequirePerm(P.COUPON_VIEW)],
    session: Session,
    keyword: Annotated[str | None, Query(description="사용자 이름·이메일, 주문번호")] = None,
    status: Literal["USED", "REFUNDED"] | None = None,
    page: Page = 1,
    size: Size = 10,
) -> dict:
    return await svc.usages(session, coupon_id, keyword=keyword, status=status, page=page, size=size)


@admin_router.get("/users/{user_id}/partner-stats", summary="회원 상세 파트너 실적 (담당 쿠폰별)")
async def partner_stats(
    user_id: uuid.UUID, admin: Annotated[User, RequirePerm(P.MEMBER_VIEW)], session: Session, page: Page = 1, size: Size = 20
) -> dict:
    if await session.get(User, user_id) is None:
        raise AppError(404, "not_found", "user not found")
    return await svc.partner_stats(session, user_id, page, size)
