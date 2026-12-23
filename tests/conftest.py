import os

import pytest

from tests.helpers import listening


@pytest.fixture(autouse=True)
def card_key(monkeypatch):
    """Tests use their own key, never the real one in .env."""
    monkeypatch.setenv("CARD_HASH_KEY", "test-only-key-" + "x" * 32)


@pytest.fixture
def database(monkeypatch):
    """A connection to a new, empty PostgreSQL database, deleted afterwards."""
    if not listening(5432):
        pytest.skip("PostgreSQL is not running")
    import psycopg

    from streaming.config import postgres_dsn
    from streaming.database import connect

    name = f"fraud_test_{os.getpid()}"
    monkeypatch.setenv("POSTGRES_DB", "fraud")
    admin = psycopg.connect(postgres_dsn(), autocommit=True)
    admin.execute(f"DROP DATABASE IF EXISTS {name} WITH (FORCE)")
    admin.execute(f"CREATE DATABASE {name}")
    monkeypatch.setenv("POSTGRES_DB", name)
    with connect() as connection:
        yield connection
    admin.execute(f"DROP DATABASE {name} WITH (FORCE)")
    admin.close()
