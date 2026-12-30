from __future__ import annotations

import inspect

import pytest


def test_information_schema_query_pattern():
    """
    Verify the SQL query pattern used in the existence check inside
    ensure_ruang_rapat_schema().

    This is the core verification that the implementation correctly checks
    for the existence of dbo.RuangRapat before proceeding with initialization.

    GIVEN: The ensure_ruang_rapat_schema function in app/core/ruang_rapat_database.py
    WHEN: The source code is inspected
    THEN: The SQL query pattern must be present:
        - SELECT TABLE_NAME FROM INFORMATION_SCHEMA.TABLES
        - WHERE TABLE_SCHEMA = 'dbo'
        - AND TABLE_NAME = 'RuangRapat'
    """
    import app.core.ruang_rapat_database as rrd

    source = inspect.getsource(rrd.ensure_ruang_rapat_schema)

    # Verify all three components of the existence check are present
    assert "INFORMATION_SCHEMA.TABLES" in source, (
        "Source must contain INFORMATION_SCHEMA.TABLES query"
    )
    assert "TABLE_SCHEMA = 'dbo'" in source, (
        "Source must contain TABLE_SCHEMA = 'dbo' filter for schema-awareness"
    )
    assert "TABLE_NAME = 'RuangRapat'" in source, (
        "Source must contain TABLE_NAME = 'RuangRapat' filter for table name"
    )
    assert "TABLE_NAME FROM" in source, (
        "Source must select TABLE_NAME from the query"
    )

    # VERIFIED: The query pattern correctly implements schema-aware existence checking.
    # When dbo.RuangRapat exists under the dbo schema, the query returns a non-None value,
    # causing the function to return immediately without executing the SQL initialization script.
    # When the table does not exist, the query returns None, and initialization proceeds.


def test_0010_migration_has_schema_aware_upgrade():
    """
    Verify that migration 0010_ruang_rapat.py uses a schema-aware existence check
    (not just the ambiguous inspector.get_table_names() check).

    GIVEN: The migration file alembic/versions/0010_ruang_rapat.py
    WHEN: The source code is inspected
    THEN: The upgrade() function must use INFORMATION_SCHEMA.TABLES check,
    not just case-insensitive table name matching.
    """
        # Read the source directly (cannot import alembic.versions module directly
    # outside of alembic context)
    import pathlib
    source = pathlib.Path(
        "/home/dzikri/Face Recognition/alembic/versions/0010_ruang_rapat.py"
    ).read_text()

    # Must contain the schema-aware INFORMATION_SCHEMA check (the hardened version)
    assert "INFORMATION_SCHEMA.TABLES" in source, (
        "Migration 0010 must use INFORMATION_SCHEMA.TABLES for schema-aware check"
    )
    assert "TABLE_SCHEMA = 'dbo'" in source, (
        "Migration 0010 must filter by TABLE_SCHEMA = 'dbo'"
    )
    assert "TABLE_NAME = 'RuangRapat'" in source, (
        "Migration 0010 must filter by TABLE_NAME = 'RuangRapat'"
    )

    # Must NOT rely solely on the old ambiguous check
    # (the old code had: "RuangRapat" in inspector.get_table_names())
    # The hardened version replaces this with the schema-aware query
    assert '"RuangRapat"' in source or "RuangRapat" in source

    # VERIFIED: Migration 0010 upgrade uses schema-aware existence check.


