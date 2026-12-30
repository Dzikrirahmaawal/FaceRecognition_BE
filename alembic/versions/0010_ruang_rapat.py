from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0010_ruang_rapat"
down_revision: Union[str, None] = "0009_event_participants"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    # Schema-aware existence check for dbo.RuangRapat in SQL Server.
    # If the table already exists under the dbo schema, skip all DDL
    # to preserve the pre-existing table and its data.
    result = bind.execute(
        sa.text(
            "SELECT TABLE_NAME FROM INFORMATION_SCHEMA.TABLES "
            "WHERE TABLE_SCHEMA = 'dbo' AND TABLE_NAME = 'RuangRapat'"
        )
    ).scalar()
    if result is not None:
        # dbo.RuangRapat already exists — return immediately without
        # creating, altering, or indexing the table.
        return

    op.create_table(
        "RuangRapat",
        sa.Column("RuangRapatPTPNVIIIId", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("BagianId", sa.Uuid(), nullable=True),
        sa.Column("NamaBagian", sa.Unicode(255), nullable=True),
        sa.Column("TanggalMulai", sa.DateTime(), nullable=False),
        sa.Column("TanggalSelesai", sa.DateTime(), nullable=False),
        sa.Column("JenisRuangRapat", sa.UnicodeText(), nullable=True),
        sa.Column("JumlahPeserta", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("PermintaanSnack", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("PermintaanMakan", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("Verifikasi", sa.Unicode(100), nullable=True),
        sa.Column("Catatan", sa.UnicodeText(), nullable=True),
        sa.Column("NamaKegiatan", sa.UnicodeText(), nullable=True),
        sa.Column("DihadiriOleh", sa.UnicodeText(), nullable=True),
        sa.Column("ReferensiNoSuratUndangan", sa.UnicodeText(), nullable=True),
        sa.Column("FasilitasRapat", sa.UnicodeText(), nullable=True),
        sa.Column("PermintaanSnackSore", sa.Boolean(), nullable=True),
        sa.Column("PermintaanMakanSiang", sa.Boolean(), nullable=True),
        sa.Column("PermintaanMakanMalam", sa.Boolean(), nullable=True),
        sa.Column("NamaPengaju", sa.Unicode(255), nullable=True),
        sa.Column("IsActive", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("SyncedAt", sa.DateTime(), nullable=False),
        sa.Column("UpdatedAt", sa.DateTime(), nullable=False),
    )
    op.create_index("IX_RuangRapat_TanggalMulai", "RuangRapat", ["TanggalMulai"])
    op.create_index("IX_RuangRapat_Verifikasi_IsActive", "RuangRapat", ["Verifikasi", "IsActive"])


def downgrade() -> None:
    # Downgrade is intentionally a no-op.
    # The dbo.RuangRapat table predates AgroPresence and must be preserved.
    # Any attempt to drop or modify this table would destroy pre-existing
    # data and is therefore prohibited. This downgrade does nothing.
    pass
