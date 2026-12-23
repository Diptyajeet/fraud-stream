"""One-time jobs that `docker compose up` runs before and after the services start.

    python -m setup_project prepare   # data checks, features, model, database
    python -m setup_project demo      # replay one week of transactions, once

Both skip work that is already done. The test set is never scored here.
"""

import json
import os
import shutil
import sys
from pathlib import Path

RAW = [Path("data/raw/fraudTrain.csv"), Path("data/raw/fraudTest.csv")]
SETTINGS = Path(__file__).parent / "reports/phase3_validation.json"
DEMO_START, DEMO_COUNT = "2013-06-22", 20_000


def check_data() -> None:
    missing = [path.name for path in RAW if not path.exists()]
    if missing:
        raise SystemExit(
            f"\nMISSING DATA: {', '.join(missing)}\n"
            "Download https://www.kaggle.com/datasets/kartik2112/fraud-detection\n"
            "and put fraudTrain.csv and fraudTest.csv in data/raw/, then start again.\n"
        )


def build_table() -> None:
    from features import build

    if build.OUTPUT.exists():
        print("Features: already built")
        return
    print("Features: building, about a minute ...")
    build.main()


def train_model() -> None:
    """Train once with the settings that the Phase 3 search chose."""
    from training.dataset import load_periods
    from training.registry import CHAMPION, TRACKING, Registry
    from training.train_xgboost import REPORT_PATH, finish, fit_xgboost, register

    if Registry().number(CHAMPION):
        print("Model: already trained")
        return
    print("Model: training ...")
    report = json.loads(SETTINGS.read_text())
    best = report["best_trial"]
    periods = load_periods()
    trees, _ = fit_xgboost(periods, best["features"], best["settings"])
    model, result = finish(trees, periods)
    if not REPORT_PATH.exists():  # retraining reads the settings from here
        REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(SETTINGS, REPORT_PATH)
    register(model, best, [best], {"xgboost": result}, periods, TRACKING)
    here, there = (
        r["metrics"]["all"]["pr_auc"] for r in (result, report["results"]["xgboost"])
    )
    print(f"Model: validation PR-AUC {here:.4f} (Phase 3 report: {there:.4f})")


def create_database() -> None:
    import psycopg
    from psycopg import sql

    from streaming.config import postgres_dsn
    from streaming.database import connect

    name = os.environ.get("POSTGRES_DB", "fraud")
    os.environ["POSTGRES_DB"] = "fraud"  # the one PostgreSQL creates itself
    with psycopg.connect(postgres_dsn(), autocommit=True) as admin:
        found = admin.execute("SELECT 1 FROM pg_database WHERE datname = %s", [name]).fetchone()
        if not found:
            admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
    os.environ["POSTGRES_DB"] = name
    connect().close()


def prepare() -> None:
    check_data()
    create_database()
    build_table()
    train_model()
    print("Setup finished.")


def demo() -> None:
    """Safe to stop and repeat: a repeated transaction changes nothing."""
    from redis import Redis

    from streaming import kafka
    from streaming.config import redis_url
    from streaming.producer import send_all
    from streaming.replay import histories_before, load_replay, to_seconds
    from streaming.state import RedisStore

    client = Redis.from_url(redis_url(), decode_responses=True)
    stage = client.get("demo")
    if stage == "sent":
        print("Demo week: already sent")
        return
    replay, start = load_replay(), to_seconds(DEMO_START)
    if stage is None:
        # Before the first message only. Later it would undo what the scorer saved.
        RedisStore(client).save(histories_before(replay, start), [])
        client.set("demo", "seeded")
    kafka.ensure_topics()
    send_all(replay[replay["unix_time"] >= start].head(DEMO_COUNT))
    client.set("demo", "sent")
    print("Demo week sent. Alerts: http://127.0.0.1:8501")


if __name__ == "__main__":
    jobs = {"prepare": prepare, "demo": demo}
    if len(sys.argv) != 2 or sys.argv[1] not in jobs:
        raise SystemExit(__doc__)
    jobs[sys.argv[1]]()
