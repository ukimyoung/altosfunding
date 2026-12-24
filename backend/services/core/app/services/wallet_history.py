"""입출금 요청 목록 (웹 거래 내역, 백오피스 승인 대기·처리 이력). 응답 형태는 기존 서버와 같다.

입금 요청과 출금 요청을 한 목록으로 합친다. 두 테이블은 번호 시퀀스를 같이 써서 id가 겹치지 않는다.
상태 표시: 입금 PENDING/APPROVED/REJECTED, 출금 REQUESTED/APPROVED/REJECTED → Pending / Completed / Failed

원화(KRW) 출금(method='KRW')도 출금 요청이다. 회원이 취소한 원화 출금(CANCELLED)은 Failed.
원화(KRW) 입금(method='KRW')도 입금 요청이다. 송금 기한이 지난 신청(EXPIRED)은 늦게 들어온 입금을 승인할 수 있게
백오피스에서는 기한 뒤 KRW_EXPIRED_PENDING_HOURS 동안 승인 대기(Pending)에 남기고, 그 뒤와 웹에서는 Failed로 보여 준다.
회원이 취소한 신청(CANCELLED)은 Failed.

백오피스 목록에는 펀디드 수익 출금 신청(Payout, source PAYOUT_REQ)도 합친다 (같은 번호 시퀀스).
  REQUESTED·FAILED → Pending(승인 대기 — FAILED는 다시 승인하거나 거절), APPROVED → Processing(Worker 지급 중),
  EXECUTED → Completed, REJECTED → Failed. 기존 화면과 같이 방향은 OUT(펀디드 계좌에서 나가는 돈)으로 보여 준다.
"""

import math
from datetime import datetime, timedelta

from sqlalchemy import BigInteger, DateTime, String, case, cast, func, literal, null, or_, select, union_all
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import DepositRequest, PayoutRequest, User, WithdrawalRequest
from app.services.wallet import as_float, day_range

EXTERNAL_WALLET = "External Wallet"
PAYOUT = "Payout"
# 백오피스 '거래 유형' 필터 값. 원화(KRW) 입출금은 저장된 유형이 External Wallet이라 method로 나눈다.
#   "Bank" (화면 '계좌') = 원화 입금·출금만, "External Wallet" = USDT 입금·출금만
BANK = "Bank"
KRW_EXPIRED_PENDING_HOURS = 72
REFERENCE_TYPES = {"DEPOSIT_REQ": "deposit_request", "WITHDRAW_REQ": "withdrawal_request", "PAYOUT_REQ": "payout_request"}


def _display_status(status_col):
    return case(
        (status_col.in_(("PENDING", "REQUESTED")), literal("Pending")),
        (status_col == "APPROVED", literal("Completed")),
        else_=literal("Failed"),
    )


def _deposit_display_status(admin: bool):
    whens = [(DepositRequest.status == "PENDING", literal("Pending"))]
    if admin:
        whens.append((
            (DepositRequest.status == "EXPIRED")
            & (DepositRequest.quote_expires_at > func.now() - timedelta(hours=KRW_EXPIRED_PENDING_HOURS)),
            literal("Pending"),
        ))
    whens.append((DepositRequest.status == "APPROVED", literal("Completed")))
    return case(*whens, else_=literal("Failed"))


def _payout_display_status(status_col):
    return case(
        (status_col.in_(("REQUESTED", "FAILED")), literal("Pending")),
        (status_col == "APPROVED", literal("Processing")),
        (status_col == "EXECUTED", literal("Completed")),
        else_=literal("Failed"),
    )


