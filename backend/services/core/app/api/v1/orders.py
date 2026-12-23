"""챌린지 티켓 구매(주문·결제)와 트레이딩 계좌 조회, 관리자 주문 목록·매출 현황.

사용자
    POST /challenges/{challenge_id}/join     결제(통합 지갑) + 계좌 발급 요청. 계좌는 Worker가 발급한다 (발급 중 → 완료)
    GET  /challenges/orders/me               내 구매 내역
    GET  /challenges/orders/daily-limit      오늘(한국 시간) 챌린지 구매 한도·남은 수량
    GET  /challenges/orders/{order_id}       내 주문 상세 (계좌 발급 상태)
    GET  /accounts                           내 트레이딩 계좌 목록
    GET  /accounts/challenge-summary         내 챌린지 계좌 요약
    GET  /accounts/{account_id}              내 계좌 상세
    GET  /accounts/{account_id}/trades       내 계좌 거래내역 (Worker가 MT4에서 수집한 청산 거래)
    GET  /accounts/{account_id}/evaluation   내 챌린지 계좌 최종 판정 (대회 종료 후, 없으면 null)
    POST /demo/accounts                      데모 계좌 만들기 (Worker가 MT4 계좌 발급)
관리자
    GET  /admin/challenges/orders            전체구매/결제이력
    GET  /admin/challenges/orders/summary    요약 카드
    GET  /admin/challenges/orders/{order_id} 주문 상세 (계좌별 발급 상태·오류)
    GET  /admin/reports/sales/challenge      매출 현황 (챌린지)
    GET  /admin/reports/sales/funded         매출 현황 (펀디드, 아직 빈 집계)
"""

import uuid
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Header, Query
from pydantic import BaseModel, Field

from app.config import settings
from app.deps import CurrentUser, RequirePerm, Session
from app.permissions import P
from app.models import User
from app.models import TradingAccount
from app.schemas.challenge import AccountFinalEvaluationOut
from app.schemas.trading import (
    AccountDetail,
    AccountPage,
    AccountTradePage,
    AdminOrderDetail,
    AdminOrderPage,
    AdminOrderSummary,
    ChallengeAccountSummary,
    ChallengeSalesReport,
    FundedSalesReport,
    JoinChallengeRequest,
    JoinChallengeResponse,
    OrderCancelIn,
    OrderCancelPreviewIn,
    OrderCancelResult,
    OrderOut,
    OrderPage,
    SalesPeriod,
)
from app.services import (
    challenge_evaluation,
    challenge_order,
    demo_account,
    mt4_ingest,
    order_cancel,
)
from app.services import trading_query as q
from app.services.challenge_order import TRADABLE_STATUSES
from app.services.wallet import as_float, get_wallet

router = APIRouter(tags=["challenge-orders"])
admin_router = APIRouter(tags=["admin-challenge-orders"])

Page = Annotated[int, Query(ge=1)]
Size = Annotated[int, Query(ge=1, le=100)]
TimeZone = Annotated[str | None, Header(alias="X-Timezone")]


# ── 사용자: 구매 ────────────────────────────────────────────


@router.post(
    "/challenges/{challenge_id}/join",
    response_model=JoinChallengeResponse,
    status_code=201,
    summary="챌린지 티켓 구매 (통합 지갑 결제)",
)
async def join_challenge(
    challenge_id: str, body: JoinChallengeRequest, user: CurrentUser, session: Session
) -> JoinChallengeResponse:
    """결제가 끝나면 바로 응답한다. 계좌는 '발급 중'(QUEUED)으로 만들어지고 Worker가 MT4 계좌를 발급한다.
    발급 결과는 GET /challenges/orders/{order_id} 로 확인한다. 끝내 발급하지 못한 계좌는 자동 환불된다."""
    order = await challenge_order.purchase(
        session, user, challenge_id, body.quantity, body.coupon_code, body.expected_total
    )
    out = await q.my_order(session, user, order.id)
    wallet = await get_wallet(session, user.id)
    # 구매 완료 메일은 결제 순간이 아니라 계좌 발급이 끝난 뒤 Worker가 보낸다 (challenge_order.ORDER_RESULT_MAIL_JOB).
    await session.commit()
    return JoinChallengeResponse(**out, total_asset=as_float(wallet.balance_usdt) or 0.0)


