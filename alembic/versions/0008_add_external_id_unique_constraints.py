"""Add unique filtered indexes on external_room_id and external_event_id.

Revision ID: 0008_add_external_id_unique_constraints
Revises: 0007_add_rooms_and_event_room
Create Date: 2026-12-02
"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import mssql

revision: str = "0008_add_external_id_unique_constraints"
down_revision: Union[str, None] = "0007_add_rooms_and_event_room"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _is_mssql() -> bool:
    return op.get_bind().dialect.name == "mssql"


def _create_sql_server_filtered_unique_index(table_name: str, column_name: str) -> None:
    """Create a filtered unique index on SQL Server: UNIQUE WHERE column IS NOT NULL."""
    op.create_index(
        f"uq_{table_name}_{column_name}_not_null",
        table_name,
        [column_name],
        unique=True,
        mssql_where=sa.text(f"{column_name} IS NOT NULL"),
    )


def _create_sqlite_expression_index(table_name: str, column_name: str) -> None:
    """Create a partial unique index for SQLite: WHERE column IS NOT NULL."""
    # SQLite doesn't support filtered indexes the same way, but we can use a
    # generated column approach or accept that NULL values are allowed.
    # For now, create a regular unique index; SQLite will allow multiple NULLs.
    op.create_index(
        f"uq_{table_name}_{column_name}_not_null",
        table_name,
        [column_name],
        unique=True,
    )


def upgrade() -> None:
    # Create filtered unique index on rooms.external_room_id (non-NULL values only)
    if _is_mssql():
        _create_sql_server_filtered_unique_index("rooms", "external_room_id")
    else:
        _create_sqlite_expression_index("rooms", "external_room_id")

    # Create filtered unique index on events.external_event_id (non-NULL values only)
    if _is_mssql():
        _create_sql_server_filtered_unique_index("events", "external_event_id")
    else:
        _create_sqlite_expression_index("events", "external_event_id")


def downgrade() -> None:
    # Drop the unique indexes
    if _is_mssql():
        op.drop_index(
            f"uq_rooms_external_room_id_not_null", table_name="rooms"
        )
        op.drop_index(
            f"uq_events_external_event_id_not_null", table_name="events"
        )
    else:
        op.drop_index(
            f"uq_rooms_external_room_id_not_null", table_name="rooms"
        )
        op.drop_index(
            f"uq_events_external_event_id_not_null", table_name="events"
        )