def _requests_union(*, payouts: str | None = None):
    """입금·출금 요청 + 펀디드 수익 출금을 같은 컬럼으로 맞춘 하위 쿼리.

    payouts="admin": 모든 신청, 방향 OUT (백오피스 승인·내역 화면, 펀디드 계좌에서 나가는 돈)
    payouts="wallet": 지급 완료(EXECUTED)만, 방향 IN (웹 거래 내역, 통합 지갑에 들어온 돈)
    """
    deposits = select(
        DepositRequest.id.label("id"),
        literal("DEPOSIT_REQ").label("source"),
        DepositRequest.user_id.label("user_id"),
        literal("DEPOSIT").label("tx_type"),
        literal("IN").label("direction"),
        DepositRequest.amount.label("amount"),
        cast(literal(0), DepositRequest.amount.type).label("fee"),
        DepositRequest.status.label("status"),
        _deposit_display_status(payouts == "admin").label("display_status"),
        DepositRequest.tx_hash.label("tx_hash"),
        DepositRequest.network.label("network"),
        cast(null(), String).label("wallet_address"),
        DepositRequest.reject_reason.label("reject_reason"),
        case(
            (DepositRequest.method == "KRW", literal("원화 입금 요청")), else_=literal("입금 요청")
        ).label("description"),
        DepositRequest.processed_at.label("processed_at"),
        DepositRequest.created_at.label("created_at"),
        literal(EXTERNAL_WALLET).label("display_tx_type"),
        cast(null(), String).label("source_account"),
        DepositRequest.method.label("method"),
        DepositRequest.krw_amount.label("krw_amount"),
        DepositRequest.received_krw.label("received_krw"),
        DepositRequest.requested_usdt.label("requested_usdt"),
        DepositRequest.sender_name.label("sender_name"),
        DepositRequest.quote_expires_at.label("quote_expires_at"),
        cast(null(), String).label("bank_name"),
        cast(null(), String).label("account_number"),
        cast(null(), String).label("account_holder"),
        DepositRequest.deposit_address.label("deposit_address"),
        DepositRequest.reject_reason_en.label("reject_reason_en"),
        DepositRequest.received_at.label("received_at"),
    )
    withdrawals = select(
        WithdrawalRequest.id,
        literal("WITHDRAW_REQ"),
        WithdrawalRequest.user_id,
        literal("WITHDRAW"),
        literal("OUT"),
        WithdrawalRequest.amount,
        WithdrawalRequest.fee,
        WithdrawalRequest.status,
        _display_status(WithdrawalRequest.status),
        WithdrawalRequest.tx_hash,
        WithdrawalRequest.network,
        WithdrawalRequest.wallet_address,
        WithdrawalRequest.rejected_reason,
        case((WithdrawalRequest.method == "KRW", literal("원화 출금 요청")), else_=literal("외부 출금 요청")),
        WithdrawalRequest.processed_at,
        WithdrawalRequest.created_at,
        literal(EXTERNAL_WALLET),
        cast(null(), String),
        WithdrawalRequest.method,
        WithdrawalRequest.payout_krw,
        cast(null(), BigInteger),
        cast(null(), DepositRequest.amount.type),
        cast(null(), String),
        cast(null(), DateTime(timezone=True)),
        WithdrawalRequest.bank_name,
        WithdrawalRequest.account_number,
        WithdrawalRequest.account_holder,
        cast(null(), String),
        WithdrawalRequest.rejected_reason_en,
        cast(null(), DateTime(timezone=True)),
    )
    parts = [deposits, withdrawals]
    if payouts:
        wallet_view = payouts == "wallet"
        stmt = select(
                PayoutRequest.id,
                literal("PAYOUT_REQ"),
                PayoutRequest.user_id,
                literal("PAYOUT"),
                literal("IN" if wallet_view else "OUT"),
                PayoutRequest.amount,
                PayoutRequest.fee,
                PayoutRequest.status,
                _payout_display_status(PayoutRequest.status),
                cast(null(), String),
                PayoutRequest.network,
                PayoutRequest.wallet_address,
                func.coalesce(PayoutRequest.rejected_reason, PayoutRequest.last_error),
                func.concat(
                    "펀디드 수익 출금 (수익 ", cast(PayoutRequest.gross_profit, String), " × ",
                    cast(func.round(PayoutRequest.profit_split_pct, 2), String), "%)",
                ),
                func.coalesce(PayoutRequest.executed_at, PayoutRequest.rejected_at),
                # 웹 거래 내역은 지갑에 들어온 시각(지급 완료)으로 보여 준다
                PayoutRequest.executed_at if wallet_view else PayoutRequest.created_at,
                literal(PAYOUT),
                cast(PayoutRequest.mt4_login, String),
                literal("USDT"),
                cast(null(), BigInteger),
                cast(null(), BigInteger),
                cast(null(), DepositRequest.amount.type),
                cast(null(), String),
                cast(null(), DateTime(timezone=True)),
                cast(null(), String),
                cast(null(), String),
                cast(null(), String),
                cast(null(), String),
                PayoutRequest.rejected_reason_en,
                cast(null(), DateTime(timezone=True)),
            )
        if wallet_view:
            stmt = stmt.where(PayoutRequest.status == "EXECUTED")
        parts.append(stmt)
    return union_all(*parts).subquery("reqs")


