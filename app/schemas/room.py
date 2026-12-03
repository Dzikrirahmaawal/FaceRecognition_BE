from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field


class RoomCreate(BaseModel):
    name: str = Field(..., description="Room name, will be trimmed and validated for uniqueness")
    description: Optional[str] = Field(None, max_length=500, description="Optional room description")


class RoomUpdate(BaseModel):
    name: Optional[str] = Field(None, max_length=200, description="Room name, trimmed for update")
    description: Optional[str] = Field(None, max_length=500, description="Optional room description")
    is_active: Optional[bool] = Field(None, description="Set room active/inactive status")


class RoomOut(BaseModel):
    id: str = Field(..., description="Room UUID as string")
    name: str = Field(..., description="Room name")
    external_room_id: Optional[str] = Field(None, max_length=255, description="Cross-system room ID; NULL allowed")
    is_active: bool = Field(..., description="Room active status")
    created_at: str = Field(..., description="Creation timestamp (ISO-8601 UTC)")
    updated_at: str = Field(..., description="Last update timestamp (ISO-8601 UTC)")
    deleted_at: Optional[str] = Field(None, description="Soft delete timestamp (ISO-8601 UTC), NULL if active")


class RoomListItem(BaseModel):
    id: str = Field(..., description="Room UUID as string")
    name: str = Field(..., description="Room name")
    is_active: bool = Field(..., description="Room active status")
    external_room_id: Optional[str] = Field(None, max_length=255, description="Cross-system room ID; NULL allowed")