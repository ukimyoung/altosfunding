"""MT4 작업 처리기 (Worker가 core.jobs에서 꺼내 실행한다).

mt4.provision_challenge_account — 챌린지·데모 계좌 1개 발급 (데모는 주문·대회 없이 바로 거래 가능, 발급 메일 없음)
  1) MT4 번호 할당: 상품 범위(mt4_login_pool_start~end)에서 카운터(last_mt4_login)를 원자적으로 +1 하고,
     core.mt4_account_issued_history에 RESERVED로 기록(번호마다 한 줄, 중복 불가) → MT4 GET이 404면 확정.
     MT4에 이미 있으면 BLACKLISTED로 남기고 다음 번호. 범위를 넘으면 실패(환불).
  2) MT4 계좌 생성 (대회 시작 전이면 읽기 전용으로 만든다). 요청 직전에 시도 시각을 커밋해 두고,
     응답을 못 받았으면(타임아웃·5xx) 다음 시도 때 GET으로 생성 여부를 먼저 확인한다.
     "이미 있는 번호" 거부면 그 번호를 BLACKLISTED로 두고 새 번호로 다시 시도한다.
  3) 자본금 입금. 이전 시도가 응답 없이 끝났으면 잔고를 먼저 확인해 두 번 넣지 않는다.
  4) 발급 완료: 주문 반영·매출 분개·발급 메일 작업 (app.services.challenge_order.mark_issued)
  재시도를 다 쓰면(약 1시간) 자동 환불하고, MT4에 계좌가 생겼을 수 있으면 번호를 ORPHANED(정리 대상)로 남긴다.

mt4.set_read_only — 대회 시작·종료 때 계좌 거래 잠금 해제·잠금 (펀디드 하루 정지 해제 포함)
mt4.close_all_and_lock — 미결 포지션·대기 주문을 모두 청산하고 읽기 전용으로 잠금 (룰 위반·대회 종료·펀디드 하루 정지).
  MT4는 읽기 전용 계좌를 청산하지 못하므로(400 Trade is disabled) 청산 → 잠금 순서. 이미 잠겨 있으면 잠깐 풀고 청산 후 다시 잠근다.
  청산이 실패해도(장 휴식·주말 등) 바로 읽기 전용으로 잠그고, 다음 시도는 market_hours.close_retry_at 시각에 한다.
  청산 뒤에도 열린 포지션이 남아 있으면 같은 방식으로 다시 시도한다. 5일(MT4_CLOSE_GIVE_UP_DAYS) 넘으면 FAILED.
notify.challenge_account_issued — 계좌 발급 메일 (계좌 번호·비밀번호)
notify.account_violated — 룰 위반으로 FAILED 처리 안내 메일
notify.challenge_result — 챌린지 최종 결과(합격·불합격) 메일
notify.challenge_order_cancelled — 관리자가 대회 시작 전 주문을 취소·환불했을 때 안내 메일
notify.funded_account_issued — 펀디드 계좌 발급 메일 (funding_account_issued, 계좌 번호·비밀번호)

펀디드 계좌(합격한 챌린지 계좌로 만든 계좌, app.services.funded)도 mt4.provision_challenge_account로 LIVE 서버에 발급한다.
주문이 없으므로 실패하면 환불 없이 발급 실패(FAILED)로만 남는다.
"""

import asyncio
import logging
import secrets
import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from sqlalchemy import text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models import (
    Challenge,
    ChallengeOrder,
    HedgeReview,
    Job,
    Mt4AccountIssuedHistory,
    Product,
    TradingAccount,
    User,
)
from app.security import decrypt_text, encrypt_text
from app.services import challenge as challenge_svc
from app.services import challenge_order as orders
from app.services import funded, hedge_review, jobs, market_hours, mt4, notify
from app.services.email import get_email_sender

logger = logging.getLogger(__name__)

