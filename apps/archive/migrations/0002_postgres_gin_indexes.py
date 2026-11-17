"""Adds PostgreSQL GIN indexes for archive full-text search & JSONB keywords when running on Postgres."""

from django.db import migrations


def create_postgres_gin_indexes(apps, schema_editor):
    if schema_editor.connection.vendor != "postgresql":
        return
    schema_editor.execute(
        "CREATE INDEX IF NOT EXISTS archive_entry_fts_gin_idx ON archive_archiveentry "
        "USING GIN (to_tsvector('english', coalesce(abstract, '') || ' ' || coalesce(search_blob, '')));"
    )
    schema_editor.execute(
        "CREATE INDEX IF NOT EXISTS archive_entry_keywords_gin_idx ON archive_archiveentry "
        "USING GIN (keywords);"
    )


def drop_postgres_gin_indexes(apps, schema_editor):
    if schema_editor.connection.vendor != "postgresql":
        return
    schema_editor.execute("DROP INDEX IF EXISTS archive_entry_fts_gin_idx;")
    schema_editor.execute("DROP INDEX IF EXISTS archive_entry_keywords_gin_idx;")


class Migration(migrations.Migration):
    dependencies = [
        ("archive", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(create_postgres_gin_indexes, drop_postgres_gin_indexes),
    ]