@router.get("/challenges/orders/me", response_model=OrderPage, summary="내 챌린지 구매 내역")
async def my_orders(
    user: CurrentUser,
    session: Session,
    status: str | None = None,
    search: str | None = None,
    start_date: Annotated[str | None, Query(description="YYYYMMDD 또는 YYYY-MM-DD (한국 시간)")] = None,
    end_date: str | None = None,
    page: Page = 1,
    size: Size = 20,
) -> OrderPage:
    items, total = await q.my_orders(
        session, user, status=status, search=search, start_date=start_date, end_date=end_date, page=page, size=size
    )
    return OrderPage(items=items, total=total, page=page, size=size, pages=q.pages(total, size))


class DailyPurchaseLimitOut(BaseModel):
    limit: int = Field(description="하루 최대 구매 수량")
    used: int = Field(description="오늘(한국 시간) 구매한 수량 (발급 실패 환불분 제외)")
    remaining: int = Field(description="오늘 더 살 수 있는 수량")
    resets_at: datetime = Field(description="한도가 다시 채워지는 시각 (다음 한국 시간 0시)")


@router.get(
    "/challenges/orders/daily-limit", response_model=DailyPurchaseLimitOut, summary="오늘 챌린지 구매 한도·남은 수량"
)
async def my_daily_limit(user: CurrentUser, session: Session) -> DailyPurchaseLimitOut:
    return DailyPurchaseLimitOut(**await challenge_order.daily_limit_status(session, user.id))


@router.get("/challenges/orders/{order_id}", response_model=OrderOut, summary="내 주문 상세 (계좌 발급 상태)")
async def my_order(order_id: str, user: CurrentUser, session: Session) -> OrderOut:
    return OrderOut(**await q.my_order(session, user, order_id))


# ── 사용자: 계좌 ────────────────────────────────────────────


@router.get("/accounts", response_model=AccountPage, summary="내 트레이딩 계좌 목록")
async def my_accounts(
    user: CurrentUser,
    session: Session,
    tier: str | None = None,
    status: str | None = None,
    timezone: TimeZone = None,
    type_code: str | None = None,
    product_type: Annotated[
        str | None, Query(description="계좌 유형: 상품명에서 'Challenge '를 뺀 이름 (Starter·Professional·Elite·Prime)")
    ] = None,
    mt4_login: Annotated[str | None, Query(description="MT4 번호 일부")] = None,
    start_date: Annotated[str | None, Query(description="YYYYMMDD 또는 YYYY-MM-DD, 계좌 시작일 기준 (X-Timezone)")] = None,
    end_date: Annotated[str | None, Query(description="YYYYMMDD 또는 YYYY-MM-DD, 계좌 시작일 기준 (X-Timezone)")] = None,
    page: Page = 1,
    size: Size = 20,
) -> AccountPage:
    items, total = await q.my_accounts(
        session, user, tier=tier, status=status, type_code=type_code, mt4_login=mt4_login, page=page, size=size,
        product_type=product_type, start_date=start_date, end_date=end_date, timezone=timezone,
    )
    return AccountPage(items=items, total=total, page=page, size=size, pages=q.pages(total, size))


@router.get("/accounts/challenge-summary", response_model=ChallengeAccountSummary, summary="내 챌린지 계좌 요약")
async def my_challenge_summary(user: CurrentUser, session: Session) -> ChallengeAccountSummary:
    return ChallengeAccountSummary(**await q.challenge_account_summary(session, user))


@router.get("/accounts/{account_id:uuid}", response_model=AccountDetail, summary="내 계좌 상세")
async def my_account(account_id: uuid.UUID, user: CurrentUser, session: Session) -> AccountDetail:
    return AccountDetail(**await q.my_account(session, user, account_id))