# 한 번의 시도에서 "이미 있는 번호" 거부를 받고 새 번호로 다시 해 보는 횟수 (기존 서버와 같음)
MAX_CREATE_REJECTS = 5
# 이유를 알 수 없는 생성 거부(예: "Can't create new account (RET_ERROR)")인데 번호가 MT4에 없을 때,
# 그 번호를 버리고 다음 번호로 다시 해 보는 횟수. MT4가 특정 번호(예전에 쓰고 지운 번호 등)만
# 거부하는 경우가 있어서다 (2026-12-18 사용자 결정, 최대 3번). 다 실패하면 지금처럼 환불한다.
MAX_UNKNOWN_CREATE_RETRIES = 3
# 번호 하나를 정할 때 건너뛸 수 있는 최대 횟수 (기존 서버와 같음)
MAX_LOGIN_TRIES = 200
# 헷갈리기 쉬운 문자(0 O o 1 l L I i)를 뺀 영문 대소문자 + 숫자 (기존 서버와 같음)
PASSWORD_ALPHABET = "abcdefghjkmnpqrstuvwxyzABCDEFGHJKMNPQRSTUVWXYZ23456789"
DEFAULT_MT4_NAME = "Altos Trader"


def _now() -> datetime:
    return datetime.now(UTC)


def generate_password(length: int = 8) -> str:
    """MT4는 영문·숫자를 섞은 비밀번호를 요구한다."""
    while True:
        pwd = "".join(secrets.choice(PASSWORD_ALPHABET) for _ in range(length))
        if any(c.isdigit() for c in pwd) and any(c.isupper() for c in pwd) and any(c.islower() for c in pwd):
            return pwd


def mt4_name(user: User) -> str:
    """MT4 계좌 이름. 이름이 없으면 이메일 앞부분 → 회원번호 (기존 서버와 같음)."""
    full = " ".join(p.strip() for p in (user.first_name, user.last_name) if p and p.strip())
    if full:
        return full
    if user.email and "@" in user.email:
        return user.email.split("@", 1)[0]
    return user.uid or DEFAULT_MT4_NAME


def _is_ours(info: dict, account: TradingAccount, user: User) -> bool:
    """MT4에 있는 계좌가 이 발급 건으로 만든 것인지 (생성 때 회원 email을 넣는다).

    comment에는 상품명을 넣으므로 회원 구분에 쓸 수 없다. 예전에 comment에 회원번호를 넣어 만든 계좌는 회원번호로도 확인한다.
    """
    email = str(info.get("email") or "").strip().lower()
    comment = str(info.get("comment") or "").strip()
    return (bool(email) and email == user.email.lower()) or (bool(comment) and comment == user.uid)


def _account_id(job: Job) -> uuid.UUID:
    try:
        return uuid.UUID(str(job.payload.get("account_id")))
    except (TypeError, ValueError) as exc:
        raise jobs.PermanentJobError(f"account_id가 올바르지 않습니다: {job.payload}") from exc


async def _set_login_status(session: AsyncSession, account: TradingAccount, login: int, status: str, reason: str) -> None:
    stmt = insert(Mt4AccountIssuedHistory).values(
        mt4_server=account.mt4_server, mt4_login=login, product_id=account.product_id,
        account_id=account.id if status in ("RESERVED", "IN_USE") else None, status=status, reason=reason,
    )
    await session.execute(
        stmt.on_conflict_do_update(
            index_elements=[Mt4AccountIssuedHistory.mt4_server, Mt4AccountIssuedHistory.mt4_login],
            # 관리자가 등록한 번호였더라도 발급 과정에서 실제로 쓰였거나 MT4에 생겼으면 시스템 기록으로 바꾼다.
            set_={"status": status, "reason": reason, "source": "SYSTEM", "created_by": None},
        )
    )