def _apply_dates(stmt, col, start: str | None, end: str | None):
    s, e = day_range(start, end)
    if s:
        stmt = stmt.where(col >= s)
    if e:
        stmt = stmt.where(col < e)
    return stmt


def _iso(value: datetime | None) -> str | None:
    return value.isoformat() if value else None


def _page(items: list, total: int, page: int, size: int) -> dict:
    return {"items": items, "total": total, "page": page, "size": size, "pages": math.ceil(total / size) if size else 0}


def _krw_fields(row, *, mask: bool = False) -> dict:
    """원화 입금이면 원화 금액·송금인 명 등을, 원화 출금이면 받을 원화·받는 계좌를 붙인다 (USDT는 method만).

    mask=True(웹 거래 내역)면 계좌번호는 끝 4자리만 보여 준다.
    """
    if row.method != "KRW":
        return {"method": row.method}
    if row.tx_type == "WITHDRAW":
        number = row.account_number
        if mask and number:
            number = "*" * max(len(number) - 4, 0) + number[-4:]
        return {
            "method": "KRW",
            "krw_amount": row.krw_amount,
            "bank_name": row.bank_name,
            "account_number": number,
            "account_holder": row.account_holder,
        }
    fields = {
        "method": "KRW",
        "krw_amount": row.krw_amount,
        "received_krw": row.received_krw,
        "requested_usdt": as_float(row.requested_usdt),
        "sender_name": row.sender_name,
        "quote_expires_at": _iso(row.quote_expires_at),
    }
    if not mask:  # 관리자가 승인 때 확인한 통장 입금 시각은 백오피스에만 보여 준다
        fields["received_at"] = _iso(row.received_at)
    return fields


# ── 웹: 내 거래 내역 ────────────────────────────────────────


async def list_my_transactions(
    session: AsyncSession,
    user: User,
    *,
    category: str | None,
    status: str | None,
    start_date: str | None,
    end_date: str | None,
    page: int,
    size: int,
) -> dict:
    r = _requests_union(payouts="wallet")
    stmt = select(r).where(r.c.user_id == user.id)
    # 입금만 = 지갑에 들어온 돈(외부 입금 + 펀디드 수익 지급), 출금만 = 외부 출금
    if category and category.upper() in ("DEPOSIT", "WITHDRAW"):
        stmt = stmt.where(r.c.direction == ("IN" if category.upper() == "DEPOSIT" else "OUT"))
    if status and status in ("Pending", "Completed", "Failed"):
        stmt = stmt.where(r.c.display_status == status)
    stmt = _apply_dates(stmt, r.c.created_at, start_date, end_date)

    total = await session.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = (await session.execute(stmt.order_by(r.c.created_at.desc(), r.c.id.desc()).offset((page - 1) * size).limit(size))).all()

    items = []
    for row in rows:
        is_in = row.direction == "IN"
        items.append(
            {
                "id": row.id,
                "date": _iso(row.created_at),
                "wallet_type": "INTEGRATED",
                "tx_type": row.tx_type,
                "label": row.display_tx_type,
                "display_tx_type": row.display_tx_type,
                "direction": row.direction,
                "reference_type": REFERENCE_TYPES[row.source],
                "deposit": as_float(row.amount) if is_in else None,
                "withdraw": None if is_in else as_float(row.amount),
                "fee": None if is_in else as_float(row.fee),
                "address": row.wallet_address,
                "network": row.network,
                "txid": row.tx_hash,
                "status": row.status,
                "display_status": row.display_status,
                "description": row.description,
                "balance_after": None,
                "reject_reason": row.reject_reason,
                "reject_reason_en": row.reject_reason_en,
                **_krw_fields(row, mask=True),
            }
        )
    return _page(items, total, page, size)


