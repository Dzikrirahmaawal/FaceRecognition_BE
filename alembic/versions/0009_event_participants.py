"""Add event_participants roster table.

Revision ID: 0009_event_participants
Revises: f2058bbfb319
Create Date: 2026-12-09
"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import mssql

revision: str = "0009_event_participants"
down_revision: Union[str, None] = "f2058bbfb319"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _guid():
    bind = op.get_bind()
    if bind.dialect.name == "mssql":
        return mssql.UNIQUEIDENTIFIER()
    return sa.CHAR(36)


def _nvarchar(length: int):
    bind = op.get_bind()
    if bind.dialect.name == "mssql":
        return mssql.NVARCHAR(length=length)
    return sa.String(length)


def _datetime():
    bind = op.get_bind()
    if bind.dialect.name == "mssql":
        return mssql.DATETIMEOFFSET()
    return sa.DateTime(timezone=True)


def upgrade() -> None:
    op.create_table(
        "event_participants",
        sa.Column("id", _guid(), primary_key=True, nullable=False),
        sa.Column("event_id", _guid(), sa.ForeignKey("events.id", ondelete="CASCADE"), nullable=False),
        sa.Column("visitor_id", _guid(), sa.ForeignKey("visitors.id", ondelete="CASCADE"), nullable=False),
        sa.Column("role_label", _nvarchar(100), nullable=True),
        sa.Column("external_participant_id", _nvarchar(255), nullable=True),
        sa.Column("created_at", _datetime(), nullable=False),
        sa.Column("updated_at", _datetime(), nullable=False),
        sa.UniqueConstraint("event_id", "visitor_id", name="uq_event_participants_event_visitor"),
    )
    op.create_index("ix_event_participants_event_id", "event_participants", ["event_id"])
    op.create_index("ix_event_participants_visitor_id", "event_participants", ["visitor_id"])
    bind = op.get_bind()
    if bind.dialect.name == "mssql":
        op.create_index(
            "uq_event_participants_external_id_not_null",
            "event_participants",
            ["external_participant_id"],
            unique=True,
            mssql_where=sa.text("external_participant_id IS NOT NULL"),
        )
    else:
        op.create_index(
            "uq_event_participants_external_id_not_null",
            "event_participants",
            ["external_participant_id"],
            unique=True,
            sqlite_where=sa.text("external_participant_id IS NOT NULL"),
        )


def downgrade() -> None:
    op.drop_index("uq_event_participants_external_id_not_null", table_name="event_participants")
    op.drop_index("ix_event_participants_visitor_id", table_name="event_participants")
    op.drop_index("ix_event_participants_event_id", table_name="event_participants")
    op.drop_table("event_participants")
