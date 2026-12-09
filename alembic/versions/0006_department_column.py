"""Add department column to visitors.

Revision ID: 0006_department_column
Revises: 0005_attendance_fix
Create Date: 2026-11-30
"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import mssql

revision: str = "0006_department_column"
down_revision: Union[str, None] = "0005_attendance_fix"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "visitors",
        sa.Column("department", mssql.NVARCHAR(length=150), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("visitors", "department")
