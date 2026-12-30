from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = 'a1b2c3d6'
down_revision: Union[str, None] = '23249e5d3b0f'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Drop the foreign key constraint on visits referencing employees
    op.drop_constraint(
        'fk_visits_host_employee_id_employees',
        'visits',
        schema='dbo',
        type_='foreignkey',
    )
    # Drop the index on visits.host_employee_id before dropping the column
    op.execute(
        sa.text(
            "IF EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'ix_visits_host_employee_id' AND object_id = OBJECT_ID(N'dbo.visits')) "
            "BEGIN "
            "    DROP INDEX ix_visits_host_employee_id ON dbo.visits "
            " END"
        )
    )
    # Drop the legacy host_employee_id column from dbo.visits conditionally
    op.execute(
        sa.text(
            "IF COL_LENGTH(N'dbo.visits', N'host_employee_id') IS NOT NULL "
            "BEGIN "
            "    ALTER TABLE dbo.visits DROP COLUMN host_employee_id "
            " END"
        )
    )
    # Drop the obsolete dbo.employees table conditionally
    op.execute(
        sa.text(
            "IF OBJECT_ID(N'dbo.employees', N'U') IS NOT NULL "
            "BEGIN "
            "    DROP TABLE dbo.employees "
            " END"
        )
    )


def downgrade() -> None:
    # Downgrade is intentionally not supported.
    # The employees table and its referencing column have been removed
    # as part of AgroPresence cleanup, and their original schemas
    # are unknown and cannot be invented.
    # Attempting to recreate them would risk data loss and schema inconsistencies.
    # This downgrade raises NotImplementedError with a clear explanation.
    raise NotImplementedError(
        "Downgrade for employees table and host_employee_id column removal"
        " is not supported: "
        "the original table and column schemas are unknown and cannot be "
        "invented. "
        "To restore them, create a new migration manually with "
        "the desired schema."
    )