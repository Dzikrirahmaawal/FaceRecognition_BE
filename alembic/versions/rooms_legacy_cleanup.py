"""Remove obsolete rooms_legacy table.

Revision ID: auto_generated_after_audit
Revises: f2058bbfb319_remove_identity_number_column
Create Date: auto
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "a1b2c3d4_rooms_legacy_cleanup"
down_revision: Union[str, None] = "f2058bbfb319"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Verify table existence at migration execution time
    # to safely handle the case where rooms_legacy does not exist
    # in the target database, without affecting other tables.
    from sqlalchemy import inspect as sa_inspect
    bind = op.get_bind()
    inspector = sa_inspect(bind)
    tables = inspector.get_table_names()
    if "rooms_legacy" in tables:
        op.drop_table("rooms_legacy")


def downgrade() -> None:
    # Downgrade is not provided with an invented historical schema,
    # as the rooms_legacy table had no application code references
    # and its original schema is unknown.
    # The table cannot be reliably restored; this downgrade is a no-op.
    raise NotImplementedError(
        "Downgrade for rooms_legacy cleanup is not supported: "
        "the original table schema is unknown and cannot be invented. "
        "To restore the table, create a new migration manually with "
        "the desired schema."
    )
