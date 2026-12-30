from __future__ import annotations

import logging
import threading
from collections.abc import Generator
from pathlib import Path

import pyodbc
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings
from app.core.database import SessionLocal
from app.core.exceptions import AppError

logger = logging.getLogger("app")

_engine: Engine | None = None
_session_factory: sessionmaker | None = None
_schema_ready = False
_schema_lock = threading.Lock()
_sql_lock = threading.Lock()

# Portal database engine and session factory (read-only, lazy-initialized)
_portal_engine: Engine | None = None
_portal_session_factory: sessionmaker | None = None

SQL_PATH = Path(__file__).resolve().parents[2] / "scripts" / "create_ruang_rapat.sql"


def uses_remote_ruang_rapat() -> bool:
    if settings.APP_ENV == "test" or settings.database_is_sqlite:
        return False
    return bool(settings.RUANG_RAPAT_DB_ENABLED and settings.ruang_rapat_database_url)


def is_portal_session(db: Session) -> bool:
    """Return True if the given SQLAlchemy Session is bound to the portal database."""
    if not settings.RUANG_RAPAT_PORTAL_ENABLED:
        return False
    bind = db.get_bind()
    if bind is None:
        return False
    if _portal_engine is not None and bind is _portal_engine:
        return True
    portal_db = (settings.RUANG_RAPAT_PORTAL_DATABASE or "").strip().lower()
    current_db = (getattr(bind.url, "database", None) or "").strip().lower()
    return bool(portal_db and current_db == portal_db)


def _odbc_value(value: str) -> str:
    return "{" + value.replace("}", "}}") + "}"


def _build_portal_connection_string() -> str:
    # Tetap gunakan Encrypt=yes agar enkripsi aktif; TrustServerCertificate=yes
    # dipakai jika sertifikat internal belum masuk trust store Linux Mint.
    return (
        f"DRIVER={_odbc_value(settings.RUANG_RAPAT_PORTAL_DRIVER)};"
        f"SERVER={settings.RUANG_RAPAT_PORTAL_HOST},{settings.RUANG_RAPAT_PORTAL_PORT};"
        f"DATABASE={_odbc_value(settings.RUANG_RAPAT_PORTAL_DATABASE)};"
        f"UID={_odbc_value(settings.RUANG_RAPAT_PORTAL_USERNAME)};"
        f"PWD={_odbc_value(settings.RUANG_RAPAT_PORTAL_PASSWORD)};"
        "Encrypt=yes;TrustServerCertificate=yes;"
    )


def _connect_ruang_rapat():
    if settings.RUANG_RAPAT_DATABASE_URL.strip() and not settings.RUANG_RAPAT_DB_HOST.strip():
        raise AppError(
            "Gunakan RUANG_RAPAT_DB_HOST agar nama database berspasi terbaca dengan benar",
            status_code=503,
            error_code="RUANG_RAPAT_DB_NOT_CONFIGURED",
        )

    connection_string = (
        f"DRIVER={_odbc_value(settings.RUANG_RAPAT_DB_DRIVER)};"
        f"SERVER={settings.RUANG_RAPAT_DB_HOST},{settings.RUANG_RAPAT_DB_PORT};"
        f"DATABASE={_odbc_value(settings.RUANG_RAPAT_DB_DATABASE)};"
        f"UID={_odbc_value(settings.RUANG_RAPAT_DB_USERNAME)};"
        f"PWD={_odbc_value(settings.RUANG_RAPAT_DB_PASSWORD)};"
        "Encrypt=yes;TrustServerCertificate=yes;"
    )
    return pyodbc.connect(connection_string, timeout=15)


def get_ruang_rapat_engine() -> Engine:
    global _engine, _session_factory

    if _engine is None:
        url = settings.ruang_rapat_database_url
        if not url:
            raise AppError(
                "Konfigurasi database Ruang Rapat belum lengkap",
                status_code=503,
                error_code="RUANG_RAPAT_DB_NOT_CONFIGURED",
            )

        _engine = create_engine(
            "mssql+pyodbc://",
            creator=_connect_ruang_rapat,
            pool_pre_ping=True,
            pool_size=settings.DB_POOL_SIZE,
            max_overflow=settings.DB_MAX_OVERFLOW,
            pool_timeout=settings.DB_POOL_TIMEOUT,
            pool_recycle=1800,
            echo=settings.DB_ECHO,
            fast_executemany=True,
            future=True,
        )
        _session_factory = sessionmaker(
            bind=_engine,
            autoflush=False,
            autocommit=False,
            expire_on_commit=False,
        )

    return _engine


