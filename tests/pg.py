"""Fresh Postgres databases for tests, set up exactly as Supabase would be by our migration.
Used only when LIFED_TEST_POSTGRES is set, e.g. postgresql://postgres@127.0.0.1:5432/postgres"""
import os
import uuid
from pathlib import Path

import psycopg

ROOT = Path(__file__).resolve().parent.parent
ADMIN = os.environ.get("LIFED_TEST_POSTGRES", "")


def fresh_database() -> str:
    name = "lifed_" + uuid.uuid4().hex[:12]
    with psycopg.connect(ADMIN, autocommit=True) as c:
        c.execute(f'create database "{name}"')
    url = ADMIN.rsplit("/", 1)[0] + "/" + name
    with psycopg.connect(url, autocommit=True) as c:
        c.execute((ROOT / "tests" / "supabase_stub.sql").read_text())
        c.execute((ROOT / "supabase" / "migrations" / "0001_lifed.sql").read_text())
    return url
