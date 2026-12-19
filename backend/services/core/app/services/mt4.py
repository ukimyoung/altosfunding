"""MT4 API (Tools For Brokers) 클라이언트.

API 명세: /mnt/project-files/api-specs/mt4-demo-swagger.json (demo·live 같음)
- demo 서버: 챌린지·데모 계좌 (MT4_DEMO_BASE_URL, MT4_DEMO_API_KEY)
- live 서버: 펀디드·라이브 계좌 (MT4_LIVE_BASE_URL, MT4_LIVE_API_KEY)

Core API 요청 안에서 부르지 않는다. 계좌 발급·잠금 같은 MT4 호출은 Worker 작업(app.jobs.mt4)에서만 한다.
요청 형식은 기존 서버의 Broker Gateway(altos_funding_broker/app/services/mt4_client.py)와 같다.
"""

import asyncio
import contextlib
import contextvars
import logging
import re
import time
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any

import httpx

from app.config import settings

logger = logging.getLogger(__name__)

DEMO, LIVE = "demo", "live"
# 상품 등급 → MT4 서버
SERVER_OF_TIER = {"CHALLENGE": DEMO, "DEMO": DEMO, "FUNDED": LIVE, "LIVE": LIVE}


class Mt4Error(Exception):
    """MT4 호출 실패. status가 None이면 응답을 받지 못한 것(타임아웃·연결 실패)이다."""

    def __init__(self, operation: str, message: str, status: int | None = None, body: Any = None) -> None:
        self.operation = operation
        self.status = status
        self.body = body
        super().__init__(f"MT4 {operation} 실패 (HTTP {status if status is not None else '-'}): {message}")

    @property
    def no_response(self) -> bool:
        """요청이 MT4에 닿았는지 알 수 없다 (생성·입금이 됐을 수도 있다)."""
        return self.status is None or self.status >= 500


class Mt4NotConfigured(Mt4Error):
    pass


def server_name(server: str) -> str:
    return settings.mt4_live_server_name if server == LIVE else settings.mt4_demo_server_name


def encode_name(name: str) -> str:
    """MT4 서버(Windows, CP949)에 한글 이름이 깨지지 않게 보낸다 (기존 Broker Gateway와 같음)."""
    if not name:
        return name
    try:
        return name.encode("cp949").decode("latin-1")
    except (UnicodeEncodeError, UnicodeDecodeError):
        return name


def _error_text(resp: httpx.Response) -> tuple[str, Any]:
    try:
        body = resp.json()
    except ValueError:
        text = (resp.text or "").strip()[:500]
        return text or resp.reason_phrase, text
    if isinstance(body, dict):
        errors = body.get("errors")
        if isinstance(errors, list) and errors:
            text = "; ".join(str(e.get("message") if isinstance(e, dict) else e) for e in errors)
        else:
            text = str(body.get("message") or body.get("detail") or body.get("title") or body.get("code") or body)
        return text, body
    return str(body), body


def normalize_base_url(url: str) -> str:
    """환경변수에 Swagger 화면 주소(…/index.html, …/swagger)를 넣어도 API 주소(https://호스트)로 맞춘다."""
    url = (url or "").strip().rstrip("/")
    for suffix in ("/index.html", "/swagger/index.html", "/swagger", "/api/mt4", "/api"):
        if url.lower().endswith(suffix):
            url = url[: -len(suffix)].rstrip("/")
    return url


# ── 서버별 호출 속도 제한 (2026-12-17, 마감 직후 demo 429 대책 + 펀디드 계좌 누적 대비) ─────────────────
#
# - 대량 수집(bulk() 안의 호출: 마감 뒤 챌린지 거래 수집, 1분 펀디드 거래 수집)만 서버별 속도
#   (MT4_DEMO_MAX_RPS·MT4_LIVE_MAX_RPS)를 지키고, 서버가 429·503·응답 없음을 주면
#   MT4_DEMO_COOLDOWN_SECONDS·MT4_LIVE_COOLDOWN_SECONDS 동안 쉬었다가 같은 시간 동안 절반 속도로 받는다.
# - 그 밖의 호출(5초 평가금액 감시·잠금·청산·발급·출금 차감·연결 확인)은 기다리지 않고 바로 나간다. 대신 나간 만큼
#   대량 수집의 다음 차례를 뒤로 밀어서 전체 속도에 포함된다 (명령이 먼저). Worker 프로세스마다 따로 센다.