async def _reserve_login(session: AsyncSession, client: mt4.Mt4Client, account: TradingAccount) -> int:
    """상품 범위에서 다음 번호를 정해 계좌에 할당하고 커밋한다."""
    for _ in range(MAX_LOGIN_TRIES):
        # 카운터는 바로 커밋한다 (상품 행 잠금을 MT4 호출 동안 잡고 있지 않도록). 번호는 되돌리지 않는다.
        row = (
            await session.execute(
                text(
                    "update core.products set last_mt4_login = coalesce(last_mt4_login, mt4_login_pool_start - 1) + 1 "
                    "where id = :pid returning last_mt4_login, mt4_login_pool_start, mt4_login_pool_end"
                ),
                {"pid": account.product_id},
            )
        ).one()
        await session.commit()
        login, pool_start, pool_end = row
        if login > pool_end:
            raise jobs.PermanentJobError(f"MT4 계좌번호 범위({pool_start}~{pool_end})를 다 썼습니다 (상품 {account.product_id}).")
        if login < pool_start:
            continue
        # 이미 기록된 번호(다른 계좌가 쓰는 번호, 블랙리스트)는 건너뛴다.
        inserted = await session.scalar(
            insert(Mt4AccountIssuedHistory)
            .values(
                mt4_server=account.mt4_server, mt4_login=login, product_id=account.product_id,
                account_id=account.id, status="RESERVED",
            )
            .on_conflict_do_nothing()
            .returning(Mt4AccountIssuedHistory.mt4_login)
        )
        if inserted is None:
            await session.commit()
            continue
        try:
            existing = await client.get_account(login)
        except mt4.Mt4Error:
            await session.rollback()  # 번호 기록을 지우고(카운터는 이미 지나감) 나중에 다시 시도
            raise
        if existing is not None:
            await _set_login_status(session, account, login, "BLACKLISTED", "MT4에 이미 있는 번호")
            await session.commit()
            logger.warning("MT4 %s 번호 %s는 이미 있어 건너뜀", account.mt4_server, login)
            continue
        account.mt4_login = login
        account.mt4_create_attempted_at = None
        await session.commit()
        return login
    raise mt4.Mt4Error("reserve_login", f"번호를 {MAX_LOGIN_TRIES}번 건너뛰었습니다. 범위·MT4 상태를 확인하세요.")


async def _drop_login(session: AsyncSession, account: TradingAccount, reason: str) -> None:
    """할당한 번호를 쓰지 않기로 하고(블랙리스트) 계좌에서 뗀다."""
    if account.mt4_login is not None:
        await _set_login_status(session, account, account.mt4_login, "BLACKLISTED", reason)
    account.mt4_login = None
    account.mt4_create_attempted_at = None
    await session.commit()


async def _ensure_created(
    session: AsyncSession, client: mt4.Mt4Client, account: TradingAccount, product: Product, user: User
) -> None:
    # 지난 시도에서 생성 요청 뒤 응답을 못 받았으면, 생겼는지 먼저 본다.
    if account.mt4_login is not None and account.mt4_create_attempted_at is not None:
        info = await client.get_account(account.mt4_login)
        if info is not None:
            if _is_ours(info, account, user):
                account.mt4_created_at = _now()
                await _set_login_status(session, account, account.mt4_login, "IN_USE", "MT4 계좌 생성됨 (응답 없던 요청 확인)")
                await session.commit()
                return
            await _drop_login(session, account, "MT4에 다른 계좌로 이미 있는 번호")
        else:
            account.mt4_create_attempted_at = None
            await session.commit()

    rejects = 0
    unknown_retries = 0
    while account.mt4_created_at is None:
        if account.mt4_login is None:
            await _reserve_login(session, client, account)
        if account.password_encrypted is None:
            account.password_encrypted = encrypt_text(generate_password())
            account.investor_password_encrypted = encrypt_text(generate_password())
        challenge = await session.get(Challenge, account.challenge_id) if account.challenge_id else None
        # 데모·펀디드 계좌(대회 없음)는 바로 거래할 수 있게 만든다 (펀디드는 발급 시각이 되어야 이 작업이 돈다).
        # 챌린지는 대회가 진행 중일 때만.
        read_only = account.challenge_id is not None and not (challenge is not None and challenge.status == "ACTIVE")
        account.mt4_create_attempted_at = _now()
        await session.commit()
        login = account.mt4_login
        try:
            created = await client.create_account(
                login=login,
                name=mt4_name(user),
                group=account.mt4_group,
                leverage=account.leverage,
                password=decrypt_text(account.password_encrypted),
                investor_password=decrypt_text(account.investor_password_encrypted),
                email=user.email,
                comment=product.name,
                pool_start=product.mt4_login_pool_start,
                pool_end=product.mt4_login_pool_end,
                read_only=read_only,
            )
        except mt4.Mt4Error as exc:
            if exc.no_response or exc.status != 400:
                raise  # 다음 시도 때 GET으로 확인하고 이어서 한다 (403 등 설정 문제도 고쳐지면 이어진다)
            kind = mt4.classify_create_rejection(exc)
            if kind in (mt4.INVALID_NAME, mt4.DUPLICATE_UID):
                account.mt4_create_attempted_at = None
                await session.commit()
                raise jobs.PermanentJobError(f"MT4 계좌 생성 거부 ({kind}): {exc}") from exc
            occupied = await client.get_account(login) is not None
            if kind == mt4.DUPLICATE_LOGIN or occupied:
                await _drop_login(session, account, f"MT4 생성 거부 ({kind})")
                rejects += 1
                if rejects >= MAX_CREATE_REJECTS:
                    raise mt4.Mt4Error("create_account", f"이미 있는 번호 거부가 {rejects}번 이어졌습니다.") from exc
                continue
            if unknown_retries < MAX_UNKNOWN_CREATE_RETRIES:
                unknown_retries += 1
                logger.warning(
                    "MT4 %s 번호 %s 생성 거부(%s), 다음 번호로 다시 시도 (%s/%s)",
                    account.mt4_server, login, exc, unknown_retries, MAX_UNKNOWN_CREATE_RETRIES,
                )
                await _drop_login(session, account, f"MT4 생성 거부: {str(exc)[:200]}")
                continue
            account.mt4_create_attempted_at = None
            await session.commit()
            raise jobs.PermanentJobError(
                f"MT4 계좌 생성 거부 (새 번호로 {unknown_retries}번 다시 시도해도 실패): {exc}"
            ) from exc

        if created.login != login:
            # 요청한 번호와 다른 번호로 만들어졌다. 만들어진 계좌는 정리 대상으로 남기고 실패로 처리한다.
            await _set_login_status(session, account, created.login, "ORPHANED", f"요청 {login}과 다른 번호로 생성됨")
            await session.commit()
            raise jobs.PermanentJobError(f"MT4가 요청한 번호({login})와 다른 번호({created.login})로 계좌를 만들었습니다.")
        account.mt4_created_at = _now()
        await _set_login_status(session, account, login, "IN_USE", "MT4 계좌 생성됨")
        await session.commit()


