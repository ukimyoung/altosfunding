"""관리자 규정 위반 이력 API (백오피스 트레이더 관리 > 규정 위반 이력, 챌린지 계좌 / 펀디드 계좌 탭).

GET /admin/violation-history               위반 목록 (tier 필수, 한 줄 = 위반 1건, 감지 시각 최신순)
GET /admin/violation-history/summary       두 탭의 요약 카드 숫자 (선택 기간)
GET /admin/violation-history/{event_id}    상세 (룰셋 값·그날 결산·Consistency 날짜별·최종 판정·계좌 타임라인·상태 이력)

출처와 구분은 app.services.violation_history 참고. 날짜는 감지 시각의 KST 날짜(양 끝 포함).
회원 개인정보 권한(member_pii.view)이 없으면 이메일을 가린다. 조회 전용 (위반 해제 없음, 2026-12-10 사용자 결정).
"""

from datetime import date, datetime
from typing import Annotated

from fastapi import APIRouter, Query
from pydantic import BaseModel, Field

from app.deps import RequirePerm, Session
from app.models import User
from app.permissions import P
from app.services import pii, rbac
from app.services import violation_history as svc
from app.services.trading_query import pages

router = APIRouter(tags=["admin-violations"])

Page = Annotated[int, Query(ge=1)]
Size = Annotated[int, Query(ge=1, le=100)]


class ViolationItem(BaseModel):
    event_id: str = Field(description="rv:<위반 id> | cs:<계좌 id> | ev:<판정 id>:<룰> | hd:<검토 id> | st:<상태 이력 id>")
    source: str = Field(description="RULE(자동 감지) | EVALUATION(최종 판정) | HEDGE(양방향 확정) | ADMIN(관리자 조치)")
    rule_key: str = Field(
        description="MAX_DRAWDOWN | DAILY_LOSS | CONSISTENCY | PROFIT_TARGET | MIN_TRADING_DAYS | HEDGE | FREEZE | BAN"
    )
    kind: str = Field(description="VIOLATION(위반) | HALT(하루 정지) | WARNING(경고) | SHORTFALL(미달) | ADMIN(관리자 조치)")
    detected_at: datetime | None
    trading_date_from: date | None
    trading_date_to: date | None
    days: int = Field(description="Consistency 경고 묶음의 경고 일수 (그 외 1 또는 0)")
    observed_value: float | None = Field(description="측정값 (평가금액·손실·비율%·수익·거래일·양방향 짝 수)")
    limit_value: float | None = Field(description="한도 (기준선·한도·기준%·목표·최소 거래일)")
    detail: str | None
    action: str | None
    actor_email: str | None = Field(description="처리 관리자 (자동이면 null)")
    actor_name: str | None
    account_id: str
    tier: str
    mt4_login: int | None
    account_status: str
    capital: float | None
    trading_halted_until: datetime | None = Field(description="펀디드 Daily Loss 하루 정지 해제 시각")
    daily_loss_count: int = Field(description="이 계좌의 Daily Loss 누적 횟수")
    final_result: str | None = Field(description="챌린지만: PENDING(판정 전) | HOLD(양방향 보류) | PASSED | FAILED")
    product_id: str | None
    product_name: str | None
    challenge_id: str | None
    challenge_name: str | None
    source_account_id: str | None = Field(description="펀디드만: 발급 근거 챌린지 계좌")
    source_mt4_login: int | None
    user_id: str
    user_uid: str | None
    user_name: str | None
    email: str | None


class ViolationPage(BaseModel):
    items: list[ViolationItem]
    total: int
    page: int
    size: int
    pages: int


class ChallengeSummary(BaseModel):
    total: int
    accounts: int
    max_drawdown_accounts: int
    consistency_warning_active: int = Field(description="Consistency 경고가 있는 진행 중(ACTIVE) 계좌")
    consistency_failed: int
    hedge_confirmed: int
    profit_target_shortfall: int
    min_trading_days_shortfall: int
    admin_action_accounts: int
    hedge_reviews_open: int = Field(description="양방향 거래 검토 대기 (기간 무관)")


