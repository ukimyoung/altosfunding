"""관리자 제휴사 회원 API: 제휴사(10Power·xnsoft)에서 가져온 회원 목록과 가져오기 실행·이력.

- GET  /admin/partner-members            회원 목록 (사이트·상태·계정 연결·구독 필터, Member ID·이름·이메일 검색)
- GET  /admin/partner-members/summary    상단 요약 (전체·상태별·계정 연결·구독 활성)
- GET  /admin/partner-members/sync       가져오기 설정·진행 상태 (실행 중 회차, 마지막 성공, 다음 자동 실행)
- POST /admin/partner-members/sync       가져오기 실행 {mode: INCREMENTAL(지금 가져오기) | FULL(전체 다시 가져오기)}
- GET  /admin/partner-members/sync-runs  가져오기 이력
- GET  /admin/partner-members/sync-runs/{id}  회차 상세 (실패 항목 포함)
- POST /admin/partner-members/pre-register  회원사전가입 (고른 회원의 계정을 활성화 전 상태로 미리 만들고 제휴사 추천인 연결)
- POST /admin/partner-members/network-resync  추천인 연결 다시 맞추기 (계정이 있는 모든 제휴 회원)
- GET  /admin/partner-members/auto-preregister          자동 사전가입 스위치·남은 대상 수
- PUT  /admin/partner-members/auto-preregister          스위치 켜기·끄기 {enabled, reason}
- GET  /admin/partner-members/auto-preregister/history  스위치 변경 이력
"""

import math
import uuid
from datetime import date, datetime, timedelta, timezone
from typing import Annotated, Literal

from fastapi import APIRouter, Query
from pydantic import BaseModel, Field
from sqlalchemy import and_, func, or_, select

from app.config import settings
from app.deps import RequirePerm, Session
from app.permissions import P
from app.errors import AppError
from app.models import MemberRelation, PartnerMember, PartnerMemberSyncRun, User
from app.services import partner_auto_preregister, partner_network, partner_preregister, partner_sync

router = APIRouter(prefix="/admin/partner-members", tags=["admin-partner-members"])

KST = timezone(timedelta(hours=9))
Page = Annotated[int, Query(ge=1)]
Size = Annotated[int, Query(ge=1, le=100)]


def _today_kst() -> date:
    return datetime.now(KST).date()


def _pages(total: int, size: int) -> int:
    return math.ceil(total / size) if total else 0


class PartnerMemberOut(BaseModel):
    member_id: str
    site: str
    name: str
    email: str | None
    phone: str | None
    sponsor_member_id: str | None
    status: str
    joined_at: datetime
    membership_expires_on: date | None
    # 명세대로 expires_on으로 지금 판정 (만료일 당일까지 활성, KST)
    membership_active: bool
    # 제휴사가 준 membership_active 값 그대로 (core.partner_members.membership_active, 백오피스 '멤버십 상태')
    membership_active_partner: bool
    partner_updated_at: datetime
    last_synced_at: datetime
    # 연결된 Altos 계정 (활성화 전이면 null)
    user_id: uuid.UUID | None = None
    user_uid: str | None = None
    user_email: str | None = None
    user_status: str | None = None
    # 활성화 시각. 사전 가입만 하고 아직 활성화하지 않았으면 null (pre_registered_at만 있음)
    activated_at: datetime | None = None
    pre_registered_at: datetime | None = None
    # 자동 사전가입(Worker)으로 만든 계정이면 true, 운영자가 '회원사전가입' 버튼으로 만들었으면 false
    pre_registered_auto: bool = False
    # Altos 추천인(member_relations.sponsor_id)의 제휴사 Member ID. 추천인이 제휴 회원이 아니면 null
    linked_sponsor_member_id: str | None = None
    linked_sponsor_uid: str | None = None
    # 계정이 있고, Altos 추천인이 제휴사 추천인(sponsor_member_id)과 다르면 true ('다름' 표시)
    sponsor_mismatch: bool = False


class PartnerMemberPage(BaseModel):
    items: list[PartnerMemberOut]
    total: int
    page: int
    size: int
    pages: int


