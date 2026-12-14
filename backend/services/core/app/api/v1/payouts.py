"""펀디드 수익 출금(Payout) — 회원 API.

    GET  /payouts/check-positions/{account_id}  열린 포지션 확인 (MT4 실시간). 있으면 400 active_positions_detected
    POST /payouts/calculate                     출금 예상 금액 (서버가 MT4 잔고로 수익 전액 계산)
    POST /payouts/request                       출금 신청 → 계좌 PENDING_PAYOUT·거래 잠금, 신청 REQUESTED
    GET  /payouts/mine                          내 출금 신청 내역
    GET  /accounts/funding-summary              웹 Funded 화면 상단 요약

관리자 (백오피스 '입출금 승인' 화면에서 Payout 유형으로 함께 보인다: GET /admin/wallets/requests/pending)
    POST /admin/payouts/{id}/approve   승인 {mode: FULL|EXCLUDE_NEWS, note} → Worker가 MT4 차감·지갑 적립 (REQUESTED·FAILED)
    POST /admin/payouts/{id}/reject    거절 {note} → 계좌 INACTIVE·잠금 유지 (REQUESTED·FAILED, MT4 차감 전)
    GET  /admin/payouts                재무/정산 > 펀디드 출금이력 (전체 신청, 상태·검색어·신청일 필터)
    GET  /admin/payouts/summary        상단 카드
    GET  /admin/payouts/{id}           상세 (금액 근거·MT4 차감·상태 이력·뉴스 거래 점검 요약)
    GET  /admin/payouts/{id}/news-check          뉴스 거래 점검 결과 (걸린 거래·불완전 이유·이전 결과)
    POST /admin/payouts/{id}/news-check/recheck  다시 점검 {reason} (일정·종목 매핑을 고친 뒤)
    GET  /admin/payouts/{id}/hedge-check                양방(헤지) 거래 점검 결과 (다른 펀디드 계좌와의 짝·연관 근거·이전 결과)
    POST /admin/payouts/{id}/hedge-check/recheck        다시 점검 {reason}
    POST /admin/payouts/{id}/hedge-check/request-info   소명 요청 {message} → 회원 메일 (답은 1:1 문의)
"""

import uuid
from typing import Annotated

from fastapi import APIRouter, Query
from pydantic import BaseModel, Field

from app.deps import CurrentUser, RequirePerm, Session
from app.errors import AppError
from app.models import User
from app.permissions import P
from app.schemas.payout import (
    AdminPayoutDetail,
    AdminPayoutPage,
    AdminPayoutSummary,
    FundingSummary,
    PayoutCalculateIn,
    PayoutCalculateOut,
    PayoutApproveIn,
    PayoutCheckOut,
    PayoutHedgeCheckDetail,
    PayoutHedgeInfoRequestIn,
    PayoutNewsCheckDetail,
    PayoutNewsRecheckIn,
    PayoutOut,
    PayoutPage,
    PayoutRequestIn,
)
from app.services import payout as svc
from app.services import payout_hedge_check as hedge_check
from app.services import payout_news_check as news_check

router = APIRouter(tags=["payouts"])


class PayoutRejectIn(BaseModel):
    note: str | None = None
    reason: str | None = None
    note_en: str | None = Field(default=None, max_length=500, description="거절 사유(영어). 비면 회원에게 한국어를 보여 준다")


@router.get("/payouts/check-positions/{account_id}", response_model=PayoutCheckOut, summary="열린 포지션 확인")
async def check_positions(account_id: uuid.UUID, user: CurrentUser, session: Session) -> dict:
    return await svc.check_positions(session, user, account_id)


@router.post("/payouts/calculate", response_model=PayoutCalculateOut, summary="출금 예상 금액")
async def calculate(body: PayoutCalculateIn, user: CurrentUser, session: Session) -> dict:
    return await svc.calculate(session, user, body.account_id)


@router.post("/payouts/request", response_model=PayoutOut, summary="수익 출금 신청")
async def request_payout(body: PayoutRequestIn, user: CurrentUser, session: Session) -> dict:
    req = await svc.request(session, user, body.account_id)
    return svc.payout_out(req, user)


