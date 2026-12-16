"""Add meeting_source and external_meeting_id to attendance_logs

Revision ID: 55b41b088b36
Revises: 0011_kiosk_filtered_unique_index
Create Date: 2026-12-16 14:18:42.293054

"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import mssql

revision: str = '55b41b088b36'
down_revision: Union[str, None] = '0011_kiosk_filtered_unique_index'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Add meeting_source column: 'LOCAL' or 'PORTAL'
    op.add_column('attendance_logs',
        sa.Column('meeting_source', sa.String(length=10), nullable=True)
    )
    # Add external_meeting_id column: RuangRapatPTPNVIIIId
    op.add_column('attendance_logs',
        sa.Column('external_meeting_id', sa.String(length=36), nullable=True)
    )


def downgrade() -> None:
    op.drop_column('attendance_logs', 'external_meeting_id')
    op.drop_column('attendance_logs', 'meeting_source')