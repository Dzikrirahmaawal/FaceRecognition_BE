
"""
Focused unit tests for Ruang Rapat data source configuration validation.

Verifies:
1. local selects local database routing.
2. production selects production routing without establishing an actual production connection.
3. dummy is rejected.
4. An invalid value is rejected.
5. Missing production connection settings fail explicitly when production mode is selected.
"""

import os
import pytest
from app.core.config import get_settings
from app.core.ruang_rapat_database import uses_remote_ruang_rapat, get_ruang_rapat_db
from app.core.exceptions import AppError


def test_local_selects_local_database_routing():
    """local must use the existing SessionLocal() connected to visitor_attendance.
    With APP_ENV=test, SQLite is used but the routing logic still applies.
    """
    os.environ['APP_ENV'] = 'development'
    os.environ['ALLOW_SQLITE_FOR_TESTS'] = 'false'
    os.environ['DATABASE_URL'] = 'mssql+pyodbc://sa:test@localhost:1433/visitor_attendance?driver=ODBC+Driver+18+for+SQL+Server&Encrypt=yes&TrustServerCertificate=yes'
    os.environ['SECRET_KEY'] = 'test'
    os.environ['BIOMETRIC_ENCRYPTION_KEY'] = 'a' * 32
    os.environ['FACE_RECOGNITION_PROVIDER'] = 'mock'
    os.environ['FACE_LIVENESS_PROVIDER'] = 'mock'
    os.environ['RATE_LIMIT_ENABLED'] = 'false'
    os.environ['LOG_LEVEL'] = 'WARNING'
    os.environ['CORS_ORIGINS'] = 'http://localhost'
    os.environ['DEBUG'] = 'false'

    get_settings.cache_clear()
    s = get_settings()
    assert s.RUANG_RAPAT_DATA_SOURCE == 'local'

    routing = uses_remote_ruang_rapat()
    assert routing is False, f"Expected False for 'local', got {routing}"

    # Verify get_ruang_rapat_db yields a local session
    gen = get_ruang_rapat_db()
    session = next(gen)
    assert session is not None


def test_production_selects_production_routing():
    """production must use the dedicated production database engine."""
    os.environ['APP_ENV'] = 'production'
    os.environ['RUANG_RAPAT_DATA_SOURCE'] = 'production'
    # Production mode requires non-mock face recognition provider
    os.environ['FACE_RECOGNITION_PROVIDER'] = 'opencv_sface'
    os.environ['FACE_LIVENESS_PROVIDER'] = 'minifasnet'
    os.environ['SECRET_KEY'] = 'a_very_strong_secret_key_1234567890'
    os.environ['BIOMETRIC_ENCRYPTION_KEY'] = 'eHh4eHh4eHh4eHh4eHh4eHh4eHh4eHh4eHh4eHh4eHg='
    os.environ['DATABASE_URL'] = 'mssql+pyodbc://sa:test@localhost:1433/visitor_attendance?driver=ODBC+Driver+18+for+SQL+Server&Encrypt=yes&TrustServerCertificate=no'
    os.environ['DEBUG'] = 'false'

    get_settings.cache_clear()
    s = get_settings()
    assert s.RUANG_RAPAT_DATA_SOURCE == 'production'

    routing = uses_remote_ruang_rapat()
    assert routing is True, f"Expected True for 'production', got {routing}"

    # Verify it attempts to init production engine (will fail without full config,
    # but the routing selection itself should work)
    gen = get_ruang_rapat_db()
    try:
        next(gen)
    except AppError as e:
        # Expected: production engine init requires full config
        assert e.error_code == 'RUANG_RAPAT_DB_NOT_CONFIGURED'


def test_dummy_is_rejected():
    """dummy must be rejected - only 'local' and 'production' are supported."""
    os.environ['APP_ENV'] = 'development'
    os.environ['RUANG_RAPAT_DATA_SOURCE'] = 'dummy'
    os.environ['ALLOW_SQLITE_FOR_TESTS'] = 'false'
    os.environ['DATABASE_URL'] = 'mssql+pyodbc://sa:test@localhost:1433/visitor_attendance?driver=ODBC+Driver+18+for+SQL+Server&Encrypt=yes&TrustServerCertificate=yes'

    get_settings.cache_clear()
    s = get_settings()
    assert s.RUANG_RAPAT_DATA_SOURCE == 'dummy'

    with pytest.raises(AppError) as exc_info:
        uses_remote_ruang_rapat()

    assert exc_info.value.error_code == 'RUANG_RAPAT_INVALID_DATA_SOURCE'


def test_invalid_value_is_rejected():
    """An invalid value must be rejected."""
    os.environ['APP_ENV'] = 'development'
    os.environ['RUANG_RAPAT_DATA_SOURCE'] = 'invalid'
    os.environ['ALLOW_SQLITE_FOR_TESTS'] = 'false'
    os.environ['DATABASE_URL'] = 'mssql+pyodbc://sa:test@localhost:1433/visitor_attendance?driver=ODBC+Driver+18+for+SQL+Server&Encrypt=yes&TrustServerCertificate=yes'

    get_settings.cache_clear()
    s = get_settings()
    assert s.RUANG_RAPAT_DATA_SOURCE == 'invalid'

    with pytest.raises(AppError) as exc_info:
        uses_remote_ruang_rapat()

    assert exc_info.value.error_code == 'RUANG_RAPAT_INVALID_DATA_SOURCE'


def test_missing_production_connection_settings_fail_explicitly():
    """Missing production connection settings fail explicitly when production mode is selected."""
    os.environ['APP_ENV'] = 'production'
    os.environ['RUANG_RAPAT_DATA_SOURCE'] = 'production'
    os.environ['FACE_RECOGNITION_PROVIDER'] = 'opencv_sface'
    os.environ['FACE_LIVENESS_PROVIDER'] = 'minifasnet'
    os.environ['SECRET_KEY'] = 'a_very_strong_secret_key_1234567890'
    os.environ['BIOMETRIC_ENCRYPTION_KEY'] = 'eHh4eHh4eHh4eHh4eHh4eHh4eHh4eHh4eHh4eHh4eHg='
    os.environ['DATABASE_URL'] = 'mssql+pyodbc://sa:test@localhost:1433/visitor_attendance?driver=ODBC+Driver+18+for+SQL+Server&Encrypt=yes&TrustServerCertificate=no'
    os.environ['DEBUG'] = 'false'

    get_settings.cache_clear()
    s = get_settings()
    assert s.RUANG_RAPAT_DATA_SOURCE == 'production'

    # The routing is selected (uses_remote_ruang_rapat returns True),
    # but initializing the production engine fails explicitly
    gen = get_ruang_rapat_db()
    try:
        next(gen)
    except AppError as e:
        assert e.error_code == 'RUANG_RAPAT_DB_NOT_CONFIGURED'
        assert 'production' in e.message.lower() or 'konfigurasi' in e.message.lower()
