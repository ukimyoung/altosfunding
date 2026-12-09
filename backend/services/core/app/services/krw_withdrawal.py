"""원화(KRW) 출금 — 설정·원화 계산식·신청·취소·승인 (2026-12-05 사용자 결정).

회원이 출금할 USDT를 정하면 환율·수수료를 반영해 회사가 보낼 원화를 계산해 보여 주고,
회원이 받을 은행 계좌를 적어 신청하면 관리자가 은행에서 송금한 뒤 승인한다.
이 모듈은 설정(core.platform_config KRW_WITHDRAWAL.settings)과 계산식, 신청·취소·승인을 맡는다.
신청은 core.withdrawal_requests (method='KRW')에 넣고, USDT 출금과 같이 지갑에서 바로 빼서 묶어 둔다.
반려는 USDT 출금과 같은 wallet.reject_withdrawal을 쓴다 (지갑으로 되돌림).

흐름 (20261205040000_core_krw_withdrawal_requests.sql)
    신청: 받을 원화를 그 순간 환율로 고정 → REQUESTED (진행 중 신청 수 제한 없음)
    취소: 관리자 처리 전이면 회원이 취소 → CANCELLED, 지갑으로 되돌림
    승인: 관리자가 은행에서 송금한 뒤 송금 시각을 넣음 → APPROVED
          원장 차) WITHDRAWAL_PENDING / 대) ASSET:BANK_KRW (신청 − 수수료), REVENUE:KRW_WITHDRAWAL_FEE (수수료)

기준 환율은 원화 입금과 같이 쓴다 (KRW_DEPOSIT 설정의 환율 방식·출처·수동 환율, core.fx_rates).

계산식 (회사가 원화를 내주므로 입금과 반대로 환율을 낮추고 원화는 내림)
    적용 환율 = 기준 환율 × (1 − 차감율%)                     (소수 둘째 자리 내림)
    환산 원화 = ⌊USDT × 적용 환율⌋
    수수료    = USDT × 적용 환율 × 수수료율%                    (1원 반올림)
    받을 원화 = ⌊(환산 원화 − 수수료) / 내림 단위⌋ × 내림 단위   (1·10·100원)
"""

import math
import re
from datetime import UTC, datetime, timedelta
from decimal import ROUND_DOWN, ROUND_FLOOR, ROUND_HALF_UP, Decimal, InvalidOperation

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.errors import AppError
from app.models import (
    PlatformConfig,
    PlatformConfigHistory,
    User,
    UserBankAccount,
    WithdrawalRequest,
)
from app.services import krw_deposit, service_control
from app.services import wallet as wallet_svc
from app.services.krw_deposit import _kst_day_start, _num, _text

SCOPE = "KRW_WITHDRAWAL"
KEY = "settings"

ELIGIBILITIES = krw_deposit.ELIGIBILITIES
ROUND_UNITS = krw_deposit.ROUND_UNITS
CENT = Decimal("0.01")

DEFAULTS: dict = {
    "enabled": False,
    "eligibility": "ALL",
    "markdown_pct": 0.5,
    "fee_pct": 0.0,
    "min_usdt": 10.0,
    "max_usdt": None,
    "daily_max_usdt": None,
    "round_unit": 1,
    "notice": "",
}

FIELD_LABELS = {
    "enabled": "사용 여부",
    "eligibility": "이용 대상",
    "markdown_pct": "차감율",
    "fee_pct": "수수료율",
    "min_usdt": "1회 최소",
    "max_usdt": "1회 최대",
    "daily_max_usdt": "하루 최대",
    "round_unit": "내림 단위",
    "notice": "안내 문구",
}


# ── 설정 ────────────────────────────────────────────────────


def _merge(raw: object) -> dict:
    merged = dict(DEFAULTS)
    if isinstance(raw, dict):
        for key in DEFAULTS:
            if key in raw:
                merged[key] = raw[key]
    return merged


async def get_settings(session: AsyncSession) -> dict:
    raw = await session.scalar(select(PlatformConfig.value).where(PlatformConfig.scope == SCOPE, PlatformConfig.key == KEY))
    return _merge(raw)


