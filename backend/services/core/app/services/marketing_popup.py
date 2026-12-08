"""마케팅 팝업 (백오피스 '운영 관리 > 마케팅 팝업 관리', 웹 홈·새 챌린지 시작 화면 팝업).

기존 서버 marketing_popups와 같은 동작에 게시 기간(start_at·end_at)과 언어(language)를 더했다 (2026-12-08 사용자 결정).
- 웹에 나가는 조건: status=PUBLISHED, 노출 위치가 같거나 ALL, 언어가 같거나 ALL, 지금이 게시 기간 안.
- 정렬: display_order 오름차순, 같으면 최근 등록 먼저 (기존과 같음).
- 이미지는 등록 때만 받는다. 수정 때 이미지는 바꾸지 않는다 (기존과 같음, 바꾸려면 삭제 후 다시 등록).
"""

import uuid
from datetime import UTC, datetime
from urllib.parse import urlparse

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.errors import AppError
from app.models import MarketingPopup, UploadedFile, User
from app.services import files

LOCATIONS = ("BEFORE_LOGIN", "AFTER_LOGIN", "ALL")
LANGUAGES = ("ALL", "en", "ko")
STATUSES = ("PUBLISHED", "DRAFT")
_UNSET = object()


def _now() -> datetime:
    return datetime.now(UTC)


def check_landing_url(value: str | None) -> str | None:
    value = (value or "").strip()
    if not value:
        return None
    if len(value) > 500:
        raise AppError(422, "invalid_landing_url", "랜딩 URL은 500자 이하로 입력해주세요.")
    parsed = urlparse(value)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise AppError(422, "invalid_landing_url", "랜딩 URL은 http 또는 https 주소여야 합니다.")
    return value


def check_title(value: str) -> str:
    value = (value or "").strip()
    if not value or len(value) > 100:
        raise AppError(422, "invalid_title", "제목은 1~100자로 입력해주세요.")
    return value


def check_period(start_at: datetime | None, end_at: datetime | None) -> None:
    for v in (start_at, end_at):
        if v is not None and v.tzinfo is None:
            raise AppError(422, "invalid_period", "게시 기간은 시간대(예: +09:00)를 포함해야 합니다.")
    if start_at and end_at and start_at >= end_at:
        raise AppError(422, "invalid_period", "게시 종료 시각은 시작 시각보다 뒤여야 합니다.")


def display_state(popup: MarketingPopup, now: datetime | None = None) -> str:
    """화면 표시용 상태. DRAFT=비공개, SCHEDULED=게시 예정, EXPIRED=기간 지남, ACTIVE=지금 웹에 보임."""
    if popup.status != "PUBLISHED":
        return "DRAFT"
    now = now or _now()
    if popup.start_at and now < popup.start_at:
        return "SCHEDULED"
    if popup.end_at and now >= popup.end_at:
        return "EXPIRED"
    return "ACTIVE"


def to_out(popup: MarketingPopup, base_url: str, now: datetime | None = None) -> dict:
    return {
        "id": popup.id,
        "title": popup.title,
        "image_url": f"{base_url}/api/v1/files/{popup.image_file_id}",
        "landing_url": popup.landing_url,
        "exposure_location": popup.exposure_location,
        "language": popup.language,
        "status": popup.status,
        "display_order": popup.display_order,
        "start_at": popup.start_at,
        "end_at": popup.end_at,
        "display_state": display_state(popup, now),
        "created_at": popup.created_at,
        "updated_at": popup.updated_at,
    }


async def list_admin(session: AsyncSession) -> list[MarketingPopup]:
    rows = await session.scalars(
        select(MarketingPopup).order_by(MarketingPopup.display_order.asc(), MarketingPopup.created_at.desc(), MarketingPopup.id.desc())
    )
    return list(rows)