# ── 백오피스: 승인 대기 / 처리 이력 / 요약 ──────────────────


def _admin_query(keyword: str | None, display_tx_type: str | None, start_date: str | None, end_date: str | None):
    r = _requests_union(payouts="admin")
    nickname = func.trim(func.concat(func.coalesce(User.first_name, ""), " ", func.coalesce(User.last_name, "")))
    stmt = select(
        r,
        User.email.label("user_email"),
        User.uid.label("user_uid"),
        nickname.label("user_nickname"),
    ).join(User, User.id == r.c.user_id)
    if keyword and keyword.strip():
        kw = f"%{keyword.strip()}%"
        stmt = stmt.where(
            or_(
                User.email.ilike(kw), nickname.ilike(kw), User.uid.ilike(kw), r.c.tx_hash.ilike(kw),
                r.c.wallet_address.ilike(kw), r.c.source_account.ilike(kw), r.c.sender_name.ilike(kw),
                r.c.account_holder.ilike(kw), r.c.account_number.ilike(kw), r.c.deposit_address.ilike(kw),
            )
        )
    stmt = _apply_type_filter(stmt, r, display_tx_type)
    stmt = _apply_dates(stmt, r.c.created_at, start_date, end_date)
    return stmt, r


def _apply_type_filter(stmt, r, display_tx_type: str | None):
    """거래 유형 필터: Bank=원화(KRW) 입출금, External Wallet=USDT 입출금, 그 밖에는 유형 그대로 (Payout)."""
    if not display_tx_type or display_tx_type.lower() == "all":
        return stmt
    if display_tx_type == BANK:
        return stmt.where(r.c.display_tx_type == EXTERNAL_WALLET, r.c.method == "KRW")
    if display_tx_type == EXTERNAL_WALLET:
        return stmt.where(r.c.display_tx_type == EXTERNAL_WALLET, r.c.method != "KRW")
    return stmt.where(r.c.display_tx_type == display_tx_type)


def _admin_item(row) -> dict:
    return {
        "id": row.id,
        "source": row.source,
        "ref_id": row.id,
        "user_id": str(row.user_id),
        "user_uid": row.user_uid,
        "user_email": row.user_email,
        "user_nickname": row.user_nickname or row.user_email.split("@")[0],
        "display_tx_type": row.display_tx_type,
        "tx_type": row.tx_type,
        "direction": row.direction,
        "amount": as_float(row.amount),
        "balance_after": None,
        "source_account": row.source_account,
        "status": row.status,
        "display_status": row.display_status,
        "wallet_type": "INTEGRATED",
        "tx_hash": row.tx_hash,
        "network": row.network,
        "wallet_address": row.wallet_address,
        "description": row.description,
        "reject_reason": row.reject_reason,
        "reject_reason_en": row.reject_reason_en,
        "fee": as_float(row.fee),
        "processed_at": _iso(row.processed_at),
        "created_at": _iso(row.created_at),
        **_krw_fields(row),
        # USDT 입금: 회원 화면에 보인 입금 주소. 지금 등록된 주소와 다른지는 _attach_deposit_address_flags가 채운다.
        "deposit_address": row.deposit_address,
        "deposit_address_is_current": None,
    }


async def _attach_deposit_address_flags(session: AsyncSession, items: list[dict]) -> None:
    """입금 주소가 지금 '암호화폐 입출금 설정'의 주소와 같은지 (다르면 백오피스가 '이전 주소'로 표시)."""
    if not any(i.get("deposit_address") for i in items):
        return
    from app.services.crypto_settings import current_deposit_addresses
    from app.services.wallet import normalize_network

    def same(a: str, b: str) -> bool:  # 0x 주소(EVM·APT)는 대소문자 구분 없음
        return a.lower() == b.lower() if a.startswith("0x") else a == b

    current = await current_deposit_addresses(session)
    for item in items:
        shown = item.get("deposit_address")
        if shown:
            now = current.get(normalize_network(item.get("network") or ""))
            item["deposit_address_is_current"] = bool(now) and same(now, shown)


