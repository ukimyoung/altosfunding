"""백오피스 관리자 권한 (RBAC). 1단계: 내 역할·권한 조회. 역할·관리자 관리 API는 2단계에서 더한다."""

from fastapi import APIRouter

from app.config import settings
from app.deps import AdminUser, Session
from app.services import rbac

router = APIRouter(prefix="/admin", tags=["admin-rbac"])


@router.get("/me/permissions", summary="내 관리자 역할과 권한 키 목록")
async def my_permissions(admin: AdminUser, session: Session) -> dict:
    """백오피스가 로그인 직후 받아 메뉴·버튼을 보이거나 숨긴다. 역할이 없는 관리자는 권한이 비어 있다.

    mode가 shadow이면 서버는 아직 권한으로 막지 않는다 (권한 밖 요청은 감사 로그에만 남김).
    """
    grant = await rbac.load_grant(session, admin.id)
    role = grant.role
    return {
        "role": (
            {"id": str(role.id), "code": role.code, "name": role.name, "is_system": role.is_system} if role else None
        ),
        "is_super": grant.is_super,
        "permissions": sorted(grant.permissions),
        "mode": settings.rbac_mode,
    }