def ensure_ruang_rapat_schema() -> None:
    global _schema_ready

    if _schema_ready or not uses_remote_ruang_rapat():
        return

    with _schema_lock:
        if _schema_ready:
            return

        engine = get_ruang_rapat_engine()
        # Schema-aware check: if dbo.RuangRapat already exists under the dbo schema,
        # skip all CREATE/ALTER/INDEX operations to preserve the pre-existing table.
        with engine.begin() as connection:
            result = connection.execute(
                text(
                    "SELECT TABLE_NAME FROM INFORMATION_SCHEMA.TABLES "
                    "WHERE TABLE_SCHEMA = 'dbo' AND TABLE_NAME = 'RuangRapat'"
                )
            ).scalar()
        if result is not None:
            # dbo.RuangRapat already exists — mark as ready and return immediately.
            # The SQL initialization script will not be read or executed.
            _schema_ready = True
            return

        sql = SQL_PATH.read_text(encoding="utf-8")
        try:
            with engine.begin() as connection:
                cursor = connection.connection.dbapi_connection.cursor()
                cursor.execute(sql)
                while cursor.nextset():
                    pass
                cursor.close()
                exists = connection.execute(text("SELECT OBJECT_ID(N'dbo.RuangRapat', N'U')")).scalar()
        except AppError:
            raise
        except Exception as exc:
            logger.exception("Gagal menyiapkan tabel dbo.RuangRapat")
            raise AppError(
                "Database Ruang Rapat tidak dapat dihubungi",
                status_code=503,
                error_code="RUANG_RAPAT_DB_UNAVAILABLE",
            ) from exc

        if not exists:
            raise AppError(
                "Tabel dbo.RuangRapat belum tersedia",
                status_code=503,
                error_code="RUANG_RAPAT_TABLE_MISSING",
            )

        _schema_ready = True


def _init_portal_engine() -> None:
    global _portal_engine, _portal_session_factory

    if _portal_engine is not None and _portal_session_factory is not None:
        return

    with _sql_lock:
        if _portal_engine is not None and _portal_session_factory is not None:
            return

        if not settings.RUANG_RAPAT_PORTAL_ENABLED:
            return

        if not settings.RUANG_RAPAT_PORTAL_HOST.strip():
            return

        connection_string = _build_portal_connection_string()
        try:
            engine = create_engine(
                "mssql+pyodbc://",
                creator=lambda: pyodbc.connect(connection_string, timeout=15),
                pool_pre_ping=True,
                pool_size=settings.DB_POOL_SIZE,
                max_overflow=settings.DB_MAX_OVERFLOW,
                pool_timeout=settings.DB_POOL_TIMEOUT,
                pool_recycle=1800,
                echo=settings.DB_ECHO,
                fast_executemany=True,
                future=True,
            )
            _portal_engine = engine
            _portal_session_factory = sessionmaker(
                bind=engine,
                autoflush=False,
                autocommit=False,
                expire_on_commit=False,
            )
        except Exception:
            logger.exception("Gagal menginisialisasi engine database portal Ruang Rapat")
            _portal_engine = None
            _portal_session_factory = None


def get_portal_read_db() -> Generator[Session, None, None]:
    """Session khusus baca (read-only) ke database portal."""
    if not settings.RUANG_RAPAT_PORTAL_ENABLED:
        raise AppError(
            "Portal: fitur database portal dinonaktifkan",
            status_code=503,
            error_code="RUANG_RAPAT_PORTAL_DISABLED",
        )

    if _portal_session_factory is None:
        _init_portal_engine()

    if _portal_session_factory is None:
        raise AppError(
            "Portal: konfigurasi koneksi database portal belum lengkap",
            status_code=503,
            error_code="RUANG_RAPAT_DB_NOT_CONFIGURED",
        )

    db = _portal_session_factory()
    try:
        yield db
    finally:
        db.close()


def get_local_ruang_rapat_db() -> Generator[Session, None, None]:
    """Session database lokal tempat menyimpan dan mengolah data hasil tarik."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def get_ruang_rapat_db() -> Generator[Session, None, None]:
    # Mode lokal: pakai database lokal (aman dikerjakan tanpa akses ke server portal)
    if settings.RUANG_RAPAT_DATA_SOURCE == "local":
        yield from get_local_ruang_rapat_db()
        return

    # Mode production: baca data dari portal
    if settings.RUANG_RAPAT_DATA_SOURCE == "production":
        yield from get_portal_read_db()
        return

    # Mode default/lainnya: fallback ke lokal jika remote tidak aktif
    if not uses_remote_ruang_rapat():
        yield from get_local_ruang_rapat_db()
        return

    ensure_ruang_rapat_schema()
    if _session_factory is None:
        get_ruang_rapat_engine()
    assert _session_factory is not None

    db = _session_factory()
    try:
        yield db
    finally:
        db.close()