async def _ensure_capital(session: AsyncSession, client: mt4.Mt4Client, account: TradingAccount) -> None:
    if account.capital_deposited_at is not None:
        return
    if account.capital_deposit_attempted_at is not None:
        # 지난 입금 요청의 응답을 못 받았다 → 잔고를 보고 이미 들어갔으면 다시 넣지 않는다.
        info = await client.get_account(account.mt4_login)
        if info is not None and Decimal(str(info.get("balance") or 0)) >= account.capital - Decimal("0.01"):
            account.capital_deposited_at = _now()
            await session.commit()
            return
    account.capital_deposit_attempted_at = _now()
    await session.commit()
    comment = (
        "Challenge Initial Capital" if account.challenge_id
        else "Funded Initial Capital" if account.tier == "FUNDED"
        else f"{account.tier.title()} Initial Capital"
    )
    order_id = await client.balance_operation(account.mt4_login, float(account.capital), comment)
    account.capital_order_id = order_id
    account.capital_deposited_at = _now()
    await session.commit()


@jobs.handler(orders.PROVISION_JOB)
async def provision_challenge_account(session: AsyncSession, job: Job) -> dict | None:
    account = await session.get(TradingAccount, _account_id(job))
    if account is None:
        raise jobs.PermanentJobError("계좌가 없습니다.")
    if account.provision_status != orders.QUEUED:
        return {"skipped": account.provision_status}
    product = await session.get(Product, account.product_id)
    user = await session.get(User, account.user_id)
    if product is None or user is None:
        raise jobs.PermanentJobError("상품 또는 회원이 없습니다.")
    client = mt4.client_for(account.mt4_server)

    await _ensure_created(session, client, account, product, user)
    await _ensure_capital(session, client, account)
    await session.refresh(account, with_for_update=True)
    if account.provision_status != orders.QUEUED:
        return {"skipped": account.provision_status}
    if account.tier == funded.FUNDED:
        await funded.mark_issued(session, account, _now())
    else:
        await orders.mark_issued(session, account)
    return {"mt4_login": account.mt4_login}


@jobs.on_failed(orders.PROVISION_JOB)
async def refund_failed_provision(session: AsyncSession, job: Job, error: str) -> None:
    account = await session.get(TradingAccount, _account_id(job), with_for_update=True, populate_existing=True)
    if account is None:
        return
    first_line = error.strip().splitlines()[0] if error.strip() else "발급 실패"
    await orders.refund_account(session, account, first_line)