@router.get("/payouts/mine", response_model=PayoutPage, summary="내 출금 신청 내역")
async def my_payouts(
    user: CurrentUser,
    session: Session,
    account_id: str | None = None,
    start_date: str | None = None,
    end_date: str | None = None,
    page: Annotated[int, Query(ge=1)] = 1,
    size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> dict:
    # 웹은 계좌를 고르기 전에 빈 값(account_id=)을 보낸다 → 전체
    try:
        account = uuid.UUID(account_id) if account_id else None
    except ValueError:
        raise AppError(422, "invalid_account_id", "계좌 번호 형식이 올바르지 않습니다.") from None
    return await svc.mine(
        session, user, account_id=account, start_date=start_date, end_date=end_date, page=page, size=size
    )


@router.get("/accounts/funding-summary", response_model=FundingSummary, summary="내 펀디드 계좌 요약")
async def funding_summary(user: CurrentUser, session: Session) -> dict:
    return await svc.funding_summary(session, user)


@router.post("/admin/payouts/{payout_id}/approve", response_model=PayoutOut, summary="펀디드 수익 출금 승인 (관리자)")
async def approve_payout(
    payout_id: int,
    admin: Annotated[User, RequirePerm(P.PAYOUT_APPROVE, reauth=True)],
    session: Session,
    body: PayoutApproveIn | None = None,
) -> dict:
    body = body or PayoutApproveIn()
    req = await svc.approve(session, admin, payout_id, body.mode, body.note)
    return svc.payout_out(req)


@router.post("/admin/payouts/{payout_id}/reject", response_model=PayoutOut, summary="펀디드 수익 출금 거절 (관리자)")
async def reject_payout(payout_id: int, body: PayoutRejectIn, admin: Annotated[User, RequirePerm(P.PAYOUT_APPROVE)], session: Session) -> dict:
    req = await svc.reject(session, admin, payout_id, body.note or body.reason, body.note_en)
    return svc.payout_out(req)


@router.get("/admin/payouts", response_model=AdminPayoutPage, summary="펀디드 출금이력 (관리자)")
async def admin_payouts(
    admin: Annotated[User, RequirePerm(P.PAYOUT_VIEW)],
    session: Session,
    keyword: Annotated[str | None, Query(description="회원 이름·이메일·UID, MT4 번호, 신청 번호")] = None,
    status: Annotated[
        str | None, Query(description="REQUESTED | APPROVED | EXECUTED | REJECTED | FAILED | PENDING(=REQUESTED+FAILED)")
    ] = None,
    start_date: Annotated[str | None, Query(description="신청일 YYYY-MM-DD (한국 시간)")] = None,
    end_date: str | None = None,
    hedge: Annotated[
        str | None, Query(description="지금 양방(헤지) 점검 결과: HITS(짝 있음) | WAITING | CLEAN")
    ] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> dict:
    return await svc.admin_list(
        session, keyword=keyword, status=status, start_date=start_date, end_date=end_date, page=page, size=size,
        hedge=hedge,
    )


@router.get("/admin/payouts/summary", response_model=AdminPayoutSummary, summary="펀디드 출금이력 요약 (관리자)")
async def admin_payouts_summary(
    admin: Annotated[User, RequirePerm(P.PAYOUT_VIEW)],
    session: Session,
    keyword: str | None = None,
    start_date: str | None = None,
    end_date: str | None = None,
    hedge: Annotated[str | None, Query(description="지금 양방(헤지) 점검 결과: HITS | WAITING | CLEAN")] = None,
) -> dict:
    return await svc.admin_summary(session, keyword=keyword, start_date=start_date, end_date=end_date, hedge=hedge)


@router.get(
    "/admin/payouts/{payout_id}/news-check", response_model=PayoutNewsCheckDetail, summary="뉴스 거래 점검 결과 (관리자)"
)
async def admin_payout_news_check(
    payout_id: int, admin: Annotated[User, RequirePerm(P.PAYOUT_VIEW)], session: Session
) -> dict:
    return await news_check.detail(session, payout_id)


@router.post(
    "/admin/payouts/{payout_id}/news-check/recheck", response_model=PayoutNewsCheckDetail,
    summary="뉴스 거래 다시 점검 (관리자, 일정·종목 매핑을 고친 뒤)",
)
async def admin_payout_news_recheck(
    payout_id: int, body: PayoutNewsRecheckIn, admin: Annotated[User, RequirePerm(P.PAYOUT_APPROVE)], session: Session
) -> dict:
    return await news_check.recheck(session, admin, payout_id, body.reason)


@router.get(
    "/admin/payouts/{payout_id}/hedge-check", response_model=PayoutHedgeCheckDetail,
    summary="양방(헤지) 거래 점검 결과 (관리자)",
)
async def admin_payout_hedge_check(
    payout_id: int, admin: Annotated[User, RequirePerm(P.PAYOUT_VIEW)], session: Session
) -> dict:
    return await hedge_check.detail(session, payout_id)


@router.post(
    "/admin/payouts/{payout_id}/hedge-check/recheck", response_model=PayoutHedgeCheckDetail,
    summary="양방(헤지) 거래 다시 점검 (관리자)",
)
async def admin_payout_hedge_recheck(
    payout_id: int, body: PayoutNewsRecheckIn, admin: Annotated[User, RequirePerm(P.PAYOUT_APPROVE)], session: Session
) -> dict:
    return await hedge_check.recheck(session, admin, payout_id, body.reason)


@router.post(
    "/admin/payouts/{payout_id}/hedge-check/request-info", response_model=PayoutHedgeCheckDetail,
    summary="양방(헤지) 거래 소명 요청 메일 (관리자)",
)
async def admin_payout_hedge_request_info(
    payout_id: int, body: PayoutHedgeInfoRequestIn,
    admin: Annotated[User, RequirePerm(P.PAYOUT_APPROVE)], session: Session,
) -> dict:
    return await hedge_check.request_info(session, admin, payout_id, body.message)


@router.get("/admin/payouts/{payout_id}", response_model=AdminPayoutDetail, summary="펀디드 출금 상세 (관리자)")
async def admin_payout_detail(payout_id: int, admin: Annotated[User, RequirePerm(P.PAYOUT_VIEW)], session: Session) -> dict:
    return await svc.admin_detail(session, payout_id)
