"""Real Kafka, Redis and PostgreSQL. Start them first:

    docker compose up -d --wait kafka redis postgres

Uses separate topics, Redis database 1 and its own PostgreSQL database, so it
never touches the main data. Reported as skipped when the services are not running.
"""

import json
import os
import subprocess
import sys
import uuid

import pandas as pd
import pytest

from streaming.messages import Transaction, encode
from streaming.replay import load_replay, to_seconds
from tests.helpers import listening
from training.dataset import TABLE

START, COUNT = "2013-06-22", 20_000
OFF = ["--metrics-port", "0"]  # the ports may be in use by the real services
PREFIX = f"test-{uuid.uuid4().hex[:8]}."
ENV = {
    "KAFKA_PREFIX": PREFIX,
    "REDIS_URL": "redis://127.0.0.1:6379/1",
    "MLFLOW_DISABLE_AGENT_HINT": "1",
}


pytestmark = pytest.mark.skipif(
    not (TABLE.exists() and listening(9092, 6379, 5432)), reason="services are not running"
)


def start(module, *args):
    return subprocess.Popen(
        [sys.executable, "-u", "-m", module if "." in module else f"streaming.{module}", *args],
        env=os.environ | ENV, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
    )


def finish(process):
    output, _ = process.communicate(timeout=180)
    assert process.returncode == 0, output
    return output


def run(module, *args):
    return finish(start(module, *args))


def kill_after(process, word, count):
    """Force-stop a service once it reports at least `count` transactions."""
    for line in process.stdout:
        if line.startswith(word) and int(line.split()[1]) >= count:
            break
    process.kill()
    process.wait()


def send_raw(values):
    code = (
        "import sys, json; from streaming import kafka; p = kafka.ReliableProducer();"
        "[p.send(kafka.TRANSACTIONS, None, v.encode('latin1')) for v in json.load(sys.stdin)];"
        "p.flush()"
    )
    subprocess.run(
        [sys.executable, "-c", code], env=os.environ | ENV, text=True, check=True,
        input=json.dumps([v.decode("latin1") for v in values]),
    )


def dead_letters():
    from confluent_kafka import Consumer

    consumer = Consumer({
        "bootstrap.servers": "127.0.0.1:9092", "group.id": PREFIX + "check",
        "auto.offset.reset": "earliest",
    })
    consumer.subscribe([PREFIX + "transactions.dead-letter"])
    try:
        return {m.value(): dict(m.headers())["reason"].decode() for m in consumer.consume(10, 20)}
    finally:
        consumer.close()


@pytest.fixture
def redis():
    from redis import Redis

    client = Redis.from_url(ENV["REDIS_URL"])
    yield client
    client.flushdb()  # database 1 belongs to this test


@pytest.fixture
def topics():
    from confluent_kafka.admin import AdminClient

    yield
    admin = AdminClient({"bootstrap.servers": "127.0.0.1:9092"})
    names = [t for t in admin.list_topics(timeout=10).topics if t.startswith(PREFIX)]
    for future in admin.delete_topics(names).values():
        future.result(timeout=30)


def test_forced_restart_duplicates_and_bad_messages(database, redis, topics):
    run("seed", "--start", START, "--reset")
    run("producer", "--start", START, "--limit", str(COUNT))

    # Kill the writer, then the scorer, partway through. Neither can tidy up.
    scorer, writer = start("scorer", *OFF), start("writer", *OFF)
    kill_after(writer, "wrote", COUNT // 10)
    kill_after(scorer, "scored", COUNT // 4)
    done = sum(1 for _ in redis.scan_iter("done:*", count=1000))
    written = database.execute("SELECT count(*) FROM scored_transactions").fetchone()[0]
    assert 0 < done < COUNT, "the scorer was not stopped partway"
    assert 0 < written < COUNT, "the writer was not stopped partway"

    # Send 2,000 transactions again, and three bad messages.
    run("producer", "--start", START, "--limit", "2000")
    replay = load_replay()
    sample = replay[replay.unix_time >= to_seconds(START)].head(COUNT)
    first = Transaction(*next(sample.itertuples(index=False)))
    bad = [b"{oops", encode(first._replace(trans_num="x", amt=-1.0)),
           encode(first._replace(trans_num="late", unix_time=5))]
    send_raw(bad)

    run("scorer", *OFF, "--stop-when-idle", "5")
    run("writer", *OFF, "--stop-when-idle", "5")

    reasons = dead_letters()
    assert set(reasons) == set(bad)
    assert "older" in reasons[bad[2]]

    rows = database.execute(
        "SELECT trans_num, score, features, flagged, reasons FROM scored_transactions"
    ).fetchall()
    assert len(rows) == COUNT
    offline = pd.read_parquet(TABLE, filters=[("trans_num", "in", list(sample.trans_num))])
    offline = offline.set_index("trans_num").loc[[r[0] for r in rows]]
    assert set(sample.trans_num) == set(offline.index)

    from streaming.scorer import load_champion

    model, _ = load_champion()
    assert [r[1] for r in rows] == model.score_rows(offline).tolist()
    streamed = pd.DataFrame([r[2] for r in rows], index=offline.index)
    pd.testing.assert_frame_equal(
        streamed, offline[streamed.columns], check_dtype=False, check_exact=True
    )
    for *_, flagged, reasons in rows:
        assert (1 <= len(reasons) <= 3) if flagged else reasons is None
