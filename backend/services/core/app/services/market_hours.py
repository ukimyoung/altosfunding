"""MT4 장 시간 판단 — 전량 청산 재시도 시각 계산용 (2026-12-11 사용자 결정).

MT4 서버 자정(거래일 마감) 직후에는 금(XAUUSD)·미국 지수(UScash1) 같은 상품이 약 1시간 동안 거래를 받지 않고,
주말에는 모든 상품이 닫힌다. 이때 청산하면 MT4가 400 "Failed to close open orders"를 돌려준다.
그래서 장이 닫힌 동안은 다시 시도하지 않고 다음 장 시작(서버 시각 MT4_MARKET_OPEN_TIME, 기본 01:05)으로 미룬다.

장이 닫힌 시간 (MT4 서버 시각 = MT4_SERVER_TIMEZONE)
- 매일 00:00 ~ 장 시작 시각 (일일 휴식)
- 토요일·일요일 전체 (금요일 거래일이 서버 토요일 0시에 끝나고 월요일 장 시작에 다시 열린다)
- 백오피스 '휴장일'에 등록된 기간 (core.holidays, UTC)
"""

from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from app.config import settings

# 휴장 기간 [시작, 종료) 목록 (UTC) — challenge.active_holidays()와 같은 모양
Closures = list[tuple[datetime, datetime]]


def server_zone() -> ZoneInfo:
    try:
        return ZoneInfo(settings.mt4_server_timezone or "UTC")
    except (ZoneInfoNotFoundError, ValueError):
        return ZoneInfo("UTC")


def open_time() -> time:
    """장 시작 시각 (MT4 서버 시각). 설정이 잘못되면 01:05."""
    try:
        hour, minute = (int(x) for x in (settings.mt4_market_open_time or "01:05").split(":")[:2])
        return time(hour, minute)
    except ValueError:
        return time(1, 5)


def _open_at(day: date) -> datetime:
    return datetime.combine(day, open_time(), tzinfo=server_zone()).astimezone(UTC)


def _in_closure(value: datetime, closures: Closures) -> bool:
    return any(start <= value < end for start, end in closures)


def is_closed(now: datetime, closures: Closures = ()) -> bool:
    """now에 장이 닫혀 있는가 (일일 휴식·주말·등록된 휴장 기간)."""
    local = now.astimezone(server_zone())
    if local.weekday() >= 5 or local.time() < open_time():
        return True
    return _in_closure(now, list(closures))


def last_open(now: datetime) -> datetime:
    """now 이전(같거나 앞)의 가장 최근 평일 장 시작 시각 (UTC). 휴장 기간은 보지 않는다."""
    day = now.astimezone(server_zone()).date()
    for _ in range(14):
        at = _open_at(day)
        if day.weekday() < 5 and at <= now:
            return at
        day -= timedelta(days=1)
    return now


def next_open(now: datetime, closures: Closures = ()) -> datetime:
    """now 뒤의 다음 장 시작 시각 (UTC). 주말·휴장 기간에 걸리는 날은 건너뛴다."""
    day = now.astimezone(server_zone()).date()
    for _ in range(400):
        at = _open_at(day)
        if at > now and day.weekday() < 5 and not _in_closure(at, list(closures)):
            return at
        day += timedelta(days=1)
    return now + timedelta(days=1)


def close_retry_at(now: datetime, since: datetime, closures: Closures = ()) -> datetime:
    """청산이 실패했을 때 다음 시도 시각.

    - 장이 닫혀 있으면 → 다음 장 시작.
    - 장이 열려 있으면 → 이번 장에서 처음 시도한 때(장 시작과 작업 생성 중 늦은 쪽)부터
      MT4_CLOSE_RETRY_WINDOW_SECONDS(기본 2시간) 동안 MT4_CLOSE_RETRY_INTERVAL_SECONDS(기본 5분) 간격,
      그 시간이 지나면 다음 장 시작.
    """
    if is_closed(now, closures):
        return next_open(now, closures)
    streak_start = max(last_open(now), since)
    if now - streak_start < timedelta(seconds=settings.mt4_close_retry_window_seconds):
        return now + timedelta(seconds=settings.mt4_close_retry_interval_seconds)
    return next_open(now, closures)
