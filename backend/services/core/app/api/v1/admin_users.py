"""백오피스 회원 관리. 경로·요청·응답은 기존 서버와 같다."""

import math
import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Query, status
from sqlalchemy import delete

from app.api.v1.auth import Session
from app.deps import RequirePerm, Sender
from app.errors import AppError
from app.models import User
from app.models.rbac import AdminUserRole
from app.permissions import P
from app.schemas.auth import (
    AdminPasswordResetRequest,
    AdminProfileUpdateRequest,
    AdminSecurityUpdateRequest,
    AdminUserCreateRequest,
    AdminWithdrawRequest,
    BanRequest,
    SecurityHistoryPage,
    StatusHistoryOut,
    StatusHistoryPage,
    SuspendRequest,
    UserOut,
    UserPage,
    WithdrawCheckResponse,
)
from app.services import (
    account_withdrawal,
    admin_access,
    notify,
    pii,
    rbac,
    user_admin,
    user_security,
)

router = APIRouter(prefix="/admin/users", tags=["admin-users"])

Page = Annotated[int, Query(ge=1)]
Size = Annotated[int, Query(ge=1, le=100)]


async def _require_super(session, admin: User, grant: rbac.AdminGrant | None = None) -> None:
    grant = grant or await rbac.load_grant(session, admin.id)
    if not grant.is_super:
        raise AppError(403, "super_admin_required", "관리자 지정·해제와 관리자 비밀번호 재설정은 슈퍼관리자만 할 수 있습니다.")


def _pages(total: int, size: int) -> int:
    return math.ceil(total / size) if total else 0


async def _get_user(session, user_id: uuid.UUID, *, lock: bool = False) -> User:
    user = await session.get(User, user_id, with_for_update=lock)
    if user is None:
        raise AppError(404, "not_found", "user not found")
    return user


@router.get("/summary", summary="회원 목록 상단 요약 통계")
async def users_summary(admin: Annotated[User, RequirePerm(P.MEMBER_VIEW)], session: Session) -> dict:
    return await user_admin.summary(session)


@router.get("", response_model=UserPage, summary="회원 목록")
async def list_users(
    admin: Annotated[User, RequirePerm(P.MEMBER_VIEW)],
    session: Session,
    keyword: str | None = None,
    status: str | None = None,
    grade: str | None = None,
    kyc_status: str | None = None,
    is_active: bool | None = None,
    user_type: Literal["GENERAL", "PARTNER"] | None = None,
    page: Page = 1,
    size: Size = 20,
) -> UserPage:
    """keyword는 이메일, 회원 번호, 이름, 전화번호, 초대 코드에서 찾는다. 탈퇴 회원도 함께 보이고, status=WITHDRAWN이면 탈퇴 회원만 보인다.

    user_type: GENERAL=일반 회원(이메일·Google 가입), PARTNER=제휴 회원(제휴사 Member ID 계정, 활성화 전 포함).
    """
    items, total = await user_admin.list_users(
        session, keyword=keyword, status=status, grade=grade, kyc_status=kyc_status,
        is_active=is_active, user_type=user_type, page=page, size=size,
    )
    grant = await rbac.load_grant(session, admin.id)
    items = [pii.apply(grant, i) for i in items]
    return UserPage(items=items, total=total, page=page, size=size, pages=_pages(total, size))


@router.post("", response_model=UserOut, status_code=status.HTTP_200_OK, summary="회원 직접 생성")
async def create_user(body: AdminUserCreateRequest, admin: Annotated[User, RequirePerm(P.MEMBER_CREATE)], session: Session) -> UserOut:
    """관리자가 만든 회원은 이메일 인증을 마친 상태로 만들어진다.

    Role을 ADMIN으로 만드는 것은 슈퍼관리자만 할 수 있다 (RBAC 2단계). 역할은 '관리자 계정'에서 정한다.
    """
    if body.role == "ADMIN":
        await _require_super(session, admin)
    user = await user_admin.create_user(session, body.model_dump(), admin)
    await session.commit()
    return await user_admin.user_out(session, user, for_admin=True)


@router.get("/{user_id}", response_model=UserOut, summary="회원 상세")
async def get_user(user_id: uuid.UUID, admin: Annotated[User, RequirePerm(P.MEMBER_VIEW, read_audit=True)], session: Session) -> UserOut:
    out = await user_admin.user_out(session, await _get_user(session, user_id), for_admin=True)
    return pii.apply(await rbac.load_grant(session, admin.id), out)


