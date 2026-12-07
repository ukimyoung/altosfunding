"""백오피스 '운영 관리 > 암호화폐 입출금 설정' API (2026-12-08).

    GET /admin/crypto-settings/networks          네트워크별 입금 주소·출금 수수료 (사용 중지 포함)
    PUT /admin/crypto-settings/networks          일괄 저장. 입금 주소가 바뀌면 사유 필수 + 재인증(X-Reauth-Token)
    GET /admin/crypto-settings/networks/history  변경 이력 (네트워크·항목별 이전 → 새 값, 사유)

회원 화면은 기존 GET /payouts/config/networks가 deposit_address를 같이 내려 준다.
"""

from typing import Annotated

from fastapi import APIRouter, Query, Request

from app.deps import RequirePerm, Session
from app.models import User
from app.permissions import P
from app.schemas.wallet import CryptoNetworksHistoryPage, CryptoNetworksUpdate, NetworkItem
from app.services import crypto_settings as svc
from app.services.wallet import get_network_fees

router = APIRouter(tags=["admin-crypto-settings"])

Page = Annotated[int, Query(ge=1)]
Size = Annotated[int, Query(ge=1, le=100)]


@router.get("/admin/crypto-settings/networks", response_model=list[NetworkItem], summary="네트워크별 입금 주소·출금 수수료")
async def get_networks(admin: Annotated[User, RequirePerm(P.CRYPTO_SETTING_VIEW)], session: Session) -> list[dict]:
    return await get_network_fees(session)


@router.put("/admin/crypto-settings/networks", response_model=list[NetworkItem], summary="네트워크별 입금 주소·출금 수수료 저장")
async def put_networks(
    body: CryptoNetworksUpdate,
    request: Request,
    admin: Annotated[User, RequirePerm(P.CRYPTO_SETTING_UPDATE)],
    session: Session,
) -> list[dict]:
    return await svc.save_networks(session, request, admin, [n.model_dump() for n in body.networks], body.reason)


@router.get(
    "/admin/crypto-settings/networks/history", response_model=CryptoNetworksHistoryPage, summary="입금 주소·출금 수수료 변경 이력"
)
async def get_history(
    admin: Annotated[User, RequirePerm(P.CRYPTO_SETTING_VIEW)], session: Session, page: Page = 1, size: Size = 20
) -> dict:
    return await svc.history(session, page, size)