async def list_active(session: AsyncSession, location: str, language: str) -> list[MarketingPopup]:
    now = _now()
    rows = await session.scalars(
        select(MarketingPopup)
        .where(
            MarketingPopup.status == "PUBLISHED",
            MarketingPopup.exposure_location.in_([location, "ALL"]),
            MarketingPopup.language.in_([language, "ALL"]),
            or_(MarketingPopup.start_at.is_(None), MarketingPopup.start_at <= now),
            or_(MarketingPopup.end_at.is_(None), MarketingPopup.end_at > now),
        )
        .order_by(MarketingPopup.display_order.asc(), MarketingPopup.created_at.desc(), MarketingPopup.id.desc())
    )
    return list(rows)


async def _get(session: AsyncSession, popup_id: int) -> MarketingPopup:
    popup = await session.get(MarketingPopup, popup_id)
    if popup is None:
        raise AppError(404, "popup_not_found", "팝업을 찾을 수 없습니다.")
    return popup


async def create(
    session: AsyncSession,
    admin: User,
    *,
    title: str,
    image_name: str,
    image_data: bytes,
    landing_url: str | None,
    exposure_location: str,
    language: str,
    status: str,
    display_order: int,
    start_at: datetime | None,
    end_at: datetime | None,
) -> MarketingPopup:
    title = check_title(title)
    landing_url = check_landing_url(landing_url)
    check_period(start_at, end_at)
    if files.detect_image_type(image_data or b"") not in ("image/png", "image/jpeg"):
        raise AppError(415, "unsupported_file_type", "JPG, PNG 이미지만 올릴 수 있습니다.")
    saved = await files.save_image(
        session, filename=image_name, data=image_data, ref_domain="marketing_popup", ref_id=None, admin_id=admin.id
    )
    popup = MarketingPopup(
        title=title,
        image_file_id=saved.id,
        landing_url=landing_url,
        exposure_location=exposure_location,
        language=language,
        status=status,
        display_order=display_order,
        start_at=start_at,
        end_at=end_at,
        created_by=admin.id,
    )
    session.add(popup)
    await session.flush()
    saved.ref_id = str(popup.id)
    await session.refresh(popup)
    return popup


async def update(session: AsyncSession, admin: User, popup_id: int, changes: dict) -> MarketingPopup:
    """changes에 들어 있는 항목만 바꾼다. start_at·end_at에 null을 보내면 그 제한을 없앤다."""
    popup = await _get(session, popup_id)
    if "title" in changes and changes["title"] is not None:
        popup.title = check_title(changes["title"])
    if "landing_url" in changes:
        popup.landing_url = check_landing_url(changes["landing_url"])
    for key in ("exposure_location", "language", "status", "display_order"):
        if changes.get(key) is not None:
            setattr(popup, key, changes[key])
    start_at = changes["start_at"] if "start_at" in changes else popup.start_at
    end_at = changes["end_at"] if "end_at" in changes else popup.end_at
    check_period(start_at, end_at)
    popup.start_at, popup.end_at = start_at, end_at
    popup.updated_by = admin.id
    popup.updated_at = _now()
    await session.flush()
    await session.refresh(popup)
    return popup


async def reorder(session: AsyncSession, admin: User, items: list[tuple[int, int]]) -> None:
    """[(id, display_order)]. 없는 id는 건너뛴다 (기존과 같음)."""
    if not items:
        return
    rows = await session.scalars(select(MarketingPopup).where(MarketingPopup.id.in_([i for i, _ in items])))
    by_id = {p.id: p for p in rows}
    now = _now()
    for popup_id, order in items:
        popup = by_id.get(popup_id)
        if popup is not None and popup.display_order != order:
            popup.display_order = order
            popup.updated_by = admin.id
            popup.updated_at = now
    await session.flush()


async def delete(session: AsyncSession, popup_id: int) -> None:
    """팝업과 그 이미지 파일을 함께 지운다."""
    popup = await _get(session, popup_id)
    file_id: uuid.UUID = popup.image_file_id
    await session.delete(popup)
    await session.flush()
    image = await session.get(UploadedFile, file_id)
    if image is not None:
        await session.delete(image)
        await session.flush()
