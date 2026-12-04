"""Remove identity_number column from visitors table.

Revision ID: f2058bbfb319
Revises: 0008_external_id_unique
Create Date: 2026-12-04 10:52:23.786723

"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import mssql

revision: str = "f2058bbfb319"
down_revision: Union[str, None] = "0008_external_id_unique"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.drop_index(
        "uq_visitors_identity_number_not_null", table_name="visitors"
    )
    op.drop_column("visitors", "identity_number")


def downgrade() -> None:
    op.add_column(
        "visitors",
        sa.Column(
            "identity_number",
            mssql.NVARCHAR(length=64),
            nullable=True,
        ),
    )
    op.create_index(
        "uq_visitors_identity_number_not_null",
        "visitors",
        ["identity_number"],
        unique=True,
        mssql_where=sa.text("identity_number IS NOT NULL"),
    )
