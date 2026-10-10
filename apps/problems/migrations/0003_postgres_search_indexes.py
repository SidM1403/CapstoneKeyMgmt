"""Enables pg_trgm and GIN indexes on PostgreSQL while remaining safe on SQLite."""

from django.db import migrations


def create_postgres_indexes(apps, schema_editor):
    if schema_editor.connection.vendor != "postgresql":
        return
    schema_editor.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm;")
    schema_editor.execute(
        "CREATE INDEX IF NOT EXISTS idx_problem_tags_gin "
        "ON problems_problemstatement USING gin (tags);"
    )
    schema_editor.execute(
        "CREATE INDEX IF NOT EXISTS idx_problem_skills_gin "
        "ON problems_problemstatement USING gin (required_skills);"
    )
    schema_editor.execute(
        "CREATE INDEX IF NOT EXISTS idx_problem_fts_gin "
        "ON problems_problemstatement USING gin ("
        "to_tsvector('english', coalesce(title, '') || ' ' || "
        "coalesce(description, '') || ' ' || coalesce(department, ''))"
        ");"
    )


def drop_postgres_indexes(apps, schema_editor):
    if schema_editor.connection.vendor != "postgresql":
        return
    schema_editor.execute("DROP INDEX IF EXISTS idx_problem_fts_gin;")
    schema_editor.execute("DROP INDEX IF EXISTS idx_problem_skills_gin;")
    schema_editor.execute("DROP INDEX IF EXISTS idx_problem_tags_gin;")


class Migration(migrations.Migration):
    dependencies = [
        ("problems", "0002_initial"),
    ]

    operations = [
        migrations.RunPython(create_postgres_indexes, reverse_code=drop_postgres_indexes),
    ]

