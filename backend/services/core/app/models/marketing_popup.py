import uuid
from datetime import datetime

from sqlalchemy import BigInteger, ForeignKey, Identity, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base

_UUID = UUID(as_uuid=True)


class MarketingPopup(Base):
    __tablename__ = "marketing_popups"

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    title: Mapped[str]
    image_file_id: Mapped[uuid.UUID] = mapped_column(_UUID, ForeignKey("core.uploaded_files.id"))
    landing_url: Mapped[str | None]
    exposure_location: Mapped[str]
    language: Mapped[str] = mapped_column(server_default="ALL")
    status: Mapped[str] = mapped_column(server_default="DRAFT")
    display_order: Mapped[int] = mapped_column(server_default="0")
    start_at: Mapped[datetime | None]
    end_at: Mapped[datetime | None]
    created_by: Mapped[uuid.UUID | None] = mapped_column(_UUID, ForeignKey("core.users.id"))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(_UUID, ForeignKey("core.users.id"))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime | None]
