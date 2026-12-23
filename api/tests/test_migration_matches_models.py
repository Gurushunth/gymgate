"""Checks supabase/migrations against app/models.py so the two never drift.

Runs only when MIGRATED_DATABASE_URL points at a Postgres database the migrations were applied to, e.g.
    psql ... -f supabase/tests/supabase_stub.sql -f supabase/migrations/*.sql
    MIGRATED_DATABASE_URL=postgresql+asyncpg://postgres@localhost:54329/gymgate pytest tests/test_migration_matches_models.py
"""

import os

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from app.models import Base

URL = os.environ.get("MIGRATED_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="MIGRATED_DATABASE_URL not set")


async def test_columns_and_nullability_match():
    engine = create_async_engine(URL)
    async with engine.connect() as conn:
        rows = (
            await conn.execute(
                text(
                    "select table_name, column_name, is_nullable from information_schema.columns "
                    "where table_schema = 'public'"
                )
            )
        ).all()
    await engine.dispose()
    db_cols = {(t, c): n == "YES" for t, c, n in rows}
    problems = []
    for table in Base.metadata.sorted_tables:
        for col in table.columns:
            key = (table.name, col.name)
            if key not in db_cols:
                problems.append(f"missing in migration: {table.name}.{col.name}")
            elif db_cols[key] != col.nullable and not col.primary_key:
                problems.append(f"nullability differs: {table.name}.{col.name} model={col.nullable} db={db_cols[key]}")
    model_cols = {(t.name, c.name) for t in Base.metadata.sorted_tables for c in t.columns}
    for key in db_cols:
        if key not in model_cols:
            problems.append(f"missing in models: {key[0]}.{key[1]}")
    assert not problems, "\n".join(problems)