async def list_admin_requests(
    session: AsyncSession,
    *,
    pending: bool,
    keyword: str | None,
    display_tx_type: str | None,
    display_status: str | None,
    direction: str | None,
    start_date: str | None,
    end_date: str | None,
    page: int,
    size: int,
) -> dict:
    stmt, r = _admin_query(keyword, display_tx_type, start_date, end_date)
    if pending:
        stmt = stmt.where(r.c.display_status == "Pending")
        order = (r.c.created_at.asc(), r.c.id.asc())  # 오래된 요청부터 처리
    else:
        stmt = stmt.where(r.c.display_status != "Pending")
        if display_status and display_status in ("Completed", "Failed", "Processing"):
            stmt = stmt.where(r.c.display_status == display_status)
        if direction and direction.upper() in ("IN", "OUT"):
            stmt = stmt.where(r.c.direction == direction.upper())
        order = (r.c.created_at.desc(), r.c.id.desc())

    total = await session.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = (await session.execute(stmt.order_by(*order).offset((page - 1) * size).limit(size))).all()
    items = [_admin_item(row) for row in rows]
    await _attach_krw_withdrawal_details(session, items)
    await _attach_deposit_address_flags(session, items)
    await _attach_payout_news_checks(session, items)
    return _page(items, total, page, size)


async def _attach_payout_news_checks(session: AsyncSession, items: list[dict]) -> None:
    """펀디드 수익 출금(Payout)에 뉴스·양방 거래 점검 요약과 승인 방식을 붙인다 (목록 '뉴스 거래 n건'·'양방 의심 n건' 배지)."""
    ids = [i["id"] for i in items if i["source"] == "PAYOUT_REQ"]
    if not ids:
        return
    from app.services import payout_hedge_check, payout_news_check

    news = await payout_news_check.current_summaries(session, ids)
    hedge = await payout_hedge_check.current_summaries(session, ids)
    modes = dict(
        (await session.execute(select(PayoutRequest.id, PayoutRequest.payout_mode).where(PayoutRequest.id.in_(ids)))).tuples().all()
    )
    for item in items:
        if item["source"] == "PAYOUT_REQ":
            item["news_check"] = news.get(item["id"])
            item["hedge_check"] = hedge.get(item["id"])
            item["payout_mode"] = modes.get(item["id"], "FULL")


def _name_key(value: str | None) -> str:
    return "".join((value or "").split()).casefold()


def holder_matches(holder: str | None, first_name: str | None, last_name: str | None) -> bool:
    """예금주가 회원 이름과 같은지 (공백·대소문자 무시, '성+이름'·'이름+성' 둘 다 인정)."""
    key = _name_key(holder)
    if not key:
        return False
    first, last = _name_key(first_name), _name_key(last_name)
    return key in {first + last, last + first} - {""}


async def _attach_krw_withdrawal_details(session: AsyncSession, items: list[dict]) -> None:
    """백오피스: 원화 출금 신청에 계산 내역·송금 처리 값·예금주 이름 확인 결과를 붙인다."""
    ids = [i["id"] for i in items if i["source"] == "WITHDRAW_REQ" and i.get("method") == "KRW"]
    if not ids:
        return
    rows = (
        await session.execute(
            select(WithdrawalRequest, User.first_name, User.last_name)
            .join(User, User.id == WithdrawalRequest.user_id)
            .where(WithdrawalRequest.id.in_(ids))
        )
    ).all()
    by_id = {req.id: (req, first, last) for req, first, last in rows}
    for item in items:
        found = by_id.get(item["id"]) if item["source"] == "WITHDRAW_REQ" else None
        if not found:
            continue
        req, first, last = found
        rounding = (req.krw_converted or 0) - (req.krw_fee or 0) - (req.payout_krw or 0)
        item["krw_withdrawal"] = {
            "usdt": as_float(req.amount),
            "applied_rate": as_float(req.applied_rate),
            "base_rate": as_float(req.base_rate),
            "rate_source": req.rate_source,
            "markdown_pct": as_float(req.markdown_pct),
            "fee_pct": as_float(req.fee_pct),
            "converted_krw": req.krw_converted,
            "fee_krw": req.krw_fee,
            "rounding_krw": max(rounding, 0),
            "payout_krw": req.payout_krw,
            "member_name": " ".join(p for p in (last, first) if p),
            "holder_matches": holder_matches(req.account_holder, first, last),
            "sent_at": _iso(req.sent_at),
            "admin_memo": req.admin_memo,
            "cancelled_at": _iso(req.cancelled_at),
        }


