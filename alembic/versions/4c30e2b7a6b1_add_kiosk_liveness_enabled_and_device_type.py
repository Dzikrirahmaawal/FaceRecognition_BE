"""Add kiosk liveness_enabled and device_type columns.

Revision ID: 4c30e2b7a6b1
Revises: 867b0158c9fc
Create Date: 2026-12-16
"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import mssql

revision: str = "4c30e2b7a6b1"
down_revision: Union[str, None] = "867b0158c9fc"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _is_mssql() -> bool:
    return op.get_bind().dialect.name == "mssql"


def _bit_type():
    return mssql.BIT() if _is_mssql() else sa.Boolean()


def _nvarchar(length: int):
    return mssql.NVARCHAR(length=length) if _is_mssql() else sa.String(length)


def upgrade() -> None:
    op.add_column(
        "kiosks",
        sa.Column(
            "liveness_enabled",
            _bit_type(),
            nullable=False,
            server_default=sa.text("1"),
        ),
    )
    op.add_column(
        "kiosks",
        sa.Column("device_type", _nvarchar(50), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("kiosks", "device_type")
    op.drop_column("kiosks", "liveness_enabled")
