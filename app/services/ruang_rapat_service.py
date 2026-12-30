from __future__ import annotations

import logging
import uuid
from datetime import datetime
from zoneinfo import ZoneInfo

from sqlalchemy import extract, func, or_, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.exceptions import AppError, ConflictError, NotFoundError, ValidationAppError
from app.core.ruang_rapat_database import is_portal_session
from app.core.types import utcnow
from app.models.ruang_rapat import RuangRapat
from app.models.user import User
from app.schemas.ruang_rapat import RuangRapatOut, RuangRapatSyncOut, RuangRapatUpsert
from app.services import audit_service

APPROVED_STATUS = "DISETUJUI"
logger = logging.getLogger("app")

_PORTAL_COLUMNS_CACHE: set[str] | None = None

PORTAL_CANDIDATE_COLUMNS: tuple[str, ...] = (
    "RuangRapatPTPNVIIIId",
    "BagianId",
    "NamaBagian",
    "TanggalMulai",
    "TanggalSelesai",
    "JenisRuangRapat",
    "JumlahPeserta",
    "PermintaanSnack",
    "PermintaanMakan",
    "Verifikasi",
    "Catatan",
    "NamaKegiatan",
    "DihadiriOleh",
    "ReferensiNoSuratUndangan",
    "FasilitasRapat",
    "PermintaanSnackSore",
    "PermintaanMakanSiang",
    "PermintaanMakanMalam",
    "NamaPengaju",
)


def _assert_not_production(db: Session, operation: str) -> None:
    """Raise AppError if the target session is bound to production portal (read-only)."""
    if settings.RUANG_RAPAT_DATA_SOURCE == "production" and settings.RUANG_RAPAT_PORTAL_ENABLED:
        bind = db.get_bind()
        if bind is not None and bind.url.database == settings.RUANG_RAPAT_PORTAL_DATABASE:
            raise AppError(
                f"{operation} tidak diizinkan pada koneksi production read-only",
                status_code=503,
                error_code="RUANG_RAPAT_PROD_READ_ONLY",
            )


def _record_audit(
    db: Session,
    audit_db: Session | None,
    *,
    action: str,
    entity_id: str,
    description: str,
    actor: User,
    ip_address: str | None,
) -> None:
    target = audit_db if audit_db is not None else db
    try:
        audit_service.record(
            target,
            action=action,
            entity_type="ruang_rapat",
            entity_id=entity_id,
            description=description,
            user_id=actor.id,
            ip_address=ip_address,
        )
        if target is not db:
            target.commit()
    except Exception:
        if target is not db:
            target.rollback()
        logger.exception("Gagal mencatat audit ruang rapat")


def _commit_with_audit(
    db: Session,
    audit_db: Session | None,
    *,
    action: str,
    entity_id: str,
    description: str,
    actor: User,
    ip_address: str | None,
) -> None:
    same_session = audit_db is None or audit_db is db
    if same_session:
        audit_service.record(
            db,
            action=action,
            entity_type="ruang_rapat",
            entity_id=entity_id,
            description=description,
            user_id=actor.id,
            ip_address=ip_address,
        )
    db.commit()
    if not same_session:
        _record_audit(
            db,
            audit_db,
            action=action,
            entity_id=entity_id,
            description=description,
            actor=actor,
            ip_address=ip_address,
        )


def _sync_result(booking_id: uuid.UUID | str, *, created: bool, updated: bool) -> RuangRapatSyncOut:
    return RuangRapatSyncOut(
        RuangRapatPTPNVIIIId=str(booking_id),
        created=created,
        updated=updated,
    )


def _naive(value: datetime) -> datetime:
    if value.tzinfo is not None:
        return value.replace(tzinfo=None)
    return value


def _is_approved(status: str | None) -> bool:
    return (status or "").strip().upper() == APPROVED_STATUS


def _get_portal_columns(db: Session) -> set[str]:
    global _PORTAL_COLUMNS_CACHE
    if _PORTAL_COLUMNS_CACHE is not None:
        return _PORTAL_COLUMNS_CACHE

    rows = db.execute(
        text(
            "SELECT COLUMN_NAME FROM INFORMATION_SCHEMA.COLUMNS "
            "WHERE TABLE_SCHEMA = 'dbo' AND TABLE_NAME = 'RuangRapat'"
        )
    ).fetchall()
    cols = {str(r[0]) for r in rows if r and r[0]}
    if cols:
        _PORTAL_COLUMNS_CACHE = cols
        return cols
    return set(PORTAL_CANDIDATE_COLUMNS)


