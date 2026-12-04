"""양방향 거래 검토 — 관리자 조회·처리 (2026-12-04 사용자 결정, 2단계).

검토 건(core.hedge_reviews)은 app.services.hedge_check가 만든다. 결정은 관리자 1명이 사유를 적어 내린다.

처리
- 혐의 없음(clear): OPEN·INFO_REQUESTED → CLEARED. 보류 중(CLOSED)이고 최종 판정이 PASSED면 PASSED로 반영
  (결과 메일·상품 설정대로 펀디드 발급, challenge_evaluation.apply_result).
- 위반 확정(confirm): OPEN·INFO_REQUESTED → CONFIRMED. 챌린지 계좌 FAILED (사유 '양방향 거래 위반'). 환불 없음.
  이미 발급된 펀디드 계좌는 건드리지 않는다 (기록만 하던 1단계 건). 회원에게 불합격 메일(hedge_violation_confirmed).
- 소명 요청(request_info): OPEN·INFO_REQUESTED → INFO_REQUESTED, 요청 내용 기록. 회원에게 요청 내용 메일(hedge_info_request), 답은 1:1 문의로 받는다.
- 결정 되돌리기(reopen): CLEARED·CONFIRMED → OPEN. 그 계좌에서 발급(대기 포함)된 펀디드 계좌가 있으면 안 된다.
  계좌 상태는 결정 전처럼 CLOSED로 돌린다 (이미 보낸 메일은 그대로).
- 회원 메모(note): 상대 계좌 회원 조치 등 메모. 정지는 기존 회원 관리에서 직접 한다.
모든 처리는 core.hedge_review_history에 남는다. 처리 목표 기한(3영업일)이 지나도 시스템은 아무것도 하지 않는다.
"""

import math
import uuid
from datetime import UTC, date, datetime, time, timedelta

from sqlalchemy import String, cast, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.errors import AppError
from app.models import (
    Challenge,
    ChallengeEvaluation,
    HedgeReview,
    HedgeReviewHistory,
    HedgeReviewPair,
    Product,
    TradingAccount,
    TradingAccountTrade,
    User,
)
from app.services import hedge_check, jobs, trading_rules

STATUSES = ("OPEN", "INFO_REQUESTED", "CLEARED", "CONFIRMED")
# 회원 메일 (4단계): 소명 요청·위반 확정. 처리는 app/jobs/mt4.py
INFO_REQUEST_MAIL_JOB = "notify.hedge_info_request"
VIOLATION_MAIL_JOB = "notify.hedge_violation_confirmed"
KST = hedge_check.KST


def _now() -> datetime:
    return datetime.now(UTC)


def _name(user: User | None) -> str | None:
    if user is None:
        return None
    return " ".join(p for p in (user.first_name, user.last_name) if p) or None


def _reason(text: str | None, field: str = "사유") -> str:
    value = (text or "").strip()
    if not value:
        raise AppError(422, "reason_required", f"{field}를 입력해 주세요.")
    return value[:2000]


def _day(value: str | None, end: bool = False) -> datetime | None:
    if not value:
        return None
    try:
        d = date.fromisoformat(value[:10])
    except ValueError:
        raise AppError(422, "invalid_date", "날짜 형식이 올바르지 않습니다 (YYYY-MM-DD).") from None
    at = datetime.combine(d, time(0, 0), tzinfo=KST)
    return at + timedelta(days=1) if end else at


def overdue(review: HedgeReview, now: datetime) -> bool:
    return review.status in hedge_check.OPEN_STATUSES and review.deadline_at is not None and review.deadline_at < now


def review_out(review: HedgeReview, account: TradingAccount, user: User | None, product: Product | None,
               decider: User | None, now: datetime) -> dict:
    return {
        "id": review.id,
        "status": review.status,
        "mode": review.mode,
        "account_id": account.id,
        "mt4_login": account.mt4_login,
        "account_status": account.status,
        "product_id": account.product_id,
        "product_name": product.name if product else None,
        "challenge_id": review.challenge_id,
        "user_id": review.user_id,
        "user_email": user.email if user else None,
        "user_name": _name(user),
        "pairs_count": review.pairs_count,
        "counterpart_accounts": review.counterpart_accounts,
        "same_user": review.same_user,
        "same_ip": review.same_ip,
        "referral": review.referral,
        "created_at": review.created_at,
        "deadline_at": review.deadline_at,
        "overdue": overdue(review, now),
        "info_requested_at": review.info_requested_at,
        "info_request_message": review.info_request_message,
        "decided_at": review.decided_at,
        "decided_by": decider.email if decider else None,
        "decision_reason": review.decision_reason,
        "member_note": review.member_note,
    }


