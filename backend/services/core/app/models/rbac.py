"""백오피스 관리자 역할·권한·감사 로그 (RBAC). 테이블 정의는 supabase/migrations/20261206010000_core_admin_rbac.sql."""

import uuid
from datetime import datetime

from sqlalchemy import BigInteger, ForeignKey, Identity, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class AdminPermission(Base):
    __tablename__ = "admin_permissions"

    key: Mapped[str] = mapped_column(primary_key=True)
    resource: Mapped[str]
    action: Mapped[str]
    label: Mapped[str]
    is_sensitive: Mapped[bool] = mapped_column(server_default="false")
    sort: Mapped[int] = mapped_column(server_default="0")


class AdminRole(Base):
    __tablename__ = "admin_roles"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, server_default=func.gen_random_uuid())
    code: Mapped[str | None]
    name: Mapped[str]
    description: Mapped[str | None]
    is_system: Mapped[bool] = mapped_column(server_default="false")
    is_active: Mapped[bool] = mapped_column(server_default="true")
    version: Mapped[int] = mapped_column(server_default="1")
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now())


class AdminRolePermission(Base):
    __tablename__ = "admin_role_permissions"

    role_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("core.admin_roles.id", ondelete="CASCADE"), primary_key=True
    )
    permission_key: Mapped[str] = mapped_column(ForeignKey("core.admin_permissions.key"), primary_key=True)


class AdminUserRole(Base):
    __tablename__ = "admin_user_roles"

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("core.users.id", ondelete="CASCADE"), primary_key=True
    )
    role_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("core.admin_roles.id"))
    granted_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    granted_at: Mapped[datetime] = mapped_column(server_default=func.now())


class AdminRoleHistory(Base):
    __tablename__ = "admin_role_history"

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    role_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    target_user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    event: Mapped[str]
    actor_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    added: Mapped[dict | None] = mapped_column(JSONB)
    removed: Mapped[dict | None] = mapped_column(JSONB)
    before: Mapped[dict | None] = mapped_column(JSONB)
    after: Mapped[dict | None] = mapped_column(JSONB)
    reason: Mapped[str | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class AdminAuditLog(Base):
    __tablename__ = "admin_audit_logs"

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    actor_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    role_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    permission_key: Mapped[str | None]
    method: Mapped[str]
    path: Mapped[str]
    target_type: Mapped[str | None]
    target_id: Mapped[str | None]
    result: Mapped[str]
    status_code: Mapped[int | None]
    mode: Mapped[str]
    ip: Mapped[str | None]
    user_agent: Mapped[str | None]
    detail: Mapped[dict | None] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