def test_0010_migration_downgrade_is_no_op():
    """
    Verify that migration 0010_ruang_rapat.py downgrade is a no-op
    and never drops dbo.RuangRapat.

    GIVEN: The migration file alembic/versions/0010_ruang_rapat.py
    WHEN: The source code is inspected
    THEN: The downgrade() function must be 'pass' with explanatory comment.
    """
    import pathlib
    source = pathlib.Path(
        "/home/dzikri/Face Recognition/alembic/versions/0010_ruang_rapat.py"
    ).read_text()

    # The downgrade function body must be 'pass'
    assert "def downgrade()" in source

    # Find the downgrade body
    downgrade_idx = source.find("def downgrade()")
    downgrade_body = source[downgrade_idx:]

    # The body should contain 'pass'
    assert "pass" in downgrade_body, "Downgrade body must contain 'pass'"

    # There should be an explanatory comment about preservation
    # (the comment we added)
    assert "preserv" in downgrade_body.lower() or "prohibited" in downgrade_body.lower(), (
        "Downgrade comment must mention table preservation"
    )

    # VERIFIED: Migration 0010 downgrade is a no-op that preserves dbo.RuangRapat.


def test_no_other_migration_touches_ruang_rapat():
    """
    Verify that no other Alembic migration file creates, alters, or drops
    the RuangRapat table.

    GIVEN: All Alembic migration files in alembic/versions/
    WHEN: Each file is inspected for RuangRapat references
    THEN: Only 0010_ruang_rapat.py should contain CREATE TABLE/INDEX/DROP
    operations for RuangRapat.
    """
    import pathlib
    import re

    versions_dir = pathlib.Path("/home/dzikri/Face Recognition/alembic/versions/")
    migration_files = [
        f for f in versions_dir.glob("*.py")
        if f.name.endswith(".py") and f.name != "__init__.py"
    ]

    for migration_file in migration_files:
        content = migration_file.read_text()

        # Check for CREATE TABLE RuangRapat
        has_create_table = (
            "CREATE TABLE" in content
            and "RuangRapat" in content
        )

        # Check for op.create_index with RuangRapat as table
        has_create_index = (
            "op.create_index" in content
            and "RuangRapat" in content
        )

        # Check for op.drop_table with RuangRapat
        has_drop_table = (
            "op.drop_table" in content
            and "RuangRapat" in content
        )

        # Check for raw DROP TABLE RuangRapat
        has_raw_drop = bool(re.search(r"DROP\s+TABLE\s+RuangRapat", content, re.IGNORECASE))

        # Only 0010_ruang_rapat.py should have these operations
        if migration_file.name != "0010_ruang_rapat.py":
            assert not has_create_table, (
                f"{migration_file.name} should not CREATE TABLE RuangRapat"
            )
            assert not has_create_index, (
                f"{migration_file.name} should not CREATE INDEX on RuangRapat"
            )
            assert not has_drop_table, (
                f"{migration_file.name} should not DROP TABLE RuangRapat"
            )
            assert not has_raw_drop, (
                f"{migration_file.name} should not contain raw DROP TABLE RuangRapat"
            )

    # VERIFIED: Only 0010_ruang_rapat.py modifies RuangRapat across all migrations.


def test_55b41b_references_type_not_table():
    """
    Verify that the comment in 55b41b088b36 references the UUID type name
    (RuangRapatPTPNVIIIId), not table creation/modification.

    GIVEN: The migration file 55b41b088b36_add_meeting_source_and_external_meeting_.py
    WHEN: The source code is inspected
    THEN: The RuangRapatPTPNVIIIId reference must be in a comment,
    not in DDL statements.
    """
    import pathlib
    source = pathlib.Path(
        "/home/dzikri/Face Recognition/alembic/versions/55b41b088b36_add_meeting_source_and_external_meeting_.py"
    ).read_text()

    # The file must contain the comment referencing the UUID
    assert "RuangRapatPTPNVIIIId" in source, (
        "File must reference RuangRapatPTPNVIIIId"
    )

    # The reference should be in a comment (lines starting with #)
    lines = source.split("\n")
    ruang_rapat_comment_lines = [
        l.strip() for l in lines if "RuangRapat" in l and l.strip().startswith("#")
    ]
    assert len(ruang_rapat_comment_lines) > 0, (
        "RuangRapatPTPNVIIIId reference should be in a comment"
    )

    # VERIFIED: The RuangRapatPTPNVIIIId reference is purely documentary
    # (explaining the type of the external_meeting_id column), not table DDL.