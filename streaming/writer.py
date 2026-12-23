"""Write scored transactions from Kafka to PostgreSQL.

    python -m streaming.writer
"""

import argparse
import json
import time
from pathlib import Path

import psycopg

from streaming import kafka, metrics
from streaming.database import connect

GROUP = "writer"
BATCH_SIZE = 500
BATCH_WAIT = 0.2
COLUMNS = [
    "trans_num", "unix_time", "card", "category", "amt",
    "score", "flagged", "threshold", "model_version", "features", "reasons",
]
INSERT = (
    f"INSERT INTO scored_transactions ({', '.join(COLUMNS)}) "
    f"VALUES ({', '.join(f'%({c})s' for c in COLUMNS)}) "
    "ON CONFLICT (trans_num) DO NOTHING"
)


def write(connection: psycopg.Connection, results: list[dict]) -> int:
    """Insert results in one database transaction. Returns how many were new."""
    rows = [
        result
        | {
            "features": json.dumps(result["features"]),
            # None (not flagged) is stored as NULL, not as the JSON value null.
            "reasons": json.dumps(result["reasons"]) if result.get("reasons") is not None else None,
        }
        for result in results
    ]
    with connection.transaction(), connection.cursor() as cursor:
        cursor.executemany(INSERT, rows)
        return cursor.rowcount


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--stop-when-idle", type=float, help="exit after this many quiet seconds")
    parser.add_argument("--timings", type=Path, help="save each transaction's times, for load tests")
    parser.add_argument("--metrics-port", type=int, default=8101, help="0 turns metrics off")
    args = parser.parse_args()

    timings = args.timings.open("w") if args.timings else None
    kafka.ensure_topics()
    consumer = kafka.make_consumer(GROUP)
    consumer.subscribe([kafka.SCORED])
    metrics.serve(args.metrics_port)
    lag = metrics.LagWatcher("writer", consumer)
    total, last_message = 0, time.monotonic()
    try:
        with connect() as connection:
            while True:
                messages = kafka.read_batch(consumer, BATCH_SIZE, BATCH_WAIT)
                lag.update()
                if messages:
                    new = write(connection, [json.loads(m.value()) for m in messages])
                    consumer.commit(asynchronous=False)
                    metrics.WRITTEN.labels("writer").inc(new)
                    metrics.record_latency("writer", messages)
                    done = time.time()
                    trips = [(m, metrics.sent_ms(m)) for m in messages]
                    for message, sent in trips:
                        if sent is not None:
                            metrics.LATENCY.labels("end_to_end").observe(max(0, done - sent / 1000))
                    if timings:
                        timings.writelines(
                            f"{json.loads(m.value())['trans_num']},{sent},{done * 1000:.0f}\n"
                            for m, sent in trips
                        )
                        timings.flush()
                    last_message = time.monotonic()
                    total += len(messages)
                    print(f"wrote {total}", flush=True)
                elif not consumer.assignment():
                    last_message = time.monotonic()  # still joining: not idle yet
                elif args.stop_when_idle and time.monotonic() - last_message > args.stop_when_idle:
                    break
    except KeyboardInterrupt:
        pass
    finally:
        consumer.close()


if __name__ == "__main__":
    main()
