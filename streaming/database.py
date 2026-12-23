"""Connect to PostgreSQL and make sure the tables exist."""

from pathlib import Path

import psycopg

from streaming.config import postgres_dsn

SCHEMA = Path(__file__).with_name("schema.sql")
SCHEMA_LOCK = 4201  # any fixed number, shared by everything that runs the schema


def connect() -> psycopg.Connection:
    connection = psycopg.connect(postgres_dsn(), autocommit=True)
    with connection.transaction():
        # Services may start together: let one create the tables at a time.
        connection.execute("SELECT pg_advisory_xact_lock(%s)", [SCHEMA_LOCK])
        connection.execute(SCHEMA.read_text())
    return connection