@jobs.handler(orders.READ_ONLY_JOB)
async def set_read_only(session: AsyncSession, job: Job) -> dict | None:
    account = await session.get(TradingAccount, _account_id(job), with_for_update=True)
    if account is None:
        raise jobs.PermanentJobError("계좌가 없습니다.")
    read_only = bool(job.payload.get("read_only"))
    if account.mt4_login is None or account.provision_status != orders.DONE:
        return {"skipped": "not_issued"}
    # 그 사이 계좌 상태가 또 바뀌었으면(예: 시작 직후 취소) 새로 들어온 작업이 맞춘다.
    if read_only != orders.should_be_read_only(account):
        return {"skipped": "stale"}
    await _set_read_only(mt4.client_for(account.mt4_server), account.mt4_login, read_only)
    account.is_read_only = read_only
    return {"mt4_login": account.mt4_login, "read_only": read_only}


async def _set_read_only(client: mt4.Mt4Client, login: int, read_only: bool) -> None:
    """읽기 전용 잠금·해제. 429·503·응답 없음이면 MT4_LOCK_RETRY_SECONDS(5초) 간격으로 몇 번 더 시도한다
    (잠금은 위반 조치의 핵심이라 작업 큐 재시도 30초를 기다리지 않는다, 2026-12-17 사용자 결정)."""
    attempts = max(1, settings.mt4_lock_retry_attempts)
    for attempt in range(1, attempts + 1):
        try:
            await client.set_read_only(login, read_only)
            return
        except mt4.Mt4Error as exc:
            busy = exc.status is None or exc.status in (429, 503)
            if not busy or attempt >= attempts or isinstance(exc, mt4.Mt4NotConfigured):
                raise
            logger.warning(
                "MT4 %s 계좌 %s 읽기 전용 %s 실패(%s) → %s초 뒤 다시 시도 (%s/%s)",
                client.server, login, "잠금" if read_only else "해제", exc, settings.mt4_lock_retry_seconds, attempt, attempts,
            )
            await asyncio.sleep(settings.mt4_lock_retry_seconds)


def is_trade_disabled(exc: mt4.Mt4Error) -> bool:
    return exc.status == 400 and "trade is disabled" in str(exc).lower()


# 전량 청산 때 MT4 주문에 남기는 comment (작업 사유 → 문구). 대회 종료·취소 사유는 "challenge {상태}".
CLOSE_COMMENTS = {
    "max drawdown": "Max Drawdown Violation",
    "daily loss": "Daily Loss Limit Violation",
    "challenge closed": "Challenge Closed",
    "challenge cancelled": "Challenge Cancelled",
}


def close_comment(reason: str | None) -> str:
    reason = (reason or "").strip()
    if reason.lower() in CLOSE_COMMENTS:
        return CLOSE_COMMENTS[reason.lower()]
    return (reason.title() if reason else "Rule Violation")[:60]


def _now() -> datetime:
    return datetime.now(UTC)


async def _close_positions(client: mt4.Mt4Client, account: TradingAccount, login: int, comment: str) -> None:
    """전량 청산. MT4는 읽기 전용 계좌의 주문을 API로도 닫지 못한다 (400 "Trade is disabled").
    이미 잠겨 있으면(지난 시도·대회 종료 잠금 등) 잠깐 풀고 청산한 뒤 다시 잠근다 (청산이 실패해도 다시 잠근다)."""
    try:
        await client.close_all(login, comment)
    except mt4.Mt4Error as exc:
        if not is_trade_disabled(exc):
            raise
        logger.info("MT4 %s 계좌 %s가 잠겨 있어 잠깐 풀고 청산합니다", account.mt4_server, login)
        try:
            await client.set_read_only(login, False)
            await client.close_all(login, comment)
        finally:
            await _set_read_only(client, login, True)