def validate_settings(payload: dict) -> dict:
    data = _merge(payload)
    out: dict = {"enabled": bool(data["enabled"])}
    if data["eligibility"] not in ELIGIBILITIES:
        raise AppError(422, "invalid_krw_settings", "이용 대상은 전체 회원 또는 KYC 완료 회원만 중에서 고르세요.")
    out["eligibility"] = data["eligibility"]
    out["markdown_pct"] = _num(data["markdown_pct"], "차감율", low=Decimal(0), high=Decimal(20))
    out["fee_pct"] = _num(data["fee_pct"], "수수료율", low=Decimal(0), high=Decimal(20))

    big = Decimal(10000000)
    out["min_usdt"] = _num(data["min_usdt"], "1회 최소 금액", low=CENT, high=big)
    out["max_usdt"] = _num(data["max_usdt"], "1회 최대 금액", low=CENT, high=big, allow_none=True)
    out["daily_max_usdt"] = _num(data["daily_max_usdt"], "하루 최대 금액", low=CENT, high=big, allow_none=True)
    if out["max_usdt"] is not None and out["max_usdt"] < out["min_usdt"]:
        raise AppError(422, "invalid_krw_settings", "1회 최대 금액은 1회 최소 금액보다 작을 수 없습니다.")
    if out["daily_max_usdt"] is not None and out["daily_max_usdt"] < out["min_usdt"]:
        raise AppError(422, "invalid_krw_settings", "하루 최대 금액은 1회 최소 금액보다 작을 수 없습니다.")

    try:
        unit_dec = Decimal(str(data["round_unit"]))
    except (InvalidOperation, ValueError) as exc:
        raise AppError(422, "invalid_krw_settings", "내림 단위가 올바르지 않습니다.") from exc
    unit = int(unit_dec) if unit_dec.is_finite() and unit_dec == unit_dec.to_integral_value() else 0
    if unit not in ROUND_UNITS:
        raise AppError(422, "invalid_krw_settings", "내림 단위는 1원, 10원, 100원 중에서 고르세요.")
    out["round_unit"] = unit
    out["notice"] = _text(data["notice"], "안내 문구", 2000)
    return out


def changed_fields(old: dict | None, new: dict) -> list[str]:
    old = _merge(old) if old is not None else {}
    return [FIELD_LABELS[k] for k in DEFAULTS if old.get(k) != new.get(k)]


async def update_settings(session: AsyncSession, admin: User, payload: dict, reason: str) -> dict:
    reason = (reason or "").strip()
    if not reason:
        raise AppError(422, "reason_required", "변경 사유를 입력해 주세요.")
    if len(reason) > 500:
        raise AppError(422, "reason_too_long", "변경 사유는 500자 이하로 입력해 주세요.")
    new = validate_settings(payload)
    old_raw = await session.scalar(
        select(PlatformConfig.value)
        .where(PlatformConfig.scope == SCOPE, PlatformConfig.key == KEY)
        .with_for_update()
    )
    old = _merge(old_raw)
    if old == new:
        raise AppError(422, "no_changes", "바뀐 항목이 없습니다.")
    await session.execute(
        pg_insert(PlatformConfig)
        .values(scope=SCOPE, key=KEY, value=new, description="원화(KRW) 출금 설정 — 백오피스 운영 관리 > 원화 입출금 설정")
        .on_conflict_do_update(index_elements=["scope", "key"], set_={"value": new, "updated_at": func.now()})
    )
    session.add(PlatformConfigHistory(scope=SCOPE, key=KEY, old_value=old, new_value=new, changed_by=admin.id, reason=reason))
    await session.commit()
    return new


async def settings_history(session: AsyncSession, page: int, size: int) -> dict:
    cond = (PlatformConfigHistory.scope == SCOPE, PlatformConfigHistory.key == KEY)
    total = await session.scalar(select(func.count()).select_from(PlatformConfigHistory).where(*cond)) or 0
    rows = (
        await session.execute(
            select(PlatformConfigHistory, User.email)
            .outerjoin(User, User.id == PlatformConfigHistory.changed_by)
            .where(*cond)
            .order_by(PlatformConfigHistory.created_at.desc(), PlatformConfigHistory.id.desc())
            .offset((page - 1) * size)
            .limit(size)
        )
    ).all()
    items = [
        {
            "id": h.id,
            "changes": changed_fields(h.old_value, _merge(h.new_value)),
            "old_value": _merge(h.old_value) if h.old_value is not None else None,
            "new_value": _merge(h.new_value),
            "reason": h.reason,
            "admin_email": email,
            "changed_at": h.created_at,
        }
        for h, email in rows
    ]
    return {"items": items, "total": total, "page": page, "size": size, "pages": math.ceil(total / size) if size else 0}


