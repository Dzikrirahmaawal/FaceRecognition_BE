from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Index, Integer, Unicode, UnicodeText
from sqlalchemy.orm import Mapped, mapped_column

from app.core.types import GUID, utcnow
from app.models.base import Base


class RuangRapat(Base):
    __tablename__ = "RuangRapat"
    __table_args__ = (
        Index("IX_RuangRapat_TanggalMulai", "TanggalMulai"),
        Index("IX_RuangRapat_Verifikasi_IsActive", "Verifikasi", "IsActive"),
    )

    RuangRapatPTPNVIIIId: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True)
    BagianId: Mapped[uuid.UUID | None] = mapped_column(GUID(), nullable=True)
    NamaBagian: Mapped[str | None] = mapped_column(Unicode(255), nullable=True)
    TanggalMulai: Mapped[datetime] = mapped_column(DateTime(timezone=False), nullable=False)
    TanggalSelesai: Mapped[datetime] = mapped_column(DateTime(timezone=False), nullable=False)
    JenisRuangRapat: Mapped[str | None] = mapped_column(UnicodeText, nullable=True)
    JumlahPeserta: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    PermintaanSnack: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    PermintaanMakan: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    Verifikasi: Mapped[str | None] = mapped_column(Unicode(100), nullable=True)
    Catatan: Mapped[str | None] = mapped_column(UnicodeText, nullable=True)
    NamaKegiatan: Mapped[str | None] = mapped_column(UnicodeText, nullable=True)
    DihadiriOleh: Mapped[str | None] = mapped_column(UnicodeText, nullable=True)
    ReferensiNoSuratUndangan: Mapped[str | None] = mapped_column(UnicodeText, nullable=True)
    FasilitasRapat: Mapped[str | None] = mapped_column(UnicodeText, nullable=True)
    PermintaanSnackSore: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    PermintaanMakanSiang: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    PermintaanMakanMalam: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    NamaPengaju: Mapped[str | None] = mapped_column(Unicode(255), nullable=True)
    IsActive: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    SyncedAt: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    UpdatedAt: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