def _portal_select_columns(db: Session) -> list[str]:
    available = _get_portal_columns(db)
    selected = [col for col in PORTAL_CANDIDATE_COLUMNS if col in available]
    return selected if selected else ["RuangRapatPTPNVIIIId", "TanggalMulai", "TanggalSelesai", "Verifikasi", "NamaKegiatan"]


def _portal_row_to_out(row) -> RuangRapatOut:
    """Map a row from legacy portal dbo.RuangRapat to RuangRapatOut with safe defaults."""
    mapping = dict(row._mapping) if hasattr(row, "_mapping") else dict(row)
    now = utcnow()
    data = {
        "RuangRapatPTPNVIIIId": mapping.get("RuangRapatPTPNVIIIId"),
        "BagianId": mapping.get("BagianId"),
        "NamaBagian": mapping.get("NamaBagian"),
        "TanggalMulai": mapping.get("TanggalMulai"),
        "TanggalSelesai": mapping.get("TanggalSelesai"),
        "JenisRuangRapat": mapping.get("JenisRuangRapat"),
        "JumlahPeserta": mapping.get("JumlahPeserta") or 0,
        "PermintaanSnack": bool(mapping.get("PermintaanSnack") or False),
        "PermintaanMakan": bool(mapping.get("PermintaanMakan") or False),
        "Verifikasi": mapping.get("Verifikasi"),
        "Catatan": mapping.get("Catatan"),
        "NamaKegiatan": mapping.get("NamaKegiatan"),
        "DihadiriOleh": mapping.get("DihadiriOleh"),
        "ReferensiNoSuratUndangan": mapping.get("ReferensiNoSuratUndangan"),
        "FasilitasRapat": mapping.get("FasilitasRapat"),
        "PermintaanSnackSore": mapping.get("PermintaanSnackSore"),
        "PermintaanMakanSiang": mapping.get("PermintaanMakanSiang"),
        "PermintaanMakanMalam": mapping.get("PermintaanMakanMalam"),
        "NamaPengaju": mapping.get("NamaPengaju"),
        "IsActive": True,
        "SyncedAt": now,
        "UpdatedAt": now,
    }
    return RuangRapatOut.model_validate(data)


def _list_portal_bookings(
    db: Session,
    *,
    bulan: int | None,
    tahun: int | None,
    search: str | None,
) -> list[RuangRapatOut]:
    selected_cols = _portal_select_columns(db)
    available = _get_portal_columns(db)
    select_clause = ", ".join(selected_cols)

    sql = (
        f"SELECT {select_clause} FROM dbo.RuangRapat "
        "WHERE UPPER(LTRIM(RTRIM(COALESCE(Verifikasi, '')))) = :approved_status"
    )
    params: dict[str, object] = {"approved_status": APPROVED_STATUS}

    if bulan is not None:
        sql += " AND DATEPART(month, TanggalMulai) = :bulan"
        params["bulan"] = bulan
    if tahun is not None:
        sql += " AND DATEPART(year, TanggalMulai) = :tahun"
        params["tahun"] = tahun
    if search and search.strip():
        term = f"%{search.strip()}%"
        search_parts: list[str] = []
        for col_name in ("NamaKegiatan", "NamaPengaju", "NamaBagian", "JenisRuangRapat"):
            if col_name in available:
                search_parts.append(f"COALESCE(CAST({col_name} AS NVARCHAR(MAX)), '') LIKE :term")
        if search_parts:
            sql += " AND (" + " OR ".join(search_parts) + ")"
            params["term"] = term

    order_parts = ["TanggalMulai ASC"]
    if "NamaKegiatan" in available:
        order_parts.append("NamaKegiatan ASC")
    sql += " ORDER BY " + ", ".join(order_parts)

    rows = db.execute(text(sql), params).fetchall()
    return [_portal_row_to_out(r) for r in rows]