_bulk: contextvars.ContextVar[bool] = contextvars.ContextVar("mt4_bulk", default=False)


@contextlib.contextmanager
def bulk() -> Iterator[None]:
    """이 안의 MT4 호출은 대량 수집으로 보고 서버별 속도 제한·쉬기를 따른다."""
    token = _bulk.set(True)
    try:
        yield
    finally:
        _bulk.reset(token)


@dataclass
class _Throttle:
    next_slot: float = 0.0  # 다음 대량 수집 호출이 나갈 수 있는 시각 (monotonic)
    cooldown_until: float = 0.0
    slow_until: float = 0.0
    last_reason: str = ""


_throttles: dict[str, _Throttle] = {}


def _limits(server: str) -> tuple[float, float]:
    """(초당 호출 수, 쉬는 초). 초당 호출 수가 0이면 제한 없음."""
    if server == LIVE:
        return settings.mt4_live_max_rps, settings.mt4_live_cooldown_seconds
    return settings.mt4_demo_max_rps, settings.mt4_demo_cooldown_seconds


def _throttled(server: str) -> bool:
    return _limits(server)[0] > 0


def throttle_state(server: str = "demo") -> _Throttle:
    return _throttles.setdefault(server, _Throttle())


def reset_throttle() -> None:
    _throttles.clear()


def cooling_down(server: str = "demo") -> bool:
    return throttle_state(server).cooldown_until > time.monotonic()


async def _before_call(server: str) -> None:
    if not _throttled(server):
        return
    t = throttle_state(server)
    interval = 1.0 / _limits(server)[0]
    now = time.monotonic()
    if not _bulk.get():
        # 명령·감시 호출: 기다리지 않는다. 대량 수집의 다음 차례만 뒤로 민다.
        t.next_slot = max(t.next_slot, now) + interval
        return
    if t.cooldown_until > now:
        await asyncio.sleep(t.cooldown_until - now)
        now = time.monotonic()
    if t.slow_until > now:
        interval *= 2
    slot = max(t.next_slot, now)
    t.next_slot = slot + interval
    if slot > now:
        await asyncio.sleep(slot - now)


def _after_call(server: str, status: int | None, operation: str) -> None:
    """429·503·응답 없음이면 그 서버의 대량 수집을 쉬게 한다."""
    if not _throttled(server) or _limits(server)[1] <= 0:
        return
    if status is not None and status not in (429, 503):
        return
    t = throttle_state(server)
    now = time.monotonic()
    pause = _limits(server)[1]
    if t.cooldown_until <= now:
        logger.warning(
            "MT4 %s %s → %s: 대량 수집을 %s초 쉽니다 (감시·잠금·청산은 계속)",
            server, operation, status if status is not None else "응답 없음", int(pause),
        )
    t.cooldown_until = max(t.cooldown_until, now + pause)
    t.slow_until = t.cooldown_until + pause
    t.last_reason = f"{operation} {status if status is not None else '응답 없음'}"


# 장이 닫혀 응답 전체가 실패하는 MT4 오류 문구 (계좌·거래가 없다는 뜻이 아님)
_MARKET_CLOSED = re.compile(r"symbol\s+\S+\s+not\s+found|trade\s+is\s+disabled|market\s+is\s+closed", re.IGNORECASE)


def market_closed_error(text: str | None) -> bool:
    """'Symbol XAUUSD.ao not found'·'Trade is disabled'·'Market is closed' 같은 장 닫힘 오류인가."""
    return bool(text and _MARKET_CLOSED.search(text))


@dataclass
class CreatedAccount:
    login: int