async def _lock_and_retry_later(
    session: AsyncSession, job: Job, account: TradingAccount, client: mt4.Mt4Client, now: datetime, reason: Exception
) -> None:
    """청산이 안 됐을 때: 먼저 읽기 전용으로 잠그고(장이 닫혀 있어도 된다) 다음 시도 시각을 정해 RetryAt을 던진다.

    다음 시도 = 장이 닫혀 있으면 다음 장 시작(MT4 서버 01:05), 열려 있으면 5분 간격 2시간 뒤 다음 장 (market_hours).
    MT4_CLOSE_GIVE_UP_DAYS(기본 5일)를 넘기면 FAILED로 끝낸다 → 대시보드 '청산 실패 계좌'.
    """
    login = account.mt4_login
    await _set_read_only(client, login, True)
    account.is_read_only = True
    await session.commit()
    closures = await challenge_svc.active_holidays(session)
    retry_at = market_hours.close_retry_at(now, job.created_at, closures)
    if retry_at > _give_up_at(job):
        raise jobs.PermanentJobError(
            f"{settings.mt4_close_give_up_days}일 안에 청산하지 못했습니다 (계좌는 읽기 전용): {reason}"
        )
    logger.info(
        "MT4 %s 계좌 %s 청산 실패 → 읽기 전용으로 잠금, 다음 시도 %s UTC (%s)",
        account.mt4_server, login, f"{retry_at:%Y-%m-%d %H:%M}", reason,
    )
    raise jobs.RetryAt(f"청산 실패, 읽기 전용으로 잠금: {reason}", retry_at)


def _give_up_at(job: Job) -> datetime:
    return job.created_at + timedelta(days=settings.mt4_close_give_up_days)


@jobs.handler(orders.CLOSE_ALL_JOB)
async def close_all_and_lock(session: AsyncSession, job: Job) -> dict | None:
    """전량 청산 + 읽기 전용 (2026-12-11 사용자 결정 순서).

    1) 청산 시도  2) 결과와 상관없이 읽기 전용  3) 청산이 안 됐으면 다음 시도 예약 (장이 닫힌 동안은 시도하지 않음).
    """
    account = await session.get(TradingAccount, _account_id(job), with_for_update=True)
    if account is None:
        raise jobs.PermanentJobError("계좌가 없습니다.")
    if account.mt4_login is None or account.provision_status != orders.DONE:
        return {"skipped": "not_issued"}
    if not orders.should_be_read_only(account):
        # 그 사이 거래 가능 상태로 돌아왔으면(예: 하루 정지 해제) 청산하지 않는다.
        return {"skipped": "stale"}
    now = _now()
    if now > _give_up_at(job):
        raise jobs.PermanentJobError(f"{settings.mt4_close_give_up_days}일 안에 청산하지 못했습니다.")
    client = mt4.client_for(account.mt4_server)
    login = account.mt4_login
    comment = close_comment(job.payload.get("reason"))
    try:
        await _close_positions(client, account, login, comment)
    except mt4.Mt4Error as exc:
        if exc.status == 404:
            raise jobs.PermanentJobError(f"MT4에 계좌가 없습니다: {exc}") from exc
        await _lock_and_retry_later(session, job, account, client, now, exc)
    except Exception as exc:  # 타임아웃·연결 오류 등도 먼저 잠그고 다시 시도한다
        await _lock_and_retry_later(session, job, account, client, now, exc)
    await _set_read_only(client, login, True)
    account.is_read_only = True
    await session.commit()
    await session.refresh(account, with_for_update=True)
    # 청산과 잠금 사이에 새로 연 주문이 있으면 다음 시도에서 다시 청산한다.
    left = await client.open_orders(login)
    if left:
        await _lock_and_retry_later(
            session, job, account, client, now, RuntimeError(f"청산 후에도 열린 주문 {len(left)}개")
        )
    return {"mt4_login": account.mt4_login, "closed": True}


async def _mail_context(session: AsyncSession, account: TradingAccount) -> tuple[User | None, Challenge | None]:
    user = await session.get(User, account.user_id)
    challenge = await session.get(Challenge, account.challenge_id) if account.challenge_id else None
    return user, challenge


@jobs.handler(orders.VIOLATION_MAIL_JOB)
async def send_violation_mail(session: AsyncSession, job: Job) -> dict | None:
    account = await session.get(TradingAccount, _account_id(job))
    if account is None:
        return {"skipped": True}
    user, _ = await _mail_context(session, account)
    if user is None:
        return {"skipped": True}
    ko = (user.locale or "en").startswith("ko")
    message = job.payload.get("message_ko" if ko else "message_en") or ""
    sent = await notify.to_user(
        session, get_email_sender(), user, "account_violated",
        {
            "account_type": account.tier.title(), "mt4_login": account.mt4_login,
            "message": message, "rule_key": job.payload.get("rule_key", ""),
        },
        meta={"account_id": str(account.id)},
    )
    return {"sent": sent}


