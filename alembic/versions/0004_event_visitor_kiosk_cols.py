"""Add event capacity, visitor photo url, and kiosk settings columns.

Revision ID: 0004_event_visitor_kiosk_cols
Revises: 0003_events_and_event_attendance
Create Date: 2026-11-25
"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import mssql

revision: str = "0004_event_visitor_kiosk_cols"
down_revision: Union[str, None] = "0003_events_and_event_attendance"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _is_mssql() -> bool:
    return op.get_bind().dialect.name == "mssql"


def _int_type():
    return mssql.INTEGER() if _is_mssql() else sa.Integer()


def _float_type():
    return mssql.FLOAT() if _is_mssql() else sa.Float()


def _nvarchar(length: int):
    return mssql.NVARCHAR(length=length) if _is_mssql() else sa.String(length)


def _bit_type():
    return mssql.BIT() if _is_mssql() else sa.Boolean()


def upgrade() -> None:
    op.add_column(
        "events",
        sa.Column("capacity", _int_type(), nullable=False, server_default=sa.text("80")),
    )
    op.add_column(
        "visitors",
        sa.Column("photo_url", _nvarchar(500), nullable=True),
    )
    op.add_column(
        "kiosks",
        sa.Column("match_threshold", _float_type(), nullable=False, server_default=sa.text("0.60")),
    )
    op.add_column(
        "kiosks",
        sa.Column("auto_reset_seconds", _int_type(), nullable=False, server_default=sa.text("30")),
    )
    op.add_column(
        "kiosks",
        sa.Column("allowed_rooms", _nvarchar(500), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("kiosks", "allowed_rooms")
    op.drop_column("kiosks", "auto_reset_seconds")
    op.drop_column("kiosks", "match_threshold")
    op.drop_column("visitors", "photo_url")
    op.drop_column("events", "capacity")
