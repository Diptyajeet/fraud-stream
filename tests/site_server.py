"""The website with made-up alerts and a stand-in model, for the browser tests.

    python -m tests.site_server

It uses its own database, made again at each start, so real reviews are never touched.
"""

import json
import os

import psycopg
import uvicorn

os.environ["CARD_HASH_KEY"] = "test-only-key-" + "x" * 32
PORT = int(os.environ.get("SITE_PORT", 8002))
NAME = f"fraud_browser_test_{PORT}"


def seed() -> None:
    from streaming.config import postgres_dsn
    from streaming.database import connect
    from streaming.writer import write
    from tests.test_dashboard import result

    os.environ["POSTGRES_DB"] = "fraud"
    with psycopg.connect(postgres_dsn(), autocommit=True) as admin:
        admin.execute(f"DROP DATABASE IF EXISTS {NAME} WITH (FORCE)")
        admin.execute(f"CREATE DATABASE {NAME}")
    os.environ["POSTGRES_DB"] = NAME

    limits = {"log_amt": (0.02, False), "hour": (0.31, True), "count_7d": (0.05, False)}
    check = {
        "window_end": 1372500000, "status": "drift", "rows": 5000,
        "alert_rate": {"value": 0.006, "low": 0.002, "high": 0.01, "unusual": False},
        "features": {n: {"psi": p, "limit": 0.1, "drifted": d} for n, (p, d) in limits.items()},
    }
    with connect() as connection:
        write(connection, [
            result(i, flagged=i % 3 != 0, unix_time=1372500000 + i * 7200,
                   category="shopping_net" if i % 2 else "grocery_pos", amt=100.0 + i * 10)
            for i in range(45)  # 30 flagged: two pages
        ])
        connection.execute(
            "INSERT INTO drift_checks (window_end, status, result) VALUES (1, 'drift', %s)",
            [json.dumps(check)],
        )


if __name__ == "__main__":
    from api.main import create_app
    from streaming.scorer import Scorer
    from tests.helpers import FakeExplainer, FakeModel, MemoryStore

    seed()
    store = MemoryStore()
    store.client = type("Client", (), {"ping": lambda self: True})()
    app = create_app(lambda: Scorer(FakeModel(), "test/1", store, FakeExplainer()))
    uvicorn.run(app, host="127.0.0.1", port=PORT, log_level="warning")
