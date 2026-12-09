from __future__ import annotations

import pytest

from app.models.event import Event
from app.models.kiosk import Kiosk
from app.models.room import Room


class TestRoomModel:
    """Test Room SQLAlchemy model fields and constraints."""

    def test_room_model_has_required_fields(self):
        """Room model has id, name, external_room_id, is_active, created_at, updated_at."""
        assert hasattr(Room, "id")
        assert hasattr(Room, "name")
        assert hasattr(Room, "external_room_id")
        assert hasattr(Room, "is_active")
        assert hasattr(Room, "created_at")
        assert hasattr(Room, "updated_at")


class TestEventModel:
    """Test Event SQLAlchemy model has new fields."""

    def test_event_model_has_room_and_external_fields(self):
        """Event model has room_id and external_event_id fields."""
        assert hasattr(Event, "room_id")
        assert hasattr(Event, "external_event_id")


class TestKioskModel:
    """Test Kiosk SQLAlchemy model has new room_id field."""

    def test_kiosk_model_has_room_field(self):
        """Kiosk model has room_id field."""
        assert hasattr(Kiosk, "room_id")