async def list_reviews(
    session: AsyncSession, *, status: str | None = None, mode: str | None = None, q: str | None = None,
    date_from: str | None = None, date_to: str | None = None, overdue_only: bool = False,
    sort: str = "newest", page: int = 1, size: int = 20,
) -> dict:
    now = _now()
    r, a, u, p = HedgeReview, TradingAccount, User, Product
    decider = aliased(User)
    conds = []
    if status:
        wanted = [s for s in status.split(",") if s]
        if any(s not in STATUSES for s in wanted):
            raise AppError(422, "invalid_status", "상태 값이 올바르지 않습니다.")
        conds.append(r.status.in_(wanted))
    if mode:
        conds.append(r.mode == mode)
    if q and q.strip():
        term = f"%{q.strip()}%"
        conds.append(or_(u.email.ilike(term), cast(a.mt4_login, String).ilike(term), r.challenge_id.ilike(term)))
    start, end = _day(date_from), _day(date_to, end=True)
    if start:
        conds.append(r.created_at >= start)
    if end:
        conds.append(r.created_at < end)
    if overdue_only:
        conds += [r.status.in_(hedge_check.OPEN_STATUSES), r.deadline_at < now]
    base = (
        select(r, a, u, p, decider)
        .join(a, a.id == r.account_id)
        .outerjoin(u, u.id == r.user_id)
        .outerjoin(p, p.product_id == a.product_id)
        .outerjoin(decider, decider.id == r.decided_by)
        .where(*conds)
    )
    total = await session.scalar(select(func.count()).select_from(base.subquery())) or 0
    order = r.created_at.asc() if sort == "oldest" else r.created_at.desc()
    rows = await session.execute(base.order_by(order, r.id).offset((page - 1) * size).limit(size))
    counts = dict(
        (await session.execute(select(r.status, func.count()).group_by(r.status))).all()
    )
    overdue_count = await session.scalar(
        select(func.count()).where(r.status.in_(hedge_check.OPEN_STATUSES), r.deadline_at < now)
    )
    return {
        "items": [review_out(*row, now) for row in rows.all()],
        "total": total,
        "page": page,
        "size": size,
        "pages": max(1, math.ceil(total / size)) if size else 1,
        "counts": {s: counts.get(s, 0) for s in STATUSES},
        "overdue": overdue_count or 0,
    }


async def _load(session: AsyncSession, review_id: uuid.UUID, lock: bool = False) -> HedgeReview:
    stmt = select(HedgeReview).where(HedgeReview.id == review_id)
    if lock:
        stmt = stmt.with_for_update()
    review = await session.scalar(stmt)
    if review is None:
        raise AppError(404, "hedge_review_not_found", "검토 건을 찾을 수 없습니다.")
    return review


async def detail(session: AsyncSession, review_id: uuid.UUID) -> dict:
    now = _now()
    review = await _load(session, review_id)
    account = await session.get(TradingAccount, review.account_id)
    user = await session.get(User, review.user_id) if review.user_id else None
    product = await session.get(Product, account.product_id) if account else None
    decider = await session.get(User, review.decided_by) if review.decided_by else None
    out = review_out(review, account, user, product, decider, now)
    out["capital"] = account.capital

    # 보류 계좌의 최종 판정 (기존 룰 결과)
    challenge = await session.get(Challenge, review.challenge_id) if review.challenge_id else None
    out["evaluation"] = None
    if challenge is not None:
        ev = ChallengeEvaluation
        last = await session.scalar(
            select(ev)
            .where(ev.account_id == account.id, ev.period_end >= hedge_check._cutoff(challenge))
            .order_by(ev.created_at.desc(), ev.id.desc())
            .limit(1)
        )
        if last is not None:
            out["evaluation"] = {
                "result": last.result, "equity": last.equity, "profit": last.profit, "profit_rate": last.profit_rate,
                "period_start": last.period_start, "period_end": last.period_end, "evaluated_at": last.created_at,
                "checks": last.checks or [],
            }

    # 짝 거래 + 상대 계좌
    pr, ca, cu = HedgeReviewPair, aliased(TradingAccount), aliased(User)
    rows = await session.execute(
        select(pr, ca, cu)
        .join(ca, ca.id == pr.counter_account_id)
        .outerjoin(cu, cu.id == pr.counter_user_id)
        .where(pr.review_id == review.id)
        .order_by(pr.open_time, pr.mt4_order, pr.id)
    )
    pairs, counterparts = [], {}
    for pair, c_account, c_user in rows.all():
        ev_ = pair.evidence or {}
        pairs.append({
            "mt4_order": pair.mt4_order, "symbol": pair.symbol, "volume": pair.volume, "action": pair.action,
            "open_time": pair.open_time, "close_time": pair.close_time, "profit": pair.profit,
            "counter_account_id": pair.counter_account_id, "counter_mt4_login": c_account.mt4_login,
            "counter_mt4_order": pair.counter_mt4_order, "counter_action": pair.counter_action,
            "counter_open_time": pair.counter_open_time, "counter_close_time": pair.counter_close_time,
            "counter_profit": pair.counter_profit,
            "open_diff_seconds": pair.open_diff_seconds, "close_diff_seconds": pair.close_diff_seconds,
            "close_match": pair.close_match, "pnl_match": pair.pnl_match,
        })
        c = counterparts.setdefault(c_account.id, {
            "account_id": c_account.id, "mt4_login": c_account.mt4_login, "account_status": c_account.status,
            "challenge_id": pair.counter_challenge_id, "user_id": pair.counter_user_id,
            "user_email": c_user.email if c_user else None, "user_name": _name(c_user),
            "same_user": bool(ev_.get("same_user")), "same_ips": list(ev_.get("same_ips") or []),
            "referral": ev_.get("referral"), "pairs_count": 0, "profit": 0,
        })
        c["pairs_count"] += 1
        c["profit"] += float(pair.counter_profit or 0)
    out["pairs"] = pairs
    out["counterparts"] = list(counterparts.values())

    # 보류 계좌의 평가 기간 거래 전체 (짝 거래와 비교용). 짝이면 상대 계좌·주문을 붙인다.
    out["trades"] = await _account_trades(session, account, out["evaluation"], challenge, pairs)
    out["trades_limit"] = TRADES_LIMIT

    h, hu = HedgeReviewHistory, aliased(User)
    hist = await session.execute(
        select(h, hu.email).outerjoin(hu, hu.id == h.admin_id).where(h.review_id == review.id).order_by(h.id)
    )
    out["history"] = [
        {"action": x.action, "from_status": x.from_status, "to_status": x.to_status, "reason": x.reason,
         "admin_email": email, "created_at": x.created_at}
        for x, email in hist.all()
    ]
    return out


