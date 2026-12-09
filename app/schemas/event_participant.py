from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, Field

from app.schemas.common import ORMModel
from app.schemas.visitor import VisitorSummary


class EventParticipantCreate(BaseModel):
    visitor_id: uuid.UUID | None = None
    nik: str | None = Field(default=None, min_length=1, max_length=32)
    full_name: str | None = Field(default=None, min_length=1, max_length=150)
    company_name: str | None = Field(default=None, max_length=150)
    job_title: str | None = Field(default=None, max_length=150)
    department: str | None = Field(default=None, max_length=150)
    role_label: str | None = Field(default=None, max_length=100)
    external_participant_id: str | None = Field(default=None, max_length=255)


class EventParticipantOut(ORMModel):
    id: uuid.UUID
    event_id: uuid.UUID
    visitor_id: uuid.UUID
    role_label: str | None = None
    external_participant_id: str | None = None
    visitor: VisitorSummary | None = None
    created_at: datetime
    updated_at: datetime