class FundedSummary(BaseModel):
    total: int
    accounts: int
    max_drawdown_accounts: int
    daily_loss_events: int
    daily_loss_accounts: int
    admin_action_accounts: int
    halted_now: int = Field(description="지금 하루 정지 중인 펀디드 계좌 (기간 무관)")


class ViolationSummary(BaseModel):
    date_from: date | None
    date_to: date | None
    challenge: ChallengeSummary
    funded: FundedSummary


class ViolationDetail(ViolationItem):
    ruleset_snapshot: dict | None
    daily_stat: dict | None
    daily_warnings: list[dict]
    evaluation: dict | None
    hedge_review: dict | None
    timeline: list[ViolationItem]
    status_history: list[dict]


async def _masker(session, admin: User):
    grant = await rbac.load_grant(session, admin.id)
    if pii.can_view(grant):
        return lambda item: item
    return lambda item: {**item, "email": pii.mask_email(item.get("email"))}


@router.get("/admin/violation-history", response_model=ViolationPage, summary="규정 위반 이력 목록")
async def list_violations(
    admin: Annotated[User, RequirePerm(P.VIOLATION_VIEW)],
    session: Session,
    tier: Annotated[str, Query(description="CHALLENGE | FUNDED")],
    date_from: Annotated[date | None, Query(description="감지일 시작 (KST)")] = None,
    date_to: Annotated[date | None, Query(description="감지일 끝 (KST, 포함)")] = None,
    rule_key: Annotated[list[str] | None, Query(description="여러 개 가능 (쉼표 또는 반복)")] = None,
    kind: Annotated[list[str] | None, Query(description="VIOLATION | HALT | WARNING | SHORTFALL | ADMIN")] = None,
    result: Annotated[list[str] | None, Query(description="챌린지 최종 판정: PENDING | HOLD | PASSED | FAILED")] = None,
    account_status: Annotated[list[str] | None, Query(description="현재 계좌 상태")] = None,
    product_id: str | None = None,
    challenge_id: str | None = None,
    halted_only: Annotated[bool, Query(description="펀디드: 지금 하루 정지 중인 계좌만")] = False,
    min_daily_loss: Annotated[int | None, Query(ge=1, description="펀디드: Daily Loss 누적 N회 이상")] = None,
    keyword: Annotated[str | None, Query(description="MT4 번호·이름·이메일·회원 번호·대회 이름")] = None,
    page: Page = 1,
    size: Size = 20,
) -> ViolationPage:
    f = svc.filters(
        tier=tier, date_from=date_from, date_to=date_to, rule_keys=rule_key, kinds=kind, results=result,
        account_statuses=account_status, product_id=product_id, challenge_id=challenge_id, halted_only=halted_only,
        min_daily_loss=min_daily_loss, keyword=keyword,
    )
    items, total = await svc.list_events(session, f, page, size)
    mask = await _masker(session, admin)
    return ViolationPage(items=[mask(i) for i in items], total=total, page=page, size=size, pages=pages(total, size))


@router.get("/admin/violation-history/summary", response_model=ViolationSummary, summary="규정 위반 이력 요약 카드")
async def violation_summary(
    admin: Annotated[User, RequirePerm(P.VIOLATION_VIEW)],
    session: Session,
    date_from: Annotated[date | None, Query(description="감지일 시작 (KST)")] = None,
    date_to: Annotated[date | None, Query(description="감지일 끝 (KST, 포함)")] = None,
) -> ViolationSummary:
    svc.filters(date_from=date_from, date_to=date_to)
    return ViolationSummary(**await svc.summary(session, date_from, date_to))


@router.get("/admin/violation-history/{event_id}", response_model=ViolationDetail, summary="규정 위반 상세")
async def violation_detail(
    event_id: str, admin: Annotated[User, RequirePerm(P.VIOLATION_VIEW)], session: Session
) -> ViolationDetail:
    out = await svc.detail(session, event_id)
    mask = await _masker(session, admin)
    out = mask(out)
    out["timeline"] = [mask(i) for i in out["timeline"]]
    return ViolationDetail(**out)