def _validate_portal_meeting_for_checkin(
    ruang_db: Session, external_meeting_id: str
) -> bool:
    if not settings.RUANG_RAPAT_PORTAL_ENABLED:
        raise ConflictError(
            "Portal feature is not enabled",
            error_code="PORTAL_NOT_ENABLED",
        )

    available = _get_portal_columns(ruang_db)
    cols = [c for c in ("RuangRapatPTPNVIIIId", "NamaKegiatan", "TanggalMulai", "TanggalSelesai", "JumlahPeserta", "Verifikasi") if c in available]
    if not cols:
        cols = ["RuangRapatPTPNVIIIId", "TanggalMulai", "TanggalSelesai", "Verifikasi"]

    try:
        row = ruang_db.execute(
            text(
                f"SELECT {', '.join(cols)} "
                "FROM dbo.RuangRapat "
                "WHERE RuangRapatPTPNVIIIId = :id"
            ),
            {"id": external_meeting_id},
        ).first()
    except Exception as exc:
        raise ConflictError(
            "Portal database error",
            error_code="RUANG_RAPAT_DB_UNAVAILABLE",
        ) from exc

    if row is None:
        raise ConflictError(
            "Portal meeting not found",
            error_code="RUANG_RAPAT_MEETING_NOT_FOUND",
        )

    verifikasi = str(row.Verifikasi).strip().upper() if getattr(row, "Verifikasi", None) else ""
    if verifikasi != "DISETUJUI":
        raise ConflictError(
            "Portal meeting is not approved",
            error_code="RUANG_RAPAT_NOT_APPROVED",
        )

    tz = ZoneInfo(settings.TIMEZONE)
    today = datetime.now(tz).date()
    meeting_start = row.TanggalMulai
    meeting_end = row.TanggalSelesai

    if hasattr(meeting_start, "date"):
        ms = meeting_start.date()
        me = meeting_end.date() if hasattr(meeting_end, "date") else ms
    else:
        ms = meeting_start
        me = meeting_end

    if not (ms <= today <= me):
        raise ConflictError(
            "Portal meeting is not scheduled for today",
            error_code="EVENT_NOT_AVAILABLE",
        )

    return True


def _apply(row: RuangRapat, data: RuangRapatUpsert) -> None:
    row.BagianId = data.BagianId
    row.NamaBagian = data.NamaBagian
    row.TanggalMulai = _naive(data.TanggalMulai)
    row.TanggalSelesai = _naive(data.TanggalSelesai)
    row.JenisRuangRapat = data.JenisRuangRapat
    row.JumlahPeserta = data.JumlahPeserta
    row.PermintaanSnack = data.PermintaanSnack
    row.PermintaanMakan = data.PermintaanMakan
    row.Verifikasi = (data.Verifikasi or "").strip() or "Disetujui"
    row.Catatan = data.Catatan
    row.NamaKegiatan = data.NamaKegiatan
    row.DihadiriOleh = data.DihadiriOleh
    row.ReferensiNoSuratUndangan = data.ReferensiNoSuratUndangan
    row.FasilitasRapat = data.FasilitasRapat
    row.PermintaanSnackSore = data.PermintaanSnackSore
    row.PermintaanMakanSiang = data.PermintaanMakanSiang
    row.PermintaanMakanMalam = data.PermintaanMakanMalam
    row.NamaPengaju = data.NamaPengaju
    row.IsActive = True
    row.UpdatedAt = utcnow()


def _is_mssql(db: Session) -> bool:
    bind = db.get_bind()
    return bind is not None and bind.dialect.name == "mssql"


def _optional_bit(value: bool | None) -> int | None:
    if value is None:
        return None
    return 1 if value else 0


def _mssql_params(data: RuangRapatUpsert) -> dict:
    return {
        "id": str(data.RuangRapatPTPNVIIIId),
        "BagianId": str(data.BagianId) if data.BagianId else None,
        "NamaBagian": data.NamaBagian,
        "TanggalMulai": _naive(data.TanggalMulai),
        "TanggalSelesai": _naive(data.TanggalSelesai),
        "JenisRuangRapat": data.JenisRuangRapat,
        "JumlahPeserta": data.JumlahPeserta,
        "PermintaanSnack": 1 if data.PermintaanSnack else 0,
        "PermintaanMakan": 1 if data.PermintaanMakan else 0,
        "Verifikasi": (data.Verifikasi or "").strip() or "Disetujui",
        "Catatan": data.Catatan,
        "NamaKegiatan": data.NamaKegiatan,
        "DihadiriOleh": data.DihadiriOleh,
        "ReferensiNoSuratUndangan": data.ReferensiNoSuratUndangan,
        "FasilitasRapat": data.FasilitasRapat,
        "PermintaanSnackSore": _optional_bit(data.PermintaanSnackSore),
        "PermintaanMakanSiang": _optional_bit(data.PermintaanMakanSiang),
        "PermintaanMakanMalam": _optional_bit(data.PermintaanMakanMalam),
        "NamaPengaju": data.NamaPengaju,
        "UpdatedAt": utcnow().replace(tzinfo=None),
        "SyncedAt": utcnow().replace(tzinfo=None),
    }


