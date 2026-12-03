from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, CheckConstraint, func, Unicode
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.types import GUID
from app.models.base import Base, TimestampMixin


class Room(TimestampMixin, Base):
    __tablename__ = "rooms"

    id: Mapped[uuid.UUID] = mapped_column(
        GUID(), primary_key=True, default=uuid.uuid4
    )
    name: Mapped[str] = mapped_column(
        Unicode(200), nullable=False, unique=True
    )
    external_room_id: Mapped[str | None] = mapped_column(
        Unicode(255), nullable=True
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True
    )

    __table_args__ = (
        CheckConstraint(
            func.length(name) > 0, name="name_nonempty"
        ),
    )

    events: Mapped[list["Event"]] = relationship(
        back_populates="room", lazy="noload"
    )
    kiosk: Mapped["Kiosk | None"] = relationship(
        back_populates="room", lazy="noload"
    )