@router.patch("/{user_id}/profile", response_model=UserOut, summary="회원 정보 수정")
async def update_user(
    user_id: uuid.UUID, body: AdminProfileUpdateRequest, admin: Annotated[User, RequirePerm(P.MEMBER_UPDATE)], session: Session, sender: Sender
) -> UserOut:
    user = await _get_user(session, user_id, lock=True)
    grant = await rbac.load_grant(session, admin.id)
    data = pii.strip_update(grant, body.model_dump(exclude_unset=True))
    # 나보다 권한이 큰 관리자 계정은 회원 수정으로도 바꿀 수 없다 (RBAC 2단계).
    await admin_access.ensure_covers(session, admin, grant, user)
    role_change = data.get("role") and data["role"] != user.role
    if role_change:
        # Role(관리자 지정·해제)은 슈퍼관리자만. 해제할 때는 역할도 지우고, 마지막 슈퍼관리자는 해제할 수 없다.
        await _require_super(session, admin, grant)
        if user.role == "ADMIN" and user.id != admin.id:
            await admin_access.ensure_not_last_super(session, await rbac.load_grant(session, user.id), user.id)
    kyc_before = user.kyc_status
    await user_admin.update_user(session, user, data, admin)
    if role_change and user.role == "USER":
        await session.execute(delete(AdminUserRole).where(AdminUserRole.user_id == user.id))
    await session.commit()
    await notify.kyc_changed(session, sender, user, kyc_before)
    return pii.apply(grant, await user_admin.user_out(session, user, for_admin=True))


@router.patch("/{user_id}/security", response_model=UserOut, summary="회원 보안 상태 변경 (KYC·이메일 인증·2FA 해제)")
async def update_user_security(
    user_id: uuid.UUID,
    body: AdminSecurityUpdateRequest,
    admin: Annotated[User, RequirePerm(P.MEMBER_EXECUTE, reauth=True)],
    session: Session,
    sender: Sender,
) -> UserOut:
    user = await _get_user(session, user_id, lock=True)
    grant = await rbac.load_grant(session, admin.id)
    await admin_access.ensure_covers(session, admin, grant, user)
    kyc_before = user.kyc_status
    await user_security.update_security(session, user, body.model_dump(exclude_unset=True), admin)
    await session.commit()
    await notify.kyc_changed(session, sender, user, kyc_before)
    return pii.apply(grant, await user_admin.user_out(session, user, for_admin=True))


@router.get("/{user_id}/security-history", response_model=SecurityHistoryPage, summary="회원 보안 상태 변경 이력")
async def user_security_history(
    user_id: uuid.UUID, admin: Annotated[User, RequirePerm(P.MEMBER_VIEW)], session: Session, page: Page = 1, size: Size = 20
) -> SecurityHistoryPage:
    await _get_user(session, user_id)
    items, total = await user_security.history(session, user_id, page, size)
    return SecurityHistoryPage(items=items, total=total, page=page, size=size, pages=_pages(total, size))


# 상태가 바뀌면 보내는 안내 메일
STATUS_TEMPLATES = {"INACTIVE": "user_suspended", "BANNED": "user_banned", "ACTIVE": "user_reactivated"}


async def _change(
    session, sender, user_id: uuid.UUID, to_status: str, reason: str | None, admin: User
) -> dict:
    user = await _get_user(session, user_id, lock=True)
    before = user.status
    await user_admin.change_status(session, user, to_status, reason, admin.id)
    await session.commit()
    if user.status != before:
        await notify.to_user(session, sender, user, STATUS_TEMPLATES[to_status], {"reason": reason or "-"})
    return {"ok": True, "user_id": str(user.id), "status": user.status}


@router.post("/{user_id}/suspend", summary="회원 비활성 (로그인 차단)")
async def suspend_user(
    user_id: uuid.UUID, body: SuspendRequest, admin: Annotated[User, RequirePerm(P.MEMBER_EXECUTE)], session: Session, sender: Sender
) -> dict:
    return await _change(session, sender, user_id, "INACTIVE", body.reason, admin)


@router.post("/{user_id}/ban", summary="회원 영구 정지")
async def ban_user(
    user_id: uuid.UUID, body: BanRequest, admin: Annotated[User, RequirePerm(P.MEMBER_EXECUTE)], session: Session, sender: Sender
) -> dict:
    """MT4 계좌 차단은 트레이딩 계좌 기능을 옮길 때 함께 연결한다."""
    if body.admin_note is not None:
        user = await _get_user(session, user_id, lock=True)
        user.admin_note = body.admin_note
    return await _change(session, sender, user_id, "BANNED", body.reason, admin)