TRADES_LIMIT = 500


async def _account_trades(session: AsyncSession, account: TradingAccount | None, evaluation: dict | None,
                          challenge: Challenge | None, pairs: list[dict]) -> list[dict]:
    if account is None:
        return []
    start = evaluation["period_start"] if evaluation else (challenge.started_at or challenge.start_at if challenge else None)
    end = evaluation["period_end"] if evaluation else (challenge.closed_at if challenge else None)
    t = TradingAccountTrade
    conds = [t.account_id == account.id, t.action.in_(("BUY", "SELL"))]
    if end is not None:
        conds.append(t.open_time < end)
    if start is not None:
        conds.append(or_(t.close_time.is_(None), t.close_time >= start))
    rows = await session.scalars(select(t).where(*conds).order_by(t.open_time, t.mt4_order).limit(TRADES_LIMIT))
    matched: dict[int, list[dict]] = {}
    for p in pairs:
        matched.setdefault(p["mt4_order"], []).append(
            {"mt4_login": p["counter_mt4_login"], "mt4_order": p["counter_mt4_order"],
             "open_diff_seconds": p["open_diff_seconds"]}
        )
    return [
        {"mt4_order": x.mt4_order, "symbol": x.symbol, "volume": x.volume, "action": x.action, "is_open": x.is_open,
         "open_time": x.open_time, "close_time": x.close_time, "open_price": x.open_price,
         "close_price": x.close_price, "profit": x.profit, "commission": x.commission, "swap": x.swap,
         "pairs": matched.get(x.mt4_order, [])}
        for x in rows
    ]


def _history(session: AsyncSession, review: HedgeReview, action: str, from_status: str | None, reason: str,
             admin: User, now: datetime) -> None:
    session.add(HedgeReviewHistory(
        review_id=review.id, action=action, from_status=from_status, to_status=review.status,
        reason=reason, admin_id=admin.id, created_at=now,
    ))


def _require_open(review: HedgeReview) -> None:
    if review.status not in hedge_check.OPEN_STATUSES:
        raise AppError(409, "hedge_review_already_decided", "이미 결정된 검토 건입니다.")


async def clear(session: AsyncSession, admin: User, review_id: uuid.UUID, reason: str | None) -> uuid.UUID:
    """혐의 없음 → CLEARED. 보류 중이면 PASSED 반영 (결과 메일·펀디드 발급)."""
    text = _reason(reason)
    now = _now()
    review = await _load(session, review_id, lock=True)
    _require_open(review)
    before = review.status
    review.status, review.decided_by, review.decided_at, review.decision_reason = "CLEARED", admin.id, now, text
    review.updated_at = now
    _history(session, review, "CLEAR", before, text, admin, now)
    await session.flush()
    account = await session.get(TradingAccount, review.account_id, with_for_update=True)
    if account is not None:
        await hedge_check.apply_passed(session, account, admin.id)
    await session.commit()
    return review.id


