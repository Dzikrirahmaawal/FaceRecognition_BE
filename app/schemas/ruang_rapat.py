from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


def _as_bool(value: object) -> bool | None:
    if value is None or value == "":
        return None
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    text = str(value).strip().lower()
    if text in {"1", "true", "yes", "y"}:
        return True
    if text in {"0", "false", "no", "n"}:
        return False
    return bool(value)


class RuangRapatUpsert(BaseModel):
    model_config = ConfigDict(extra="ignore")

    RuangRapatPTPNVIIIId: UUID
    BagianId: UUID | None = None
    NamaBagian: str | None = Field(default=None, max_length=255)
    TanggalMulai: datetime
    TanggalSelesai: datetime
    JenisRuangRapat: str | None = None
    JumlahPeserta: int = 0
    PermintaanSnack: bool = False
    PermintaanMakan: bool = False
    Verifikasi: str | None = Field(default=None, max_length=100)
    Catatan: str | None = None
    NamaKegiatan: str | None = None
    DihadiriOleh: str | None = None
    ReferensiNoSuratUndangan: str | None = None
    FasilitasRapat: str | None = None
    PermintaanSnackSore: bool | None = None
    PermintaanMakanSiang: bool | None = None
    PermintaanMakanMalam: bool | None = None
    NamaPengaju: str | None = Field(default=None, max_length=255)

    @field_validator(
        "PermintaanSnack",
        "PermintaanMakan",
        mode="before",
    )
    @classmethod
    def _required_bool(cls, value: object) -> bool:
        parsed = _as_bool(value)
        return bool(parsed)

    @field_validator(
        "PermintaanSnackSore",
        "PermintaanMakanSiang",
        "PermintaanMakanMalam",
        mode="before",
    )
    @classmethod
    def _optional_bool(cls, value: object) -> bool | None:
        return _as_bool(value)

    @field_validator("JumlahPeserta", mode="before")
    @classmethod
    def _jumlah(cls, value: object) -> int:
        if value is None or value == "":
            return 0
        return int(value)

    @field_validator("BagianId", "RuangRapatPTPNVIIIId", mode="before")
    @classmethod
    def _bagian(cls, value: object) -> object:
        if value is None or str(value).strip() == "":
            return None
        return str(value).strip().strip("{}")


class RuangRapatOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    RuangRapatPTPNVIIIId: UUID
    BagianId: UUID | None = None
    NamaBagian: str | None = None
    TanggalMulai: datetime
    TanggalSelesai: datetime
    JenisRuangRapat: str | None = None
    JumlahPeserta: int
    PermintaanSnack: bool
    PermintaanMakan: bool
    Verifikasi: str | None = None
    Catatan: str | None = None
    NamaKegiatan: str | None = None
    DihadiriOleh: str | None = None
    ReferensiNoSuratUndangan: str | None = None
    FasilitasRapat: str | None = None
    PermintaanSnackSore: bool | None = None
    PermintaanMakanSiang: bool | None = None
    PermintaanMakanMalam: bool | None = None
    NamaPengaju: str | None = None
    IsActive: bool = True
    SyncedAt: datetime | None = None
    UpdatedAt: datetime | None = None


class RuangRapatSyncOut(BaseModel):
    RuangRapatPTPNVIIIId: str
    created: bool
    updated: bool