class Mt4Client:
    def __init__(self, server: str, base_url: str, api_key: str, transport: httpx.AsyncBaseTransport | None = None):
        self.server = server
        self.base_url = normalize_base_url(base_url)
        self.api_key = api_key
        self._transport = transport
        self._shared: httpx.AsyncClient | None = None

    async def __aenter__(self) -> "Mt4Client":
        """여러 요청을 한 연결 풀로 보낼 때 (거래 수집처럼 짧은 시간에 많이 부를 때)."""
        self._shared = self._client()
        return self

    async def __aexit__(self, *exc) -> None:
        if self._shared is not None:
            await self._shared.aclose()
            self._shared = None

    def _client(self) -> httpx.AsyncClient:
        if not self.base_url or not self.api_key:
            env = "MT4_LIVE" if self.server == LIVE else "MT4_DEMO"
            raise Mt4NotConfigured("config", f"{env}_BASE_URL·{env}_API_KEY가 설정되지 않았습니다.")
        return httpx.AsyncClient(
            base_url=self.base_url,
            headers={"X-API-KEY": self.api_key, "Accept": "application/json"},
            timeout=settings.mt4_http_timeout_seconds,
            transport=self._transport,
        )

    async def _request(self, operation: str, method: str, path: str, **kwargs) -> httpx.Response:
        await _before_call(self.server)
        try:
            if self._shared is not None:
                resp = await self._send(self._shared, operation, method, path, **kwargs)
            else:
                async with self._client() as client:
                    resp = await self._send(client, operation, method, path, **kwargs)
        except Mt4NotConfigured:
            raise
        except Mt4Error as exc:
            _after_call(self.server, exc.status, operation)
            raise
        _after_call(self.server, resp.status_code, operation)
        return resp

    @staticmethod
    async def _send(client: httpx.AsyncClient, operation: str, method: str, path: str, **kwargs) -> httpx.Response:
        try:
            return await client.request(method, path, **kwargs)
        except httpx.HTTPError as exc:
            raise Mt4Error(operation, f"{type(exc).__name__}: {exc}") from exc

    async def _call(self, operation: str, method: str, path: str, **kwargs) -> Any:
        resp = await self._request(operation, method, path, **kwargs)
        if resp.status_code >= 400:
            text, body = _error_text(resp)
            logger.warning("MT4 %s %s → %s %s", self.server, operation, resp.status_code, text)
            raise Mt4Error(operation, text, resp.status_code, body)
        if not resp.content:
            return None
        try:
            return resp.json()
        except ValueError:
            return resp.text

    async def server_time(self) -> Any:
        """연결 확인용: MT4 서버 시각. 주소가 틀리면 404, API 키가 틀리면 401/403."""
        return await self._call("server_time", "GET", "/api/mt4/server/time")

    async def get_account(self, login: int) -> dict | None:
        """계좌 정보. 없으면 None. (명세상 없는 계좌는 404, 일부 서버는 400을 준다)"""
        resp = await self._request("get_account", "GET", f"/api/mt4/accounts/{login}")
        if resp.status_code == 404:
            return None
        if resp.status_code >= 400:
            text, body = _error_text(resp)
            if resp.status_code == 400 and "not found" in text.lower():
                return None
            raise Mt4Error("get_account", text, resp.status_code, body)
        data = resp.json()
        return data if isinstance(data, dict) else {}

    async def create_account(
        self,
        *,
        login: int,
        name: str,
        group: str,
        leverage: int | None,
        password: str,
        investor_password: str,
        email: str | None,
        comment: str | None,
        pool_start: int,
        pool_end: int,
        read_only: bool,
    ) -> CreatedAccount:
        payload = {
            "login": login,
            "name": encode_name(name),
            "group": group,
            "leverage": leverage,
            "pwd": password,
            "pwdInvestor": investor_password,
            "email": email,
            "comment": comment,
            "accountsPool": {"loginsPoolStart": pool_start, "loginsPoolEnd": pool_end},
            "stateIsReadOnly": read_only,
        }
        if leverage is None:
            # 상품 레버리지를 비워 두면 MT4에 값을 보내지 않는다 (입력값 그대로).
            del payload["leverage"]
        data = await self._call("create_account", "POST", "/api/mt4/accounts/create", json=payload)
        created = int((data or {}).get("login") or 0)
        return CreatedAccount(login=created or login)

    async def balance_operation(self, login: int, value: float, comment: str) -> int | None:
        """잔고 입금(+)·출금(-). MT4 거래 번호(orderId)를 돌려준다."""
        data = await self._call(
            "balance", "POST", f"/api/mt4/accounts/{login}/balance", json={"value": value, "comment": comment}
        )
        order_id = (data or {}).get("orderId") if isinstance(data, dict) else None
        return int(order_id) if order_id else None

    async def set_read_only(self, login: int, read_only: bool) -> None:
        await self._call("readonly", "POST", f"/api/mt4/accounts/{login}/readonly", json={"value": read_only})

    async def all_orders(self, login: int, date_from: str, date_to: str) -> list[dict]:
        """청산 시각이 기간 안인 주문 + 지금 열린 포지션 (명세: 기간은 청산 시각에만 적용).

        기간은 MT4 서버 시각 문자열(YYYY-MM-DDTHH:MM:SS)로 보낸다. 기존 서버와 같이 400·404는 거래 없음으로 본다.
        단, 장이 닫혀 심볼을 못 찾는 400('Symbol XAUUSD.ao not found' 등, 2026-12-18 금요일 장 마감 뒤)은 거래가 있어도
        응답 전체가 실패한 것이라 Mt4Error로 올린다 → 수집 실패로 기록하고 다시 받는다 (빈 거래 내역으로 판정하지 않게).
        """
        resp = await self._request(
            "all_orders", "GET", f"/api/mt4/accounts/{login}/orders/all", params={"dateFrom": date_from, "dateTo": date_to}
        )
        if resp.status_code in (400, 404):
            text, body = _error_text(resp)
            if resp.status_code == 400 and market_closed_error(text):
                logger.info("MT4 %s all_orders login=%s → 400 %s (장 닫힘: 수집 실패로 보고 다시 받음)", self.server, login, text)
                raise Mt4Error("all_orders", text, resp.status_code, body)
            logger.info("MT4 %s all_orders login=%s → %s %s (거래 없음으로 처리)", self.server, login, resp.status_code, text)
            return []
        if resp.status_code >= 400:
            text, body = _error_text(resp)
            raise Mt4Error("all_orders", text, resp.status_code, body)
        data = resp.json() if resp.content else []
        return data if isinstance(data, list) else []

    async def balance(self, login: int) -> dict | None:
        """한 계좌의 잔고·평가금액(balance, equity, margin, marginFree, marginLevel, credit). 없는 계좌는 None."""
        resp = await self._request("get_balance", "GET", f"/api/mt4/accounts/{login}/balance")
        if resp.status_code in (400, 404):
            return None
        if resp.status_code >= 400:
            text, body = _error_text(resp)
            raise Mt4Error("get_balance", text, resp.status_code, body)
        data = resp.json() if resp.content else None
        return data if isinstance(data, dict) else None

    async def balances(self, logins: list[int]) -> list[dict]:
        """여러 계좌의 잔고·평가금액을 한 번에 (MT4 API 캐시). 응답에 없는 계좌는 balance()로 따로 묻는다."""
        data = await self._call("get_balances", "POST", "/api/mt4/accounts/balances", json={"logins": logins})
        items = data.get("balances") if isinstance(data, dict) else data
        return [b for b in items or [] if isinstance(b, dict)]

    async def close_all(self, login: int, comment: str) -> Any:
        """미결 포지션(시장가)과 대기 주문을 모두 청산한다. MT4 API가 열린 주문을 읽고 닫기를 몇 번 반복한다."""
        return await self._call(
            "close_all", "POST", f"/api/mt4/accounts/{login}/orders-pending/close",
            params={"comment": comment, "retryAttempts": 3, "delayBetweenRetryAttemptsMsec": 1000},
        )

    async def open_orders(self, login: int) -> list[dict]:
        """미결 포지션(열린 주문) 목록."""
        data = await self._call("open_orders", "GET", f"/api/mt4/accounts/{login}/orders/open")
        return data if isinstance(data, list) else []