@jobs.handler(orders.RESULT_MAIL_JOB)
async def send_result_mail(session: AsyncSession, job: Job) -> dict | None:
    account = await session.get(TradingAccount, _account_id(job))
    if account is None or account.status not in ("PASSED", "FAILED"):
        return {"skipped": True}
    if account.status != job.payload.get("result"):
        return {"skipped": "stale"}  # 그 사이 다시 판정되어 결과가 바뀌었다
    user, challenge = await _mail_context(session, account)
    if user is None:
        return {"skipped": True}
    template = "challenge_passed" if account.status == "PASSED" else "challenge_failed"
    sent = await notify.to_user(
        session, get_email_sender(), user, template,
        {
            "challenge_name": challenge.name if challenge else "",
            "mt4_login": account.mt4_login,
            "start_date": account.start_at.strftime("%Y-%m-%d %H:%M") if account.start_at else "-",
            "end_date": account.end_at.strftime("%Y-%m-%d %H:%M") if account.end_at else "-",
        },
        meta={"account_id": str(account.id)},
    )
    return {"sent": sent}


@jobs.handler(hedge_review.INFO_REQUEST_MAIL_JOB)
async def send_hedge_info_request_mail(session: AsyncSession, job: Job) -> dict | None:
    """양방향 거래 소명 요청 메일. 그 사이 결정됐으면 보내지 않는다. 요청 내용은 보낼 때의 최신 내용."""
    review = await session.get(HedgeReview, uuid.UUID(job.payload["review_id"]))
    account = await session.get(TradingAccount, _account_id(job))
    if review is None or account is None or review.status != "INFO_REQUESTED":
        return {"skipped": True}
    user, challenge = await _mail_context(session, account)
    if user is None:
        return {"skipped": True}
    sent = await notify.to_user(
        session, get_email_sender(), user, "hedge_info_request",
        {
            "challenge_name": challenge.name if challenge else "",
            "mt4_login": account.mt4_login,
            "message": review.info_request_message or "",
        },
        meta={"account_id": str(account.id), "review_id": str(review.id)},
    )
    return {"sent": sent}


@jobs.handler(hedge_review.VIOLATION_MAIL_JOB)
async def send_hedge_violation_mail(session: AsyncSession, job: Job) -> dict | None:
    """양방향 거래 위반 확정(불합격) 메일. 그 사이 결정을 되돌렸으면 보내지 않는다."""
    review = await session.get(HedgeReview, uuid.UUID(job.payload["review_id"]))
    account = await session.get(TradingAccount, _account_id(job))
    if review is None or account is None or review.status != "CONFIRMED" or account.status != "FAILED":
        return {"skipped": True}
    user, challenge = await _mail_context(session, account)
    if user is None:
        return {"skipped": True}
    sent = await notify.to_user(
        session, get_email_sender(), user, "hedge_violation_confirmed",
        {
            "challenge_name": challenge.name if challenge else "",
            "mt4_login": account.mt4_login,
            "start_date": account.start_at.strftime("%Y-%m-%d %H:%M") if account.start_at else "-",
            "end_date": account.end_at.strftime("%Y-%m-%d %H:%M") if account.end_at else "-",
        },
        meta={"account_id": str(account.id), "review_id": str(review.id)},
    )
    return {"sent": sent}


@jobs.handler(orders.ISSUED_MAIL_JOB)
async def send_account_issued_mail(session: AsyncSession, job: Job) -> dict | None:
    account = await session.get(TradingAccount, _account_id(job))
    if account is None or account.provision_status != orders.DONE or account.password_encrypted is None:
        return {"skipped": True}
    if account.status == "CANCELLED":
        return {"skipped": "cancelled"}  # 메일이 나가기 전에 관리자가 주문을 취소했다
    user = await session.get(User, account.user_id)
    challenge = await session.get(Challenge, account.challenge_id) if account.challenge_id else None
    sent = await notify.to_user(
        session,
        get_email_sender(),
        user,
        "challenge_account_issued",
        {
            "mt4_login": account.mt4_login,
            "mt4_password": decrypt_text(account.password_encrypted),
            "mt4_server": mt4.server_name(account.mt4_server),
            "challenge_name": challenge.name if challenge else "",
            "start_date": account.start_at.strftime("%Y-%m-%d %H:%M") if account.start_at else "-",
            "end_date": account.end_at.strftime("%Y-%m-%d %H:%M") if account.end_at else "-",
        },
        meta={"account_id": str(account.id)},
    )
    return {"sent": sent}