async def admin_summary(
    session: AsyncSession,
    *,
    keyword: str | None,
    display_tx_type: str | None,
    start_date: str | None,
    end_date: str | None,
) -> dict:
    stmt, r = _admin_query(keyword, display_tx_type, start_date, end_date)
    sub = stmt.subquery()
    is_pending = sub.c.display_status == "Pending"
    row = (
        await session.execute(
            select(
                func.count().filter(is_pending),
                func.count().filter(~is_pending),
                func.count().filter(is_pending, sub.c.tx_type == "DEPOSIT"),
                func.count().filter(is_pending, sub.c.direction == "OUT"),  # 외부 출금 + 펀디드 수익 출금
                func.max(sub.c.created_at).filter(is_pending),
            ).select_from(sub)
        )
    ).one()
    return {
        "pending_count": row[0],
        "history_count": row[1],
        "deposit_pending_count": row[2],
        "withdraw_pending_count": row[3],
        # 가장 최근 대기 신청 시각. 백오피스가 30초마다 이 값만 비교해 '새 요청' 알림을 띄운다.
        "latest_pending_at": _iso(row[4]),
    }


async def admin_totals(
    session: AsyncSession,
    *,
    keyword: str | None,
    display_tx_type: str | None,
    start_date: str | None,
    end_date: str | None,
    direction: str | None = None,
) -> dict:
    """'입출금 내역' 상단 카드: 승인(APPROVED)된 입금·출금 금액 합계.

    별도 합계 테이블 없이 요청 테이블에서 바로 더한다. 검색 조건(검색어·유형·기간)은 목록과 같게 적용하고,
    상태 필터는 적용하지 않는다(카드는 항상 승인 완료 금액). 출금 금액은 수수료를 포함한 신청 금액이다.
    (status, created_at) include (amount) 인덱스로 회원 검색어가 없으면 테이블을 읽지 않고 합산한다.
    """
    zero = {"total_deposit_amount": 0.0, "total_withdraw_amount": 0.0}
    # 카드는 외부 지갑 입금·출금 금액만 (펀디드 수익 출금은 '펀디드 출금이력'에서 본다)
    tx_type = display_tx_type if display_tx_type and display_tx_type.lower() != "all" else None
    if tx_type and tx_type not in (EXTERNAL_WALLET, BANK):
        return zero
    # 입출금 필터: IN이면 출금 카드, OUT이면 입금 카드는 0
    side = direction.upper() if direction and direction.upper() in ("IN", "OUT") else None

    kw = f"%{keyword.strip()}%" if keyword and keyword.strip() else None
    nickname = func.trim(func.concat(func.coalesce(User.first_name, ""), " ", func.coalesce(User.last_name, "")))

    async def _sum(model, address_col) -> float:
        stmt = select(func.coalesce(func.sum(model.amount), 0)).where(model.status == "APPROVED")
        if kw:
            conds = [User.email.ilike(kw), nickname.ilike(kw), User.uid.ilike(kw), model.tx_hash.ilike(kw)]
            if model is DepositRequest:
                conds.append(model.sender_name.ilike(kw))
            if address_col is not None:
                conds.append(address_col.ilike(kw))
            stmt = stmt.join(User, User.id == model.user_id).where(or_(*conds))
        if tx_type == BANK:
            stmt = stmt.where(model.method == "KRW")
        elif tx_type == EXTERNAL_WALLET:
            stmt = stmt.where(model.method != "KRW")
        stmt = _apply_dates(stmt, model.created_at, start_date, end_date)
        return as_float(await session.scalar(stmt))

    return {
        "total_deposit_amount": 0.0 if side == "OUT" else await _sum(DepositRequest, None),
        "total_withdraw_amount": 0.0 if side == "IN" else await _sum(WithdrawalRequest, WithdrawalRequest.wallet_address),
    }