# ── 환율·계산 ───────────────────────────────────────────────


def applied_rate(base_rate: Decimal, markdown_pct: float) -> Decimal:
    return (base_rate * (1 - Decimal(str(markdown_pct)) / 100)).quantize(CENT, ROUND_DOWN)


async def rate_status(session: AsyncSession, current: dict | None = None) -> dict:
    """원화 입금과 같은 기준 환율에 출금 차감율을 적용한 값과, 지금 견적을 낼 수 있는지."""
    current = current or await get_settings(session)
    base = await krw_deposit.rate_status(session)
    base_rate = base["base_rate"]
    return {
        "mode": base["mode"],
        "base_rate": base_rate,
        "base_rate_at": base["base_rate_at"],
        "applied_rate": float(applied_rate(Decimal(str(base_rate)), current["markdown_pct"])) if base_rate is not None else None,
        "available": base["available"],
        "auto": base["auto"],
    }


def calc_quote(usdt: Decimal, rate: Decimal, fee_pct: float, round_unit: int) -> dict:
    """출금 USDT → 회원이 받을 원화. rate는 적용 환율(차감율 반영)."""
    converted = usdt * rate
    converted_krw = int(converted.to_integral_value(ROUND_FLOOR))
    fee_krw = int((converted * Decimal(str(fee_pct)) / 100).quantize(Decimal(1), ROUND_HALF_UP))
    unit = Decimal(round_unit)
    payout = int((Decimal(converted_krw - fee_krw) / unit).to_integral_value(ROUND_FLOOR) * unit)
    payout = max(payout, 0)
    return {
        "converted_krw": converted_krw,
        "fee_krw": fee_krw,
        "rounding_krw": converted_krw - fee_krw - payout if payout > 0 else 0,
        "payout_krw": payout,
    }


def fee_usdt(usdt: Decimal, fee_pct: float) -> Decimal:
    """원장에 수수료 수익으로 넣을 USDT (센트 반올림)."""
    return (usdt * Decimal(str(fee_pct)) / 100).quantize(CENT, ROUND_HALF_UP)


# ── 회원: 신청·취소 ─────────────────────────────────────────

KRW = "KRW"
OPEN_STATUSES = ("REQUESTED", "APPROVED")  # 하루 한도에 넣는 상태 (취소·반려는 빼고)
BANK_KRW = krw_deposit.BANK_KRW
KRW_WITHDRAWAL_FEE = "REVENUE:KRW_WITHDRAWAL_FEE"
BANK_NAME_MAX = 30
HOLDER_MAX = 30

UNAVAILABLE = {
    "disabled": (403, "krw_withdrawal_disabled", "지금은 원화 출금을 이용할 수 없습니다."),
    "kyc_required": (403, "kyc_required", "원화 출금은 본인 인증(KYC)을 마친 회원만 이용할 수 있습니다."),
    "rate_unavailable": (503, "fx_rate_unavailable", "환율 정보를 불러오지 못했습니다. 잠시 후 다시 시도해 주세요."),
}


def kyc_blocked(current: dict, user: User) -> bool:
    """이용 대상이 'KYC 완료 회원만'인데 KYC 승인이 안 된 회원. USDT 출금에도 같은 설정을 쓴다."""
    return current["eligibility"] == "KYC_APPROVED" and user.kyc_status != "APPROVED"


async def withdrawal_kyc_blocked(session: AsyncSession, user: User) -> bool:
    return kyc_blocked(await get_settings(session), user)


def _unavailable_reason(current: dict, user: User, rate: dict) -> str | None:
    if not current["enabled"]:
        return "disabled"
    if kyc_blocked(current, user):
        return "kyc_required"
    if not rate["available"]:
        return "rate_unavailable"
    return None


async def _used_today(session: AsyncSession, user_id, now: datetime) -> Decimal:
    value = await session.scalar(
        select(func.coalesce(func.sum(WithdrawalRequest.amount), 0)).where(
            WithdrawalRequest.user_id == user_id,
            WithdrawalRequest.method == KRW,
            WithdrawalRequest.status.in_(OPEN_STATUSES),
            WithdrawalRequest.created_at >= _kst_day_start(now),
        )
    )
    return Decimal(value or 0)


def _daily_remaining(current: dict, used: Decimal) -> Decimal | None:
    if current["daily_max_usdt"] is None:
        return None
    return max(Decimal(str(current["daily_max_usdt"])) - used, Decimal(0))