@jobs.handler(orders.ORDER_RESULT_MAIL_JOB)
async def send_order_result_mail(session: AsyncSession, job: Job) -> dict | None:
    """주문의 계좌 발급이 모두 끝난 뒤: 발급된 계좌가 있으면 구매 완료, 환불된 계좌가 있으면 발급 실패·환불 안내."""
    order = await session.get(ChallengeOrder, str(job.payload.get("order_id") or ""))
    if order is None or order.status not in (orders.COMPLETED, orders.REFUNDED):
        return {"skipped": True}
    user = await session.get(User, order.user_id)
    if user is None:
        return {"skipped": True}
    challenge = await session.get(Challenge, order.challenge_id)
    name = challenge.name if challenge else order.product_name
    sender = get_email_sender()
    result: dict = {}
    if order.issued_quantity > 0:
        result["applied"] = await notify.to_user(
            session, sender, user, "challenge_applied",
            {
                "challenge_name": name,
                "quantity": order.issued_quantity,
                "amount": notify.amount_text(order.total_price - order.refunded_amount),
            },
            meta={"order_id": order.id},
        )
    # 관리자가 취소한 계좌(provision_status = DONE)는 여기서 빼고 취소 메일로 따로 안내한다.
    accounts = (await orders.order_accounts(session, [order.id])).get(order.id, [])
    failed = [a for a in accounts if a.provision_status == "FAILED"]
    if failed:
        result["refunded"] = await notify.to_user(
            session, sender, user, "challenge_order_refunded",
            {
                "challenge_name": name,
                "quantity": len(failed),
                "amount": notify.amount_text(sum((a.unit_price for a in failed), Decimal(0))),
            },
            meta={"order_id": order.id},
        )
    return result


@jobs.handler(orders.ORDER_CANCELLED_MAIL_JOB)
async def send_order_cancelled_mail(session: AsyncSession, job: Job) -> dict | None:
    """관리자가 대회 시작 전 주문을 취소·환불했을 때. 수량·금액은 그때 취소한 계좌 기준."""
    order = await session.get(ChallengeOrder, str(job.payload.get("order_id") or ""))
    user = await session.get(User, order.user_id) if order else None
    if order is None or user is None:
        return {"skipped": True}
    challenge = await session.get(Challenge, order.challenge_id)
    logins = job.payload.get("mt4_logins") or []
    sent = await notify.to_user(
        session, get_email_sender(), user, "challenge_order_cancelled",
        {
            "order_id": order.id,
            "challenge_name": challenge.name if challenge else order.product_name,
            "quantity": job.payload.get("quantity"),
            "mt4_logins": ", ".join(str(login) for login in logins),
            "amount": notify.amount_text(job.payload.get("amount")),
        },
        meta={"order_id": order.id},
    )
    return {"sent": sent}


@jobs.handler(funded.ISSUED_MAIL_JOB)
async def send_funded_issued_mail(session: AsyncSession, job: Job) -> dict | None:
    account = await session.get(TradingAccount, _account_id(job))
    if account is None or account.provision_status != orders.DONE or account.password_encrypted is None:
        return {"skipped": True}
    user = await session.get(User, account.user_id)
    product = await session.get(Product, account.product_id)
    sent = await notify.to_user(
        session,
        get_email_sender(),
        user,
        "funding_account_issued",
        {
            "mt4_login": account.mt4_login,
            "mt4_password": decrypt_text(account.password_encrypted),
            "mt4_server": mt4.server_name(account.mt4_server),
            "funding_name": product.name if product else "",
            "start_date": account.start_at.strftime("%Y-%m-%d %H:%M") if account.start_at else "-",
            "end_date": "",
        },
        meta={"account_id": str(account.id)},
    )
    return {"sent": sent}
