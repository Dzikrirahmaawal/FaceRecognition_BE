"""Kiosk code filtered unique index migration.

Revision ID: 0011_kiosk_filtered_unique_index
Revises: 0010_ruang_rapat
Create Date: 2026-12-17
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision: str = "0011_kiosk_filtered_unique_index"
down_revision: str | None = "0010_ruang_rapat"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Drop global unique constraint and create filtered unique index on active kiosks only."""
    bind = op.get_bind()

    # Step 1: Drop the existing global unique constraint using ALTER TABLE
    # SQL Server does not allow dropping an index that enforces a UNIQUE constraint
    # without first removing the constraint via ALTER TABLE
    bind.execute(sa.text("ALTER TABLE kiosks DROP CONSTRAINT uq_kiosks_kiosk_code"))

    # Step 2: Drop the now-unused index (may have been the same as the constraint)
    try:
        op.drop_index("uq_kiosks_kiosk_code", table_name="kiosks")
    except Exception:
        # Index may already be gone or tied to another constraint
        pass

    # Step 3: Create a filtered unique index that only applies to active kiosks
    # SQL Server filtered unique index: only enforces uniqueness WHERE is_active = 1
    op.create_index(
        "uq_kiosks_kiosk_code",
        "kiosks",
        ["kiosk_code"],
        unique=True,
        mssql_where=sa.text("is_active = 1"),
    )


def downgrade() -> None:
    """Restore the original global unique constraint."""
    # Drop the filtered index
    op.drop_index("uq_kiosks_kiosk_code", table_name="kiosks")

    # Recreate the global unique constraint
    op.create_unique_index(
        "uq_kiosks_kiosk_code",
        "kiosks",
        ["kiosk_code"],
        unique=True,
    )