async def saved_account(session: AsyncSession, user_id) -> dict | None:
    row = await session.get(UserBankAccount, user_id)
    if row is None:
        return None
    return {"bank_name": row.bank_name, "account_number": row.account_number, "account_holder": row.account_holder}


async def member_config(session: AsyncSession, user: User) -> dict:
    """웹 출금 팝업 원화 탭에 필요한 값."""
    now = datetime.now(UTC)
    current = await get_settings(session)
    rate = await rate_status(session, current)
    reason = _unavailable_reason(current, user, rate)
    remaining = _daily_remaining(current, await _used_today(session, user.id, now))
    return {
        "enabled": current["enabled"],
        "available": reason is None,
        "unavailable_reason": reason,
        "kyc_required": kyc_blocked(current, user),
        "applied_rate": rate["applied_rate"],
        "rate_at": rate["base_rate_at"],
        "fee_pct": current["fee_pct"],
        "round_unit": current["round_unit"],
        "min_usdt": current["min_usdt"],
        "max_usdt": current["max_usdt"],
        "daily_max_usdt": current["daily_max_usdt"],
        "daily_remaining_usdt": None if remaining is None else float(remaining),
        "notice": [line.strip() for line in current["notice"].splitlines() if line.strip()],
        "saved_account": await saved_account(session, user.id),
        "open_requests": [request_out(req) for req in await _open_requests(session, user.id)],
    }


async def _open_requests(session: AsyncSession, user_id) -> list[WithdrawalRequest]:
    """관리자 처리 전(REQUESTED) 원화 출금 신청 — 웹 원화 탭에서 확인·취소한다."""
    stmt = (
        select(WithdrawalRequest)
        .where(WithdrawalRequest.user_id == user_id, WithdrawalRequest.method == KRW, WithdrawalRequest.status == "REQUESTED")
        .order_by(WithdrawalRequest.created_at.desc(), WithdrawalRequest.id.desc())
    )
    return list((await session.scalars(stmt)).all())


async def _context(session: AsyncSession, user: User) -> tuple[dict, dict]:
    current = await get_settings(session)
    rate = await rate_status(session, current)
    reason = _unavailable_reason(current, user, rate)
    if reason:
        status, code, message = UNAVAILABLE[reason]
        raise AppError(status, code, message)
    return current, rate


def _check_amount(current: dict, amount: object) -> Decimal:
    value = wallet_svc.money(amount, "출금 금액")
    minimum = Decimal(str(current["min_usdt"]))
    if value < minimum:
        raise AppError(400, "amount_below_minimum", f"최소 출금 금액은 {minimum:,.2f} USDT입니다.", {"min_usdt": float(minimum)})
    if current["max_usdt"] is not None and value > Decimal(str(current["max_usdt"])):
        raise AppError(
            400, "amount_above_maximum", f"1회 최대 출금 금액은 {current['max_usdt']:,.2f} USDT입니다.",
            {"max_usdt": current["max_usdt"]},
        )
    return value


def _quote_out(usdt: Decimal, rate: dict, current: dict) -> dict:
    quote = calc_quote(usdt, Decimal(str(rate["applied_rate"])), current["fee_pct"], current["round_unit"])
    if quote["payout_krw"] <= 0:
        raise AppError(400, "amount_too_small", "출금 금액이 너무 적어 받을 원화가 없습니다.")
    return {
        "usdt": float(usdt),
        "applied_rate": rate["applied_rate"],
        "rate_at": rate["base_rate_at"],
        "fee_pct": current["fee_pct"],
        "round_unit": current["round_unit"],
        **quote,
    }


async def quote(session: AsyncSession, user: User, amount: object) -> dict:
    """화면 미리보기용 계산 (저장하지 않음)."""
    await service_control.ensure_open(session, "withdraw")  # 긴급 점검: 출금
    current, rate = await _context(session, user)
    return _quote_out(_check_amount(current, amount), rate, current)