class SyncRunOut(BaseModel):
    id: int
    mode: str
    status: str
    requested_by: uuid.UUID | None
    requested_by_email: str | None = None
    since: datetime | None
    as_of: datetime | None
    pages: int
    fetched: int
    inserted: int
    updated: int
    unchanged: int
    failed: int
    deactivated: int
    reactivated: int
    error: str | None
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    # 자동 사전가입 결과 (null = 실행 안 함: 스위치 꺼짐·가져오기 실패)
    preregister_status: str | None = None
    preregister_created: int = 0
    preregister_skipped: int = 0
    preregister_failed: int = 0
    # 끝났을 때 남은 대상 수 (오류 회원 포함, 다음 회차에 다시 시도)
    preregister_remaining: int | None = None
    preregister_started_at: datetime | None = None
    preregister_finished_at: datetime | None = None


class SyncRunDetail(SyncRunOut):
    failures: list[dict]
    # 자동 사전가입에서 건너뛰거나 오류가 난 회원 [{member_id, reason}]
    preregister_failures: list[dict] = []


class SyncRunPage(BaseModel):
    items: list[SyncRunOut]
    total: int
    page: int
    size: int
    pages: int


class SyncStatus(BaseModel):
    configured: bool
    mock: bool
    interval_minutes: int
    running: SyncRunOut | None
    last_succeeded: SyncRunOut | None
    next_auto_at: datetime | None
    # 자동 사전가입 스위치
    auto_preregister_enabled: bool = False


class PreRegisterRequest(BaseModel):
    member_ids: list[str] = Field(min_length=1, max_length=partner_preregister.MAX_MEMBERS)


class PreRegisterSkip(BaseModel):
    member_id: str
    # already_exists(이미 계정 있음) | no_email(이메일 없음) | withdrawn(탈퇴한 계정 있음) | not_found
    reason: str


class PreRegisterNetwork(BaseModel):
    sponsors_linked: int
    sponsor_skipped: dict[str, int]


class PreRegisterResponse(BaseModel):
    created: list[str]
    created_inactive: list[str]
    skipped: list[PreRegisterSkip]
    # 추천인 연결 결과 (IB 등록은 하지 않는다)
    network: PreRegisterNetwork


class SyncRequest(BaseModel):
    mode: Literal["INCREMENTAL", "FULL"] = "INCREMENTAL"


def _sponsor_mismatch(p: PartnerMember, user: User | None, sponsor: User | None) -> bool:
    """계정이 있는데 Altos 추천인이 제휴사 추천인과 다르다 (한쪽만 있는 경우 포함)."""
    if user is None:
        return False
    expected = (p.sponsor_member_id or "").strip().lower() or None
    actual = (sponsor.partner_member_id or "").lower() if sponsor else None
    if sponsor is not None and not actual:
        return True  # 제휴 회원이 아닌 추천인
    return expected != actual


def _member_out(p: PartnerMember, user: User | None, sponsor: User | None = None) -> PartnerMemberOut:
    return PartnerMemberOut(
        member_id=p.member_id,
        site=p.site,
        name=p.name,
        email=p.email,
        phone=p.phone,
        sponsor_member_id=p.sponsor_member_id,
        status=p.status,
        joined_at=p.joined_at,
        membership_expires_on=p.membership_expires_on,
        membership_active=bool(p.membership_expires_on and p.membership_expires_on >= _today_kst()),
        membership_active_partner=p.membership_active,
        partner_updated_at=p.partner_updated_at,
        last_synced_at=p.last_synced_at,
        user_id=user.id if user else None,
        user_uid=user.uid if user else None,
        user_email=user.email if user else None,
        user_status=user.status if user else None,
        activated_at=user.activated_at if user else None,
        pre_registered_at=user.pre_registered_at if user else None,
        pre_registered_auto=partner_auto_preregister.is_auto(user),
        linked_sponsor_member_id=sponsor.partner_member_id if sponsor else None,
        linked_sponsor_uid=sponsor.uid if sponsor else None,
        sponsor_mismatch=_sponsor_mismatch(p, user, sponsor),
    )


def _run_out(run: PartnerMemberSyncRun, email: str | None = None, *, detail: bool = False) -> SyncRunOut:
    data = {c: getattr(run, c) for c in SyncRunOut.model_fields if c != "requested_by_email"}
    data["requested_by_email"] = email
    if detail:
        return SyncRunDetail(**data, failures=run.failures or [], preregister_failures=run.preregister_failures or [])
    return SyncRunOut(**data)


async def _sponsors(session, user_ids: list[uuid.UUID]) -> dict[uuid.UUID, User]:
    """회원별 Altos 추천인(member_relations.sponsor_id) 계정."""
    if not user_ids:
        return {}
    rows = await session.execute(
        select(MemberRelation.member_id, User)
        .join(User, User.id == MemberRelation.sponsor_id)
        .where(MemberRelation.member_id.in_(user_ids))
    )
    return dict(rows.all())


@router.get("", response_model=PartnerMemberPage, summary="제휴사 회원 목록")
async def list_partner_members(
    admin: Annotated[User, RequirePerm(P.PARTNER_MEMBER_VIEW)],
    session: Session,
    keyword: str | None = None,
    site: str | None = None,
    status: str | None = None,
    linked: bool | None = None,
    account: Literal["none", "pending", "activated"] | None = None,
    membership: Literal["active", "expired", "none"] | None = None,
    page: Page = 1,
    size: Size = 20,
) -> PartnerMemberPage:
    """keyword는 Member ID·이름·이메일·전화·추천인 ID에서 찾는다. linked=true면 Altos 계정이 있는 회원만."""
    conditions = []
    if keyword and keyword.strip():
        like = f"%{keyword.strip()}%"
        conditions.append(
            or_(
                PartnerMember.member_id.ilike(like),
                PartnerMember.name.ilike(like),
                PartnerMember.email.ilike(like),
                PartnerMember.phone.ilike(like),
                PartnerMember.sponsor_member_id.ilike(like),
            )
        )
    if site:
        conditions.append(PartnerMember.site == site)
    if status:
        conditions.append(PartnerMember.status == status)
    today = _today_kst()
    if membership == "active":
        conditions.append(PartnerMember.membership_expires_on >= today)
    elif membership == "expired":
        conditions.append(PartnerMember.membership_expires_on < today)
    elif membership == "none":
        conditions.append(PartnerMember.membership_expires_on.is_(None))
    if linked is True:
        conditions.append(User.id.is_not(None))
    elif linked is False:
        conditions.append(User.id.is_(None))
    # account: none=계정 없음, pending=사전 가입(활성화 전), activated=활성화 완료
    if account == "none":
        conditions.append(User.id.is_(None))
    elif account == "pending":
        conditions.append(and_(User.id.is_not(None), User.activated_at.is_(None)))
    elif account == "activated":
        conditions.append(User.activated_at.is_not(None))

    join = and_(User.partner_member_id == PartnerMember.member_id)
    total = (
        await session.scalar(
            select(func.count()).select_from(PartnerMember).outerjoin(User, join).where(*conditions)
        )
        or 0
    )
    rows = await session.execute(
        select(PartnerMember, User)
        .outerjoin(User, join)
        .where(*conditions)
        .order_by(PartnerMember.joined_at.desc(), PartnerMember.member_id)
        .offset((page - 1) * size)
        .limit(size)
    )
    result = rows.all()
    sponsors = await _sponsors(session, [u.id for _, u in result if u is not None])
    items = [_member_out(p, u, sponsors.get(u.id) if u else None) for p, u in result]
    return PartnerMemberPage(items=items, total=total, page=page, size=size, pages=_pages(total, size))


@router.get("/summary", summary="제휴사 회원 요약")
async def partner_members_summary(admin: Annotated[User, RequirePerm(P.PARTNER_MEMBER_VIEW)], session: Session) -> dict:
    today = _today_kst()
    row = (
        await session.execute(
            select(
                func.count(PartnerMember.member_id),
                func.count().filter(PartnerMember.status == "active"),
                func.count().filter(PartnerMember.status == "unconfirmed"),
                func.count().filter(PartnerMember.status == "suspended"),
                func.count().filter(PartnerMember.status == "deleted"),
                func.count(User.id),
                func.count().filter(PartnerMember.membership_expires_on >= today),
                func.count().filter(PartnerMember.email.is_(None)),
                func.count(User.id).filter(User.activated_at.is_(None)),
            )
            .select_from(PartnerMember)
            .outerjoin(User, User.partner_member_id == PartnerMember.member_id)
        )
    ).one()
    return {
        "total": row[0],
        "status": {"active": row[1], "unconfirmed": row[2], "suspended": row[3], "deleted": row[4]},
        "linked": row[5],
        "membership_active": row[6],
        "no_email": row[7],
        # linked 중 사전 가입만 하고 아직 활성화하지 않은 계정
        "pending": row[8],
    }


async def _emails(session, ids: set[uuid.UUID]) -> dict[uuid.UUID, str]:
    if not ids:
        return {}
    rows = await session.execute(select(User.id, User.email).where(User.id.in_(ids)))
    return dict(rows.all())


@router.get("/sync", response_model=SyncStatus, summary="가져오기 설정·진행 상태")
async def sync_status(admin: Annotated[User, RequirePerm(P.PARTNER_MEMBER_VIEW)], session: Session) -> SyncStatus:
    running = await partner_sync.active_run(session)
    last = await partner_sync.last_succeeded(session)
    interval = settings.partner_sync_interval_minutes
    next_auto_at = None
    if partner_sync.is_configured() and interval > 0:
        last_auto = await session.scalar(
            select(func.max(PartnerMemberSyncRun.created_at)).where(PartnerMemberSyncRun.requested_by.is_(None))
        )
        if last_auto is not None:
            next_auto_at = last_auto + timedelta(minutes=interval)
    emails = await _emails(session, {r.requested_by for r in (running, last) if r and r.requested_by})
    return SyncStatus(
        configured=partner_sync.is_configured(),
        mock=partner_sync.is_mock(),
        interval_minutes=interval,
        running=_run_out(running, emails.get(running.requested_by)) if running else None,
        last_succeeded=_run_out(last, emails.get(last.requested_by)) if last else None,
        next_auto_at=next_auto_at,
        auto_preregister_enabled=await partner_auto_preregister.is_enabled(session),
    )


@router.post("/sync", response_model=SyncRunOut, summary="가져오기 실행")
async def start_sync(body: SyncRequest, admin: Annotated[User, RequirePerm(P.PARTNER_MEMBER_EXECUTE)], session: Session) -> SyncRunOut:
    """INCREMENTAL = 지금 가져오기(바뀐 회원만), FULL = 전체 다시 가져오기. Worker가 곧 실행한다."""
    run = await partner_sync.start(session, body.mode, admin.id)
    await session.commit()
    await session.refresh(run)
    return _run_out(run, admin.email)


@router.get("/sync-runs", response_model=SyncRunPage, summary="가져오기 이력")
async def list_sync_runs(admin: Annotated[User, RequirePerm(P.PARTNER_MEMBER_VIEW)], session: Session, page: Page = 1, size: Size = 20) -> SyncRunPage:
    total = await session.scalar(select(func.count()).select_from(PartnerMemberSyncRun)) or 0
    runs = list(
        await session.scalars(
            select(PartnerMemberSyncRun)
            .order_by(PartnerMemberSyncRun.created_at.desc(), PartnerMemberSyncRun.id.desc())
            .offset((page - 1) * size)
            .limit(size)
        )
    )
    emails = await _emails(session, {r.requested_by for r in runs if r.requested_by})
    items = [_run_out(r, emails.get(r.requested_by)) for r in runs]
    return SyncRunPage(items=items, total=total, page=page, size=size, pages=_pages(total, size))


@router.get("/sync-runs/{run_id}", response_model=SyncRunDetail, summary="가져오기 회차 상세")
async def get_sync_run(run_id: int, admin: Annotated[User, RequirePerm(P.PARTNER_MEMBER_VIEW)], session: Session) -> SyncRunOut:
    run = await session.get(PartnerMemberSyncRun, run_id)
    if run is None:
        raise AppError(404, "not_found", "sync run not found")
    emails = await _emails(session, {run.requested_by} if run.requested_by else set())
    return _run_out(run, emails.get(run.requested_by), detail=True)


@router.post("/pre-register", response_model=PreRegisterResponse, summary="회원사전가입")
async def pre_register(body: PreRegisterRequest, admin: Annotated[User, RequirePerm(P.PARTNER_MEMBER_CREATE)], session: Session) -> PreRegisterResponse:
    """고른 제휴 회원의 Altos 계정을 미리 만든다 (비밀번호 없음, 활성화 전).

    이미 계정이 있거나 이메일이 없거나 탈퇴한 계정이 있는 회원은 건너뛴다.
    제휴사 status=deleted 회원은 만들고 비활성(INACTIVE)으로 둔다 (created_inactive).
    """
    result = await partner_preregister.pre_register(session, body.member_ids, admin.id)
    return PreRegisterResponse(
        created=result.created,
        created_inactive=result.created_inactive,
        skipped=[PreRegisterSkip(**s) for s in result.skipped],
        network=PreRegisterNetwork(**result.network.as_dict()),
    )


class NetworkResultOut(BaseModel):
    sponsors_linked: int
    # 연결하지 못한 사유별 건수: sponsor_not_found·sponsor_no_account·relation_cycle·already_set
    sponsor_skipped: dict[str, int]


@router.post("/network-resync", response_model=NetworkResultOut, summary="추천인 연결 다시 맞추기")
async def network_resync(admin: Annotated[User, RequirePerm(P.PARTNER_MEMBER_EXECUTE)], session: Session) -> NetworkResultOut:
    """계정이 있는 모든 제휴 회원의 제휴사 추천인을 연결한다. IB 등록은 하지 않는다.

    이미 추천인이 있는 회원은 바꾸지 않는다 (제휴사 추천인과 다르면 목록에 sponsor_mismatch로 보인다).
    """
    result = await partner_network.resync_all(session, admin.id)
    return NetworkResultOut(**result.as_dict())


# ── 자동 사전가입 스위치 ─────────────────────────────────────


class AutoPreRegisterOut(BaseModel):
    enabled: bool
    # 지금 자동 사전가입 대상인 회원 수 (계정 없음 + 이메일 있음 + 탈퇴 이력 없음 + deleted 아님)
    pending_count: int


class AutoPreRegisterUpdate(BaseModel):
    enabled: bool
    reason: str = Field(min_length=1, max_length=partner_auto_preregister.REASON_MAX)


class AutoPreRegisterHistoryItem(BaseModel):
    id: int
    old_enabled: bool | None
    new_enabled: bool
    reason: str | None
    admin_email: str | None
    changed_at: datetime


class AutoPreRegisterHistoryPage(BaseModel):
    items: list[AutoPreRegisterHistoryItem]
    total: int
    page: int
    size: int
    pages: int


async def _auto_out(session) -> AutoPreRegisterOut:
    current = await partner_auto_preregister.get_settings(session)
    return AutoPreRegisterOut(
        enabled=current["enabled"], pending_count=await partner_auto_preregister.count_candidates(session)
    )


@router.get("/auto-preregister", response_model=AutoPreRegisterOut, summary="자동 사전가입 설정")
async def get_auto_preregister(admin: Annotated[User, RequirePerm(P.PARTNER_MEMBER_VIEW)], session: Session) -> AutoPreRegisterOut:
    return await _auto_out(session)


@router.put("/auto-preregister", response_model=AutoPreRegisterOut, summary="자동 사전가입 켜기·끄기")
async def update_auto_preregister(
    body: AutoPreRegisterUpdate, admin: Annotated[User, RequirePerm(P.PARTNER_MEMBER_CREATE)], session: Session
) -> AutoPreRegisterOut:
    """켜면 다음 가져오기 성공 직후(최대 30분 뒤)부터 계정 없는 제휴 회원의 계정을 자동으로 만든다. 사유 필수."""
    await partner_auto_preregister.update_settings(session, admin, body.enabled, body.reason)
    return await _auto_out(session)


@router.get("/auto-preregister/history", response_model=AutoPreRegisterHistoryPage, summary="자동 사전가입 변경 이력")
async def auto_preregister_history(
    admin: Annotated[User, RequirePerm(P.PARTNER_MEMBER_VIEW)], session: Session, page: Page = 1, size: Size = 20
) -> AutoPreRegisterHistoryPage:
    items, total = await partner_auto_preregister.settings_history(session, page, size)
    return AutoPreRegisterHistoryPage(
        items=[AutoPreRegisterHistoryItem(**i) for i in items], total=total, page=page, size=size, pages=_pages(total, size)
    )
