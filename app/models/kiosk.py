from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Index, Integer, Unicode
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.types import GUID
from app.models.base import Base, TimestampMixin
from app.models.room import Room

if TYPE_CHECKING:
    from app.models.attendance import AttendanceLog


class Kiosk(TimestampMixin, Base):
    __tablename__ = "kiosks"
    __table_args__ = (
        Index("ix_kiosks_is_active", "is_active"),
        Index("ix_kiosks_last_seen_at", "last_seen_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=uuid.uuid4)
    kiosk_code: Mapped[str] = mapped_column(Unicode(30), nullable=False)
    device_name: Mapped[str] = mapped_column(Unicode(150), nullable=False)
    device_token_hash: Mapped[str] = mapped_column(Unicode(64), unique=True, nullable=False)
    location: Mapped[str | None] = mapped_column(Unicode(150), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    room_id: Mapped[uuid.UUID | None] = mapped_column(
        GUID(),
        ForeignKey("rooms.id", ondelete="SET NULL"),
        nullable=True,
    )
    # Kiosk settings (persisted; reused existing DB columns from migration 0004
    # for match_threshold and auto_reset_seconds).
    match_threshold: Mapped[float] = mapped_column(Float, nullable=False, default=0.60)
    auto_reset_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=30)
    liveness_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    # Device metadata (optional; backward compatible with existing records).
    device_type: Mapped[str | None] = mapped_column(Unicode(50), nullable=True)

    room: Mapped["Room | None"] = relationship(
        back_populates="kiosk", lazy="noload"
    )
    attendance_logs: Mapped[list["AttendanceLog"]] = relationship(back_populates="kiosk", lazy="noload")
