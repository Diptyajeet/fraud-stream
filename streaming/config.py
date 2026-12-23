"""Where the services are. Environment variables win over .env."""

import os

from dotenv import dotenv_values

_FILE = dotenv_values(".env")


def setting(name: str, default: str | None = None) -> str:
    value = os.environ.get(name) or _FILE.get(name) or default
    if not value:
        raise RuntimeError(f"{name} is not set: see .env.example")
    return value


def kafka_servers() -> str:
    return setting("KAFKA_SERVERS", "127.0.0.1:9092")


def redis_url() -> str:
    return setting("REDIS_URL", "redis://127.0.0.1:6379/0")


def postgres_dsn() -> str:
    host = setting("POSTGRES_HOST", "127.0.0.1")
    database = setting("POSTGRES_DB", "fraud")
    return f"postgresql://fraud:{setting('POSTGRES_PASSWORD')}@{host}:5432/{database}"


def kafka_prefix() -> str:
    """Put before topic and group names, so tests stay apart from real data."""
    return os.environ.get("KAFKA_PREFIX", "")