async def confirm(session: AsyncSession, admin: User, review_id: uuid.UUID, reason: str | None) -> uuid.UUID:
    """위반 확정 → CONFIRMED, 챌린지 계좌 FAILED (환불 없음)."""
    text = _reason(reason)
    now = _now()
    review = await _load(session, review_id, lock=True)
    _require_open(review)
    before = review.status
    review.status, review.decided_by, review.decided_at, review.decision_reason = "CONFIRMED", admin.id, now, text
    review.updated_at = now
    _history(session, review, "CONFIRM", before, text, admin, now)
    account = await session.get(TradingAccount, review.account_id, with_for_update=True)
    if account is not None and account.status in ("CLOSED", "PASSED"):
        await trading_rules.change_status(session, account, "FAILED", "HEDGE", f"양방향 거래 위반: {text}", admin.id)
    if account is not None and account.status == "FAILED":
        # 회원 안내 메일 (불합격·환불 없음·이의는 1:1 문의). 관리자 사유는 넣지 않는다.
        await jobs.enqueue(
            session, VIOLATION_MAIL_JOB, {"account_id": str(account.id), "review_id": str(review.id)},
            dedupe_key=f"mail:hedge-confirmed:{review.id}:{now.isoformat()}",
            ref_type="trading_account", ref_id=str(account.id),
        )
    await session.commit()
    return review.id


async def request_info(session: AsyncSession, admin: User, review_id: uuid.UUID, message: str | None) -> uuid.UUID:
    """소명 요청 → INFO_REQUESTED. 회원 답은 1:1 문의로 받는다."""
    text = _reason(message, "요청 내용")
    now = _now()
    review = await _load(session, review_id, lock=True)
    _require_open(review)
    before = review.status
    review.status, review.info_requested_at, review.info_request_message = "INFO_REQUESTED", now, text
    review.updated_at = now
    _history(session, review, "INFO_REQUEST", before, text, admin, now)
    await jobs.enqueue(
        session, INFO_REQUEST_MAIL_JOB, {"account_id": str(review.account_id), "review_id": str(review.id)},
        dedupe_key=f"mail:hedge-info:{review.id}:{now.isoformat()}",
        ref_type="trading_account", ref_id=str(review.account_id),
    )
    await session.commit()
    return review.id


async def reopen(session: AsyncSession, admin: User, review_id: uuid.UUID, reason: str | None) -> uuid.UUID:
    """결정 되돌리기 → OPEN. 그 계좌에서 발급(대기 포함)된 펀디드 계좌가 있으면 안 된다."""
    text = _reason(reason)
    now = _now()
    review = await _load(session, review_id, lock=True)
    if review.status not in ("CLEARED", "CONFIRMED"):
        raise AppError(409, "hedge_review_not_decided", "결정된 검토 건만 되돌릴 수 있습니다.")
    funded = await session.scalar(
        select(func.count()).where(
            TradingAccount.source_account_id == review.account_id, TradingAccount.provision_status != "FAILED"
        )
    )
    if funded:
        raise AppError(409, "funded_already_issued", "이 계좌로 펀디드 계좌가 이미 발급(또는 발급 대기)되어 되돌릴 수 없습니다.")
    before = review.status
    account = await session.get(TradingAccount, review.account_id, with_for_update=True)
    if account is not None and review.mode == hedge_check.HOLD and account.status in ("PASSED", "FAILED"):
        await trading_rules.change_status(session, account, "CLOSED", "HEDGE", f"양방향 검토 결정 되돌림: {text}", admin.id)
    elif account is not None and before == "CONFIRMED" and account.status == "FAILED":
        # 기록만 하던 건(이미 PASSED였던 계좌)을 위반 확정했다가 되돌리면 원래 합격 상태로
        await trading_rules.change_status(session, account, "PASSED", "HEDGE", f"양방향 검토 결정 되돌림: {text}", admin.id)
    review.status, review.decided_by, review.decided_at, review.decision_reason = "OPEN", None, None, None
    review.updated_at = now
    _history(session, review, "REOPEN", before, text, admin, now)
    await session.commit()
    return review.id


async def note(session: AsyncSession, admin: User, review_id: uuid.UUID, text: str | None) -> uuid.UUID:
    """회원 메모 (비우면 지움)."""
    now = _now()
    review = await _load(session, review_id, lock=True)
    value = (text or "").strip()[:2000] or None
    review.member_note, review.updated_at = value, now
    _history(session, review, "NOTE", review.status, value or "(메모 지움)", admin, now)
    await session.commit()
    return review.id
