from __future__ import annotations

import uuid
from typing import TYPE_CHECKING

from sqlalchemy import ForeignKey, Index, Unicode, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.types import GUID
from app.models.base import Base, TimestampMixin

if TYPE_CHECKING:
    from app.models.event import Event
    from app.models.visitor import Visitor


class EventParticipant(TimestampMixin, Base):
    __tablename__ = "event_participants"
    __table_args__ = (
        UniqueConstraint("event_id", "visitor_id", name="uq_event_participants_event_visitor"),
        Index("ix_event_participants_event_id", "event_id"),
        Index("ix_event_participants_visitor_id", "visitor_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=uuid.uuid4)
    event_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("events.id", ondelete="CASCADE"), nullable=False
    )
    visitor_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("visitors.id", ondelete="CASCADE"), nullable=False
    )
    role_label: Mapped[str | None] = mapped_column(Unicode(100), nullable=True)
    external_participant_id: Mapped[str | None] = mapped_column(Unicode(255), nullable=True)

    event: Mapped["Event"] = relationship(back_populates="participants", lazy="noload")
    visitor: Mapped["Visitor"] = relationship(lazy="joined")
