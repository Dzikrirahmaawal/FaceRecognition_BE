"""Remove obsolete user_biometric_profiles table.

Revision ID: auto_generated_after_audit
Revises: f2058bbfb319_remove_identity_number_column
Create Date: auto
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import mssql

revision: str = "a1b2c3d5_user_bio_cleanup"
down_revision: Union[str, None] = "a1b2c3d4_rooms_legacy_cleanup"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Verify table existence at migration execution time
    # to safely handle the case where user_biometric_profiles does not exist
    # in the target database, without affecting other tables.
    from sqlalchemy import inspect as sa_inspect
    bind = op.get_bind()
    inspector = sa_inspect(bind)
    tables = inspector.get_table_names()
    if "user_biometric_profiles" in tables:
        op.drop_table("user_biometric_profiles")


def downgrade() -> None:
    # Recreate the user_biometric_profiles table with the original schema
    # from migration 0002_user_biometric_profiles, which is preserved
    # and must remain untouched per task rules.
    op.create_table(
        "user_biometric_profiles",
        sa.Column("id", mssql.UNIQUEIDENTIFIER(), nullable=False),
        sa.Column("user_id", mssql.UNIQUEIDENTIFIER(), nullable=False),
        sa.Column("embedding_data", mssql.VARBINARY(), nullable=True),
        sa.Column("model_version", mssql.NVARCHAR(length=50), nullable=False),
        sa.Column("embedding_version", mssql.NVARCHAR(length=20), nullable=False),
        sa.Column("is_active", mssql.BIT(), nullable=False, server_default=sa.text("1")),
        sa.Column("enrolled_at", mssql.DATETIMEOFFSET(), nullable=False),
        sa.Column("updated_at", mssql.DATETIMEOFFSET(), nullable=False, server_default=sa.text("SYSUTCDATETIME()")),
        sa.Column("deleted_at", mssql.DATETIMEOFFSET(), nullable=True),
        sa.Column("deletion_reason", mssql.NVARCHAR(length=255), nullable=True),
        sa.Column("created_at", mssql.DATETIMEOFFSET(), nullable=False, server_default=sa.text("SYSUTCDATETIME()")),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name="fk_user_biometric_profiles_user_id_users", ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_user_biometric_profiles"),
    )
    op.create_index("ix_user_biometric_profiles_user_id", "user_biometric_profiles", ["user_id"])
    op.create_index("ix_user_biometric_profiles_is_active", "user_biometric_profiles", ["is_active"])
    op.create_index(
        "uq_user_biometric_profiles_active_user",
        "user_biometric_profiles",
        ["user_id"],
        unique=True,
        mssql_where=sa.text("is_active = 1"),
    )