@router.get("/accounts/{account_id:uuid}/trades", response_model=AccountTradePage, summary="내 계좌 거래내역")
async def my_account_trades(
    account_id: uuid.UUID, user: CurrentUser, session: Session, page: Page = 1,
    size: Annotated[int, Query(ge=1, le=1000)] = 100,
    refresh: Annotated[bool, Query(description="거래 중인 챌린지 계좌면 MT4에서 새로 받은 뒤 돌려준다 (Details)")] = False,
) -> AccountTradePage:
    """청산된 매수·매도 거래, 청산 시각 최신순 (잔고 입출금·열린 포지션 제외).

    펀디드는 Worker가 1분마다 MT4에서 받아 온다. 챌린지는 거래일 마감·대회 종료 뒤에만 받으므로,
    refresh=true(웹 Details)면 거래 중인 챌린지 계좌의 거래 내역·잔고를 그 자리에서 받아 저장한다
    (MT4_REFRESH_MIN_SECONDS 안에 받았으면 저장된 값을 그대로 쓴다).
    """
    await q.my_account(session, user, account_id)  # 본인 계좌가 아니면 404
    if refresh:
        account = await session.get(TradingAccount, account_id)
        if account is not None and account.tier == "CHALLENGE" and account.status in TRADABLE_STATUSES:
            await mt4_ingest.refresh_account(session, account, datetime.now(UTC), settings.mt4_refresh_min_seconds)
    items, total = await mt4_ingest.closed_trades(session, account_id, page=page, size=size)
    return AccountTradePage(items=items, total=total, page=page, size=size, pages=q.pages(total, size))


@router.get(
    "/accounts/{account_id:uuid}/evaluation", response_model=AccountFinalEvaluationOut | None, summary="내 챌린지 계좌 최종 판정"
)
async def my_account_evaluation(account_id: uuid.UUID, user: CurrentUser, session: Session) -> AccountFinalEvaluationOut | None:
    """대회 기간이 끝난 뒤 내려진 판정만 돌려준다 (Worker 자동 판정 또는 관리자 확인). 기간 중이거나 판정 전이면 null."""
    await q.my_account(session, user, account_id)  # 본인 계좌가 아니면 404
    return await challenge_evaluation.final_out(session, account_id)


# ── 사용자: 데모 계좌 ───────────────────────────────────────


class DemoAccountCreateRequest(BaseModel):
    # 기존 웹은 DEMO_STD를 보낸다. Core 상품코드가 아니면 사용 중인 첫 데모 상품을 쓴다.
    product_id: str | None = Field(None, description="데모 상품코드 (비우면 사용 중인 첫 데모 상품)")
    capital: float = Field(gt=0, description="초기 가상 자본금 (GET /demo/options의 선택지)")
    leverage: int = Field(gt=0, description="레버리지 (GET /demo/options의 선택지)")


class DemoAccountOut(BaseModel):
    account_id: str
    mt4_login: int | None
    tier: str
    status: str
    # QUEUED: 발급 중 → DONE: 발급 완료(ACTIVE)
    provision_status: str
    capital: float
    leverage_override: int | None
    product_id: str


@router.post("/demo/accounts", response_model=DemoAccountOut, status_code=201, summary="데모 계좌 만들기")
async def create_demo_account(body: DemoAccountCreateRequest, user: CurrentUser, session: Session) -> DemoAccountOut:
    """바로 응답하고 MT4 계좌는 Worker가 만든다 (보통 수 초). 발급 상태는 GET /accounts?tier=DEMO 로 확인한다."""
    account = await demo_account.create(session, user, body.product_id, body.capital, body.leverage)
    return DemoAccountOut(
        account_id=str(account.id), mt4_login=account.mt4_login, tier=account.tier, status=account.status,
        provision_status=account.provision_status, capital=float(account.capital),
        leverage_override=account.leverage, product_id=account.product_id,
    )


# ── 관리자 ──────────────────────────────────────────────────