def _mssql_upsert(db: Session, data: RuangRapatUpsert) -> bool:
    params = _mssql_params(data)
    exists = db.execute(
        text("SELECT 1 FROM dbo.RuangRapat WHERE RuangRapatPTPNVIIIId = :id"),
        {"id": params["id"]},
    ).first()
    if exists:
        db.execute(
            text(
                """
                UPDATE dbo.RuangRapat SET
                    BagianId = :BagianId,
                    NamaBagian = :NamaBagian,
                    TanggalMulai = :TanggalMulai,
                    TanggalSelesai = :TanggalSelesai,
                    JenisRuangRapat = :JenisRuangRapat,
                    JumlahPeserta = :JumlahPeserta,
                    PermintaanSnack = :PermintaanSnack,
                    PermintaanMakan = :PermintaanMakan,
                    Verifikasi = :Verifikasi,
                    Catatan = :Catatan,
                    NamaKegiatan = :NamaKegiatan,
                    DihadiriOleh = :DihadiriOleh,
                    ReferensiNoSuratUndangan = :ReferensiNoSuratUndangan,
                    FasilitasRapat = :FasilitasRapat,
                    PermintaanSnackSore = :PermintaanSnackSore,
                    PermintaanMakanSiang = :PermintaanMakanSiang,
                    PermintaanMakanMalam = :PermintaanMakanMalam,
                    NamaPengaju = :NamaPengaju,
                    IsActive = 1,
                    UpdatedAt = :UpdatedAt
                WHERE RuangRapatPTPNVIIIId = :id
                """
            ),
            params,
        )
        return False

    db.execute(
        text(
            """
            INSERT INTO dbo.RuangRapat (
                RuangRapatPTPNVIIIId, BagianId, NamaBagian, TanggalMulai, TanggalSelesai,
                JenisRuangRapat, JumlahPeserta, PermintaanSnack, PermintaanMakan, Verifikasi,
                Catatan, NamaKegiatan, DihadiriOleh, ReferensiNoSuratUndangan, FasilitasRapat,
                PermintaanSnackSore, PermintaanMakanSiang, PermintaanMakanMalam, NamaPengaju,
                IsActive, SyncedAt, UpdatedAt
            ) VALUES (
                :id, :BagianId, :NamaBagian, :TanggalMulai, :TanggalSelesai,
                :JenisRuangRapat, :JumlahPeserta, :PermintaanSnack, :PermintaanMakan, :Verifikasi,
                :Catatan, :NamaKegiatan, :DihadiriOleh, :ReferensiNoSuratUndangan, :FasilitasRapat,
                :PermintaanSnackSore, :PermintaanMakanSiang, :PermintaanMakanMalam, :NamaPengaju,
                1, :SyncedAt, :UpdatedAt
            )
            """
        ),
        params,
    )
    return True


def upsert_approved_booking(
    db: Session,
    *,
    data: RuangRapatUpsert,
    actor: User,
    ip_address: str | None,
    audit_db: Session | None = None,
) -> RuangRapatSyncOut:
    if not _is_approved(data.Verifikasi):
        raise ValidationAppError(
            "Hanya pengajuan berstatus Disetujui yang dapat disalin",
            error_code="RUANG_RAPAT_NOT_APPROVED",
        )

    _assert_not_production(db, "Upsert booking")
    booking_id = data.RuangRapatPTPNVIIIId

    if _is_mssql(db):
        try:
            created = _mssql_upsert(db, data)
        except IntegrityError:
            db.rollback()
            created = _mssql_upsert(db, data)
        action = "RUANG_RAPAT_CREATED" if created else "RUANG_RAPAT_UPDATED"
        _commit_with_audit(
            db,
            audit_db,
            action=action,
            entity_id=str(booking_id),
            description=f"Ruang rapat {booking_id} disalin ke lokal",
            actor=actor,
            ip_address=ip_address,
        )
        return _sync_result(booking_id, created=created, updated=not created)

    row = db.get(RuangRapat, booking_id)
    created = row is None
    if row is None:
        row = RuangRapat(
            RuangRapatPTPNVIIIId=booking_id,
            SyncedAt=utcnow(),
        )
        _apply(row, data)
        db.add(row)
        action = "RUANG_RAPAT_CREATED"
    else:
        _apply(row, data)
        action = "RUANG_RAPAT_UPDATED"

    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        row = db.get(RuangRapat, booking_id)
        if row is None:
            raise
        _apply(row, data)
        created = False
        action = "RUANG_RAPAT_UPDATED"
        db.flush()

    _commit_with_audit(
        db,
        audit_db,
        action=action,
        entity_id=str(booking_id),
        description=f"Ruang rapat {booking_id} disalin ke lokal",
        actor=actor,
        ip_address=ip_address,
    )
    return _sync_result(booking_id, created=created, updated=not created)