def clean_bank_account(bank_name: str | None, account_number: str | None, account_holder: str | None) -> dict:
    name = " ".join((bank_name or "").split())
    if not name:
        raise AppError(422, "bank_name_required", "은행을 선택해 주세요.")
    if len(name) > BANK_NAME_MAX:
        raise AppError(422, "invalid_bank_name", f"은행 이름은 {BANK_NAME_MAX}자 이하로 입력해 주세요.")
    number = re.sub(r"[\s-]", "", account_number or "")
    if not number:
        raise AppError(422, "account_number_required", "계좌번호를 입력해 주세요.")
    if not re.fullmatch(r"\d{6,20}", number):
        raise AppError(422, "invalid_account_number", "계좌번호는 숫자 6~20자리로 입력해 주세요.")
    holder = " ".join((account_holder or "").split())
    if not holder:
        raise AppError(422, "account_holder_required", "예금주를 입력해 주세요.")
    if len(holder) > HOLDER_MAX:
        raise AppError(422, "invalid_account_holder", f"예금주는 {HOLDER_MAX}자 이하로 입력해 주세요.")
    return {"bank_name": name, "account_number": number, "account_holder": holder}


def mask_account(number: str | None) -> str | None:
    """계좌번호 끝 4자리만 보이게 (웹 거래 내역)."""
    if not number:
        return number
    return "*" * max(len(number) - 4, 0) + number[-4:]


async def create_request(
    session: AsyncSession,
    user: User,
    *,
    amount: object,
    bank_name: str | None,
    account_number: str | None,
    account_holder: str | None,
    verification_code: str | None,
    totp_code: str | None,
    expected_payout_krw: int | None = None,
) -> WithdrawalRequest:
    """원화 출금 신청. 받을 원화를 지금 환율로 고정하고 USDT를 지갑에서 빼서 묶어 둔다."""
    await service_control.ensure_open(session, "withdraw")  # 긴급 점검: 출금
    now = datetime.now(UTC)
    current, rate = await _context(session, user)
    value = _check_amount(current, amount)
    quote_ = _quote_out(value, rate, current)
    if expected_payout_krw is not None and expected_payout_krw != quote_["payout_krw"]:
        # 화면에 보여 준 금액과 달라졌으면(환율·설정 변경) 새 금액을 보여 주고 다시 확인받는다
        raise AppError(409, "quote_changed", "환율이 바뀌어 받을 원화가 달라졌습니다. 새 금액을 확인해 주세요.", {"quote": quote_})
    bank = clean_bank_account(bank_name, account_number, account_holder)

    # 보안 인증은 입력을 다 검사한 뒤에 (틀린 입력으로 이메일 코드를 써 버리지 않도록)
    await wallet_svc.verify_withdraw_security(session, user, verification_code, totp_code)
    # 지갑 행 잠금이 회원별 순서를 정해 주므로 하루 한도는 잠근 뒤에 센다
    wallet = await wallet_svc.lock_wallet_for_withdrawal(session, user.id, value)
    remaining = _daily_remaining(current, await _used_today(session, user.id, now))
    if remaining is not None and value > remaining:
        raise AppError(
            400, "daily_limit_exceeded", f"오늘 원화 출금 가능 금액은 {remaining:,.2f} USDT입니다.",
            {"daily_remaining_usdt": float(remaining)},
        )

    req = WithdrawalRequest(
        user_id=user.id,
        method=KRW,
        amount=value,
        fee=fee_usdt(value, current["fee_pct"]),
        status="REQUESTED",
        **bank,
        payout_krw=quote_["payout_krw"],
        krw_converted=quote_["converted_krw"],
        krw_fee=quote_["fee_krw"],
        base_rate=Decimal(str(rate["base_rate"])),
        applied_rate=Decimal(str(rate["applied_rate"])),
        rate_source="MANUAL" if rate["mode"] == "MANUAL" else rate["auto"]["source"],
        markdown_pct=Decimal(str(current["markdown_pct"])),
        fee_pct=Decimal(str(current["fee_pct"])),
        round_unit=current["round_unit"],
    )
    session.add(req)
    await session.flush()
    await wallet_svc.hold_withdrawal(
        session, wallet, req,
        f"원화 출금 신청 — {value} USDT → {quote_['payout_krw']:,}원 (환율 {rate['applied_rate']:,.2f})",
        f"원화 출금 신청 (요청 #{req.id}) → {bank['bank_name']} {mask_account(bank['account_number'])}",
    )
    # 다음 신청 때 자동으로 채울 계좌 (회원당 1개, 마지막 것으로 덮어씀)
    await session.execute(
        pg_insert(UserBankAccount)
        .values(user_id=user.id, **bank)
        .on_conflict_do_update(index_elements=["user_id"], set_={**bank, "updated_at": func.now()})
    )
    await session.commit()
    await session.refresh(req)
    return req