@admin_router.get("/admin/challenges/orders", response_model=AdminOrderPage, summary="전체구매/결제이력")
async def admin_orders(
    admin: Annotated[User, RequirePerm(P.ORDER_VIEW)],
    session: Session,
    keyword: Annotated[str | None, Query(description="회원 이메일·이름·회원번호, 상품명, 주문번호")] = None,
    status: Annotated[str | None, Query(description="PENDING(발급 중) | COMPLETED | REFUNDED")] = None,
    product_type: str | None = None,
    start_date: Annotated[str | None, Query(description="YYYYMMDD (한국 시간)")] = None,
    end_date: str | None = None,
    page: Page = 1,
    size: Size = 20,
) -> AdminOrderPage:
    items, total = await q.admin_orders(
        session, keyword=keyword, status=status, product_type=product_type, start_date=start_date,
        end_date=end_date, page=page, size=size,
    )
    return AdminOrderPage(items=items, total=total, page=page, size=size, pages=q.pages(total, size))


@admin_router.get("/admin/challenges/orders/summary", response_model=AdminOrderSummary, summary="구매 요약")
async def admin_order_summary(admin: Annotated[User, RequirePerm(P.ORDER_VIEW)], session: Session) -> AdminOrderSummary:
    """total_payment: 처리 끝난 주문의 결제 금액(환불 제외). total_refunds: 환불이 있는 주문 수."""
    return AdminOrderSummary(**await q.admin_order_summary(session))


@admin_router.get("/admin/challenges/orders/{order_id}", response_model=AdminOrderDetail, summary="주문 상세")
async def admin_order(order_id: str, admin: Annotated[User, RequirePerm(P.ORDER_VIEW)], session: Session) -> AdminOrderDetail:
    return AdminOrderDetail(**await q.admin_order(session, order_id))


@admin_router.post(
    "/admin/challenges/orders/{order_id}/cancel/preview", response_model=OrderCancelResult, summary="주문 취소 미리보기"
)
async def preview_order_cancel(
    order_id: str, body: OrderCancelPreviewIn, admin: Annotated[User, RequirePerm(P.ORDER_EXECUTE)], session: Session
) -> OrderCancelResult:
    """실제 취소와 같은 계산을 하고 되돌린다. 바뀌는 것은 없다."""
    return OrderCancelResult(**await order_cancel.preview(session, admin, order_id, body.account_ids))


@admin_router.post(
    "/admin/challenges/orders/{order_id}/cancel", response_model=OrderCancelResult, summary="대회 시작 전 주문 취소(환불)"
)
async def cancel_order(
    order_id: str, body: OrderCancelIn, admin: Annotated[User, RequirePerm(P.ORDER_EXECUTE, reauth=True)], session: Session
) -> OrderCancelResult:
    """고른 계좌를 취소하고 결제 금액을 회원 지갑으로 환불한다. 커미션·추천인 리워드도 회수한다. 재인증이 필요하다."""
    return OrderCancelResult(**await order_cancel.cancel(session, admin, order_id, body.account_ids, body.reason))


@admin_router.get("/admin/reports/sales/challenge", response_model=ChallengeSalesReport, summary="챌린지 매출 집계")
async def challenge_sales(
    admin: Annotated[User, RequirePerm(P.REVENUE_VIEW)],
    session: Session,
    timezone: TimeZone = None,
    period: SalesPeriod | None = None,
    start_date: Annotated[str | None, Query(description="YYYY-MM-DD (X-Timezone 기준, 기본 한국 시간)")] = None,
    end_date: str | None = None,
    keyword: Annotated[str | None, Query(description="회원 이름 또는 이메일")] = None,
) -> ChallengeSalesReport:
    return ChallengeSalesReport(
        **await q.challenge_sales(
            session, period=period, start_date=start_date, end_date=end_date, keyword=keyword, timezone=timezone
        )
    )


@admin_router.get("/admin/reports/sales/funded", response_model=FundedSalesReport, summary="펀디드 매출 집계")
async def funded_sales(
    admin: Annotated[User, RequirePerm(P.REVENUE_VIEW)],
    session: Session,
    timezone: TimeZone = None,
    period: SalesPeriod | None = None,
    start_date: str | None = None,
    end_date: str | None = None,
    keyword: str | None = None,
) -> FundedSalesReport:
    return FundedSalesReport(
        **await q.funded_sales(
            session, period=period, start_date=start_date, end_date=end_date, keyword=keyword, timezone=timezone
        )
    )