def sync_approved_bookings_from_portal(
    portal_db: Session,
    local_db: Session,
    *,
    actor: User,
    ip_address: str | None,
    audit_db: Session | None = None,
) -> list[RuangRapatSyncOut]:
    """Pull read-only approved bookings from portal_db and save them into local_db."""
    try:
        portal_items = _list_portal_bookings(portal_db, bulan=None, tahun=None, search=None)
    except Exception as exc:
        logger.exception("Gagal membaca data read-only dari portal Ruang Rapat")
        raise AppError(
            "Database portal Ruang Rapat tidak dapat dihubungi",
            status_code=503,
            error_code="RUANG_RAPAT_DB_UNAVAILABLE",
        ) from exc

    results: list[RuangRapatSyncOut] = []
    for item in portal_items:
        payload = RuangRapatUpsert.model_validate(item.model_dump())
        results.append(
            upsert_approved_booking(
                local_db,
                data=payload,
                actor=actor,
                ip_address=ip_address,
                audit_db=audit_db,
            )
        )
    return results


def deactivate_booking(
    db: Session,
    *,
    booking_id: uuid.UUID,
    actor: User,
    ip_address: str | None,
    audit_db: Session | None = None,
) -> RuangRapatSyncOut:
    _assert_not_production(db, "Delete booking")

    if _is_mssql(db):
        exists = db.execute(
            text("SELECT 1 FROM dbo.RuangRapat WHERE RuangRapatPTPNVIIIId = :id"),
            {"id": str(booking_id)},
        ).first()
        if exists is None:
            raise NotFoundError("Data ruang rapat tidak ditemukan", error_code="RUANG_RAPAT_NOT_FOUND")
        db.execute(
            text("DELETE FROM dbo.RuangRapat WHERE RuangRapatPTPNVIIIId = :id"),
            {"id": str(booking_id)},
        )
    else:
        row = db.get(RuangRapat, booking_id)
        if row is None:
            raise NotFoundError("Data ruang rapat tidak ditemukan", error_code="RUANG_RAPAT_NOT_FOUND")
        db.delete(row)

    _commit_with_audit(
        db,
        audit_db,
        action="RUANG_RAPAT_DELETED",
        entity_id=str(booking_id),
        description=f"Ruang rapat {booking_id} dihapus dari database lokal",
        actor=actor,
        ip_address=ip_address,
    )
    return _sync_result(booking_id, created=False, updated=True)


def list_bookings(
    db: Session,
    *,
    bulan: int | None,
    tahun: int | None,
    search: str | None,
) -> list[RuangRapatOut]:
    if is_portal_session(db):
        return _list_portal_bookings(db, bulan=bulan, tahun=tahun, search=search)

    query = db.query(RuangRapat).filter(
        RuangRapat.IsActive == True,
        func.upper(func.ltrim(func.rtrim(RuangRapat.Verifikasi))) == APPROVED_STATUS,
    )
    if bulan is not None:
        query = query.filter(extract("month", RuangRapat.TanggalMulai) == bulan)
    if tahun is not None:
        query = query.filter(extract("year", RuangRapat.TanggalMulai) == tahun)
    if search:
        term = f"%{search.strip()}%"
        query = query.filter(
            or_(
                RuangRapat.NamaKegiatan.ilike(term),
                RuangRapat.NamaPengaju.ilike(term),
                RuangRapat.NamaBagian.ilike(term),
                RuangRapat.JenisRuangRapat.ilike(term),
            )
        )

    rows = query.order_by(RuangRapat.TanggalMulai.asc(), RuangRapat.NamaKegiatan.asc()).all()
    return [RuangRapatOut.model_validate(row) for row in rows]


def get_booking(db: Session, booking_id: uuid.UUID) -> RuangRapatOut:
    if is_portal_session(db):
        selected_cols = _portal_select_columns(db)
        row = db.execute(
            text(
                f"SELECT {', '.join(selected_cols)} "
                "FROM dbo.RuangRapat "
                "WHERE RuangRapatPTPNVIIIId = :id"
            ),
            {"id": str(booking_id)},
        ).first()
        if row is None:
            raise NotFoundError("Data ruang rapat tidak ditemukan", error_code="RUANG_RAPAT_NOT_FOUND")
        out = _portal_row_to_out(row)
        if not _is_approved(out.Verifikasi):
            raise NotFoundError("Data ruang rapat tidak ditemukan", error_code="RUANG_RAPAT_NOT_FOUND")
        return out

    row = db.get(RuangRapat, booking_id)
    if row is None or not row.IsActive or not _is_approved(row.Verifikasi):
        raise NotFoundError("Data ruang rapat tidak ditemukan", error_code="RUANG_RAPAT_NOT_FOUND")
    return RuangRapatOut.model_validate(row)