# 테스트에서 모의 MT4 서버(httpx.MockTransport)를 끼워 넣는다.
_transport: httpx.AsyncBaseTransport | None = None


def set_transport(transport: httpx.AsyncBaseTransport | None) -> None:
    global _transport
    _transport = transport


def client_for(server: str) -> Mt4Client:
    if server == LIVE:
        return Mt4Client(LIVE, settings.mt4_live_base_url, settings.mt4_live_api_key, _transport)
    return Mt4Client(DEMO, settings.mt4_demo_base_url, settings.mt4_demo_api_key, _transport)


# ── 생성 거부(400) 분류: 기존 서버 shared/mts_create_errors.py와 같은 기준 ──

DUPLICATE_LOGIN, DUPLICATE_UID, INVALID_NAME, UNKNOWN = "duplicate_login", "duplicate_uid", "invalid_name", "unknown"


def classify_create_rejection(error: Mt4Error) -> str:
    text = f"{error} {error.body}".lower()
    if any(t in text for t in ("name is required", "name required", "invalid name", "empty name", "holder")):
        return INVALID_NAME
    if any(t in text for t in ("duplicate id", "uid already", "identifier already", "duplicate identifier")):
        return DUPLICATE_UID
    if any(
        t in text
        for t in (
            "login already", "duplicate login", "account already", "already exist", "duplicate account",
            "login exists", "account exists",
        )
    ):
        return DUPLICATE_LOGIN
    return UNKNOWN
