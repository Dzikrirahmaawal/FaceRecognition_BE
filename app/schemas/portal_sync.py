from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


class PortalMeetingBookingUpsert(BaseModel):
    external_event_id: str = Field(min_length=1, max_length=255)
    name: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=1000)
    location: str | None = Field(default=None, max_length=200)
    room_name: str = Field(min_length=1, max_length=200)
    external_room_id: str | None = Field(default=None, max_length=255)
    starts_at: datetime
    ends_at: datetime
    capacity: int = Field(default=80, ge=1, le=5000)
    is_active: bool = True


class PortalMeetingBookingOut(BaseModel):
    event_id: str
    room_id: str
    external_event_id: str
    name: str
    is_active: bool
