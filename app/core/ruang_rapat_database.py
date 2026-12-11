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

SQL_PATH = Path(__file__).resolve().parents[2] / "scripts" / "create_ruang_rapat.sql"


def uses_remote_ruang_rapat() -> bool:
    if settings.APP_ENV == "test" or settings.database_is_sqlite:
        return False
    return bool(settings.RUANG_RAPAT_DB_ENABLED and settings.ruang_rapat_database_url)


def _odbc_value(value: str) -> str:
    return "{" + value.replace("}", "}}") + "}"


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
        sql = SQL_PATH.read_text(encoding="utf-8")
        engine = get_ruang_rapat_engine()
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


def get_ruang_rapat_db() -> Generator[Session, None, None]:
    if not uses_remote_ruang_rapat():
        db = SessionLocal()
        try:
            yield db
        finally:
            db.close()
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