@router.post("/{user_id}/activate", summary="회원 활성 복귀")
async def activate_user(user_id: uuid.UUID, admin: Annotated[User, RequirePerm(P.MEMBER_EXECUTE)], session: Session, sender: Sender) -> dict:
    return await _change(session, sender, user_id, "ACTIVE", "관리자 활성화", admin)


@router.get("/{user_id}/withdraw-check", response_model=WithdrawCheckResponse, summary="회원 탈퇴 조건 확인")
async def withdraw_check(
    user_id: uuid.UUID, admin: Annotated[User, RequirePerm(P.MEMBER_VIEW)], session: Session
) -> WithdrawCheckResponse:
    user = await _get_user(session, user_id)
    if user.status == "WITHDRAWN":
        raise AppError(409, "account_already_withdrawn", "Account is already withdrawn")
    return WithdrawCheckResponse(**await account_withdrawal.check(session, user))


@router.post("/{user_id}/withdraw", summary="회원 탈퇴 처리 (개인정보 익명화)")
async def withdraw_user(
    user_id: uuid.UUID,
    admin: Annotated[User, RequirePerm(P.MEMBER_EXECUTE)],
    session: Session,
    sender: Sender,
    body: AdminWithdrawRequest | None = None,
) -> dict:
    """회원 본인 탈퇴와 같은 조건을 확인한다 ($50 이하 잔액은 forfeit_balance=true로 포기 처리).

    force=true(강제 탈퇴)는 슈퍼관리자만, 사유 필수. 막는 조건을 무시하고 잔액은 그대로 둔다.
    """
    body = body or AdminWithdrawRequest()
    user = await _get_user(session, user_id, lock=True)
    if user.role == "ADMIN":
        raise AppError(400, "cannot_block_admin", "관리자 계정은 탈퇴 처리할 수 없습니다.")
    if user.status == "WITHDRAWN":
        raise AppError(409, "account_already_withdrawn", "Account is already withdrawn")
    reason = "관리자 탈퇴 처리"
    if body.force:
        force_reason = (body.reason or "").strip()
        if not force_reason:
            raise AppError(400, "reason_required", "강제 탈퇴 사유를 입력해 주세요.")
        grant = await rbac.load_grant(session, admin.id)
        if not grant.is_super:
            raise AppError(403, "super_admin_required", "강제 탈퇴는 슈퍼관리자만 할 수 있습니다.")
        reason = f"관리자 강제 탈퇴: {force_reason}"
    else:
        result = await account_withdrawal.check(session, user)
        account_withdrawal.ensure_allowed(result, forfeit_balance=body.forfeit_balance)
        if result["forfeit_required"]:
            await account_withdrawal.forfeit_balance(session, user, admin.id)
    name, locale = notify.user_name(user), user.locale
    email = await user_admin.withdraw(session, user, reason, admin.id)
    await session.commit()
    await notify.send(session, sender, email, "user_withdrawn", {"user_name": name}, locale=locale)
    return {"ok": True, "user_id": str(user.id), "status": user.status}


@router.post("/{user_id}/reset-password", summary="회원 비밀번호 강제 재설정")
async def reset_user_password(
    user_id: uuid.UUID, body: AdminPasswordResetRequest, admin: Annotated[User, RequirePerm(P.MEMBER_EXECUTE)], session: Session
) -> dict:
    """새 비밀번호로 바꾸고 그 회원의 모든 기기 로그인을 끊는다."""
    user = await _get_user(session, user_id, lock=True)
    if user.status == "WITHDRAWN":
        raise AppError(409, "account_already_withdrawn", "Account is already withdrawn")
    if user.role == "ADMIN":
        # 관리자 계정 비밀번호는 슈퍼관리자만 재설정한다 (계정 탈취·권한 상승 방지, RBAC 2단계).
        await _require_super(session, admin)
    await user_admin.set_password(session, user, body.new_password)
    await session.commit()
    return {"ok": True}


@router.get("/{user_id}/status-history", response_model=StatusHistoryPage, summary="회원 상태 변경 이력")
async def user_status_history(
    user_id: uuid.UUID, admin: Annotated[User, RequirePerm(P.MEMBER_VIEW)], session: Session, page: Page = 1, size: Size = 20
) -> StatusHistoryPage:
    await _get_user(session, user_id)
    rows, total = await user_admin.status_history(session, user_id, page, size)
    items = [
        StatusHistoryOut(
            id=r.id, user_id=str(r.user_id), from_status=r.from_status, to_status=r.to_status,
            reason=r.reason, changed_by=str(r.changed_by) if r.changed_by else None, created_at=r.created_at,
        )
        for r in rows
    ]
    return StatusHistoryPage(items=items, total=total, page=page, size=size, pages=_pages(total, size))