def request_out(req: WithdrawalRequest) -> dict:
    return {
        "request_id": req.id,
        "status": req.status,
        "usdt": float(req.amount),
        "fee_usdt": float(req.fee),
        "payout_krw": req.payout_krw,
        "converted_krw": req.krw_converted,
        "fee_krw": req.krw_fee,
        "fee_pct": float(req.fee_pct) if req.fee_pct is not None else 0.0,
        "applied_rate": float(req.applied_rate),
        "bank_name": req.bank_name,
        "account_number": req.account_number,
        "account_holder": req.account_holder,
        "created_at": req.created_at,
        "sent_at": req.sent_at,
        "processed_at": req.processed_at,
        "cancelled_at": req.cancelled_at,
        "reject_reason": req.rejected_reason,
        "reject_reason_en": req.rejected_reason_en,
    }


async def get_my_request(session: AsyncSession, user: User, request_id: int, *, lock: bool = False) -> WithdrawalRequest:
    stmt = select(WithdrawalRequest).where(
        WithdrawalRequest.id == request_id, WithdrawalRequest.user_id == user.id, WithdrawalRequest.method == KRW
    )
    req = await session.scalar(stmt.with_for_update() if lock else stmt)
    if req is None:
        raise AppError(404, "request_not_found", "출금 신청을 찾을 수 없습니다.")
    return req


async def cancel_request(session: AsyncSession, user: User, request_id: int) -> WithdrawalRequest:
    """관리자 처리 전(REQUESTED)이면 회원이 취소한다. 묶어 둔 USDT는 지갑으로 되돌린다."""
    req = await get_my_request(session, user, request_id, lock=True)
    if req.status != "REQUESTED":
        raise AppError(409, "invalid_status", "이미 처리된 신청은 취소할 수 없습니다.")
    await wallet_svc.release_withdrawal(
        session, req, entry_type="WITHDRAWAL_CANCELLED",
        description=f"원화 출금 회원 취소 — {req.amount} USDT 지갑으로 되돌림",
        tx_description=f"원화 출금 취소로 되돌림 (요청 #{req.id})", created_by=user.id,
    )
    req.status = "CANCELLED"
    req.cancelled_at = datetime.now(UTC)
    await session.commit()
    await session.refresh(req)
    return req


# ── 관리자: 승인 ────────────────────────────────────────────


async def approve(
    session: AsyncSession, admin: User, req: WithdrawalRequest, sent_at: datetime | None, memo: str | None
) -> WithdrawalRequest:
    """원화 출금 승인 (관리자가 은행에서 payout_krw를 보낸 뒤). req는 잠근 상태여야 한다 (wallet.approve_withdrawal)."""
    if req.status != "REQUESTED":
        raise AppError(409, "invalid_status", f"이미 처리된 요청입니다 ({req.status}).")
    now = datetime.now(UTC)
    if sent_at is None:
        sent_at = now
    elif sent_at.tzinfo is None:
        raise AppError(422, "invalid_sent_at", "송금 시각에 시간대가 필요합니다.")
    if sent_at > now + timedelta(minutes=1):
        raise AppError(422, "invalid_sent_at", "송금 시각이 현재보다 늦을 수 없습니다.")
    if sent_at < req.created_at - timedelta(minutes=1):
        raise AppError(422, "invalid_sent_at", "송금 시각이 출금 신청 시각보다 이를 수 없습니다.")
    memo = (memo or "").strip() or None
    if memo and len(memo) > 500:
        raise AppError(422, "invalid_memo", "메모는 500자 이하로 입력해 주세요.")

    await wallet_svc._post_journal(
        session,
        entry_type="WITHDRAWAL_APPROVED",
        description=(
            f"원화 출금 송금 완료 — {req.amount} USDT → {req.payout_krw:,}원 "
            f"(환율 {req.applied_rate:,.2f}, 수수료 {req.fee} USDT)"
        ),
        lines=[
            wallet_svc.Line(wallet_svc.WITHDRAWAL_PENDING, debit=req.amount),
            wallet_svc.Line(BANK_KRW, credit=req.amount - req.fee),
            wallet_svc.Line(KRW_WITHDRAWAL_FEE, credit=req.fee),
        ],
        reference_type="withdrawal_request",
        reference_id=req.id,
        created_by=admin.id,
    )
    req.status = "APPROVED"
    req.sent_at = sent_at
    req.admin_memo = memo
    req.processed_by = admin.id
    req.processed_at = now
    await session.commit()
    return req
