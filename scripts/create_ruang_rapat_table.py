#!/usr/bin/env python
from __future__ import annotations

import sys
from pathlib import Path

from sqlalchemy import text

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.core.ruang_rapat_database import (
    ensure_ruang_rapat_schema,
    get_ruang_rapat_engine,
    uses_remote_ruang_rapat,
)


def main() -> int:
    if not uses_remote_ruang_rapat():
        print("Koneksi database Ruang Rapat belum dikonfigurasi.", file=sys.stderr)
        return 1

    ensure_ruang_rapat_schema()
    engine = get_ruang_rapat_engine()
    with engine.connect() as connection:
        columns = connection.execute(
            text(
                """
                SELECT COLUMN_NAME
                FROM INFORMATION_SCHEMA.COLUMNS
                WHERE TABLE_SCHEMA = 'dbo' AND TABLE_NAME = 'RuangRapat'
                ORDER BY ORDINAL_POSITION
                """
            )
        ).fetchall()
    engine.dispose()

    if not columns:
        print("Tabel dbo.RuangRapat gagal dibuat.", file=sys.stderr)
        return 1

    print("Tabel dbo.RuangRapat siap.")
    for row in columns:
        print(f" - {row[0]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
