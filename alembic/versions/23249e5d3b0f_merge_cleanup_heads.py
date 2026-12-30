"""merge cleanup heads

Revision ID: 23249e5d3b0f
Revises: 4c30e2b7a6b1, a1b2c3d5_user_bio_cleanup
Create Date: 2026-12-18 13:58:42.790669

"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '23249e5d3b0f'
down_revision: Union[str, None] = ('4c30e2b7a6b1', 'a1b2c3d5_user_bio_cleanup')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
