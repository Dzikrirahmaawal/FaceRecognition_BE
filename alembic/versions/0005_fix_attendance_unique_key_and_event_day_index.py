"""Fix attendance event_unique_key length and event-day uniqueness scope.

Revision ID: 0005_attendance_fix
Revises: 0004_event_visitor_kiosk_cols
Create Date: 2026-11-25
"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import mssql

revision: str = "0005_attendance_fix"
down_revision: Union[str, None] = "0004_event_visitor_kiosk_cols"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

UNIQUE_VISITOR_EVENT_DAY_NAME = "uq_attendance_logs_visitor_event_day"
EVENT_UNIQUE_KEY_INDEX = "uq_attendance_logs_event_key"
EVENT_UNIQUE_KEY_LENGTH = 128


def _is_mssql() -> bool:
    return op.get_bind().dialect.name == "mssql"


def _create_event_key_index() -> None:
    op.create_index(
        EVENT_UNIQUE_KEY_INDEX,
        "attendance_logs",
        ["event_unique_key"],
        unique=True,
        mssql_where=sa.text("event_unique_key IS NOT NULL") if _is_mssql() else None,
        sqlite_where=sa.text("event_unique_key IS NOT NULL") if not _is_mssql() else None,
    )


def _create_visitor_event_day_index(check_in_only: bool) -> None:
    condition = (
        "event_id IS NOT NULL AND event_type = 'CHECK_IN' AND is_correction = 0"
        if check_in_only
        else "event_id IS NOT NULL"
    )
    op.create_index(
        UNIQUE_VISITOR_EVENT_DAY_NAME,
        "attendance_logs",
        ["visitor_id", "event_id", "attendance_date"],
        unique=True,
        mssql_where=sa.text(condition) if _is_mssql() else None,
    ) if _is_mssql() else op.execute(
        "CREATE UNIQUE INDEX "
        + UNIQUE_VISITOR_EVENT_DAY_NAME
        + " ON attendance_logs "
        + "(visitor_id, event_id, "
        + "strftime('%Y-%m-%d', event_timestamp, '+7 hours')) "
        + "WHERE "
        + condition
    )


def upgrade() -> None:
    # Both indexes depend on columns or constraints affected by this migration.
    op.drop_index(EVENT_UNIQUE_KEY_INDEX, table_name="attendance_logs")
    op.drop_index(UNIQUE_VISITOR_EVENT_DAY_NAME, table_name="attendance_logs")

    with op.batch_alter_table("attendance_logs") as batch_op:
        batch_op.alter_column(
            "event_unique_key",
            existing_type=mssql.NVARCHAR(length=80),
            type_=(
                mssql.NVARCHAR(length=EVENT_UNIQUE_KEY_LENGTH)
                if _is_mssql()
                else sa.String(length=EVENT_UNIQUE_KEY_LENGTH)
            ),
            existing_nullable=True,
        )

    _create_event_key_index()
    _create_visitor_event_day_index(check_in_only=True)


def downgrade() -> None:
    op.drop_index(EVENT_UNIQUE_KEY_INDEX, table_name="attendance_logs")
    op.drop_index(UNIQUE_VISITOR_EVENT_DAY_NAME, table_name="attendance_logs")

    _create_visitor_event_day_index(check_in_only=False)

    with op.batch_alter_table("attendance_logs") as batch_op:
        batch_op.alter_column(
            "event_unique_key",
            existing_type=mssql.NVARCHAR(length=EVENT_UNIQUE_KEY_LENGTH),
            type_=mssql.NVARCHAR(length=80) if _is_mssql() else sa.String(length=80),
            existing_nullable=True,
        )

    _create_event_key_index()
