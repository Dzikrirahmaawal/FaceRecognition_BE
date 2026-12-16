"""Add Portal meeting unique index

Revision ID: 867b0158c9fc
Revises: 55b41b088b36
Create Date: 2026-12-16 14:35:58.230645

"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import mssql

revision: str = '867b0158c9fc'
down_revision: Union[str, None] = '55b41b088b36'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _is_mssql() -> bool:
    return op.get_bind().dialect.name == "mssql"


def upgrade() -> None:
    # Create filtered unique index for Portal meeting duplicate prevention:
    # (visitor_id, external_meeting_id, attendance_date)
    # Filter: meeting_source = 'PORTAL' AND external_meeting_id IS NOT NULL
    # AND event_type = 'CHECK_IN' AND is_correction = 0
    op.execute(
        sa.text(
            """
            CREATE UNIQUE INDEX uq_attendance_logs_portal_meeting_day
            ON attendance_logs (visitor_id, external_meeting_id, attendance_date)
            WHERE meeting_source = 'PORTAL'
                AND external_meeting_id IS NOT NULL
                AND event_type = 'CHECK_IN'
                AND is_correction = 0
            """
        )
    )


def downgrade() -> None:
    # Drop the index if it exists
    op.execute(
        sa.text(
            """
            IF EXISTS (SELECT * FROM sys.indexes WHERE name = 'uq_attendance_logs_portal_meeting_day')
            DROP INDEX uq_attendance_logs_portal_meeting_day ON attendance_logs
            """
        )
    )
