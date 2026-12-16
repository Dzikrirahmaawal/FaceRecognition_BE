from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, Field, StrictBool

from app.schemas.common import ORMModel


class KioskCreate(BaseModel):
    kiosk_code: str = Field(min_length=1, max_length=30)
    device_name: str = Field(min_length=1, max_length=150)
    location: str | None = Field(default=None, max_length=150)


class KioskStatusUpdate(BaseModel):
    is_active: bool


class KioskSettings(BaseModel):
    """Persisted kiosk settings (read model)."""
    match_threshold: float
    liveness_enabled: bool
    auto_reset_seconds: int


class KioskSettingsUpdate(BaseModel):
    """Partial update of kiosk settings. All fields are optional.

    Validation constraints:
    - match_threshold: numeric, 0 < value <= 1 (existing similarity range)
    - liveness_enabled: boolean
    - auto_reset_seconds: integer, 1 <= value <= 3600
    """
    match_threshold: float | None = Field(default=None, gt=0.0, le=1.0)
    liveness_enabled: StrictBool | None = None
    auto_reset_seconds: int | None = Field(default=None, ge=1, le=3600)


class KioskOut(ORMModel):
    id: uuid.UUID
    kiosk_code: str
    device_name: str
    location: str | None = None
    is_active: bool
    last_seen_at: datetime | None = None
    created_at: datetime
    updated_at: datetime
    # Device metadata (optional, backward compatible)
    device_type: str | None = None
    # Kiosk settings (persisted)
    match_threshold: float = 0.60
    liveness_enabled: bool = True
    auto_reset_seconds: int = 30


class KioskCreated(KioskOut):
    device_token: str = Field(description="Returned only once at creation. Store it securely in the kiosk.")
