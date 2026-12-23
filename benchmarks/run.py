"""Load test the whole stream, from sending to saved in PostgreSQL.

    python -m benchmarks.run

Needs the Phase 4 services. Uses its own topics, Redis database 4 and PostgreSQL
database fraud_bench, and deletes them afterwards. Rebuild the plots alone with
python -m benchmarks.plot.
"""

import argparse
import json
import os
import platform
import subprocess
import sys
import threading
import time
import uuid
from contextlib import contextmanager
from pathlib import Path

PREFIX = f"bench-{uuid.uuid4().hex[:8]}."
DATABASE = "fraud_bench"
os.environ |= {
    "KAFKA_PREFIX": PREFIX,
    "REDIS_URL": "redis://127.0.0.1:6379/4",
    "MLFLOW_DISABLE_AGENT_HINT": "1",
}

import pandas as pd
import psutil
import psycopg
from redis import Redis

from benchmarks.analyse import analyse_run, max_sustained
from streaming import kafka
from streaming.config import postgres_dsn, redis_url
from streaming.messages import Transaction, encode
from streaming.replay import histories_before, load_replay, to_seconds
from streaming.state import RedisStore

START = "2013-01-01"
RATES = [100, 500, 1000, 1500, 2000, 3000]
SECONDS, REPEATS = 30, 3
WARM_UP = 2000  # transactions sent first and not measured
DRAIN_LIMIT = 180  # seconds to wait for a run to finish
RESULTS = Path("benchmarks/results")


@contextmanager
def temporary_database():
    os.environ["POSTGRES_DB"] = "fraud"
    with psycopg.connect(postgres_dsn(), autocommit=True) as admin:
        admin.execute(f"DROP DATABASE IF EXISTS {DATABASE} WITH (FORCE)")
        admin.execute(f"CREATE DATABASE {DATABASE}")
        os.environ["POSTGRES_DB"] = DATABASE
        try:
            yield
        finally:
            admin.execute(f"DROP DATABASE {DATABASE} WITH (FORCE)")


def delete_topics() -> None:
    from confluent_kafka.admin import AdminClient

    from streaming.config import kafka_servers

    names = [n for n in kafka.PARTITIONS if n.startswith(PREFIX)]
    admin = AdminClient({"bootstrap.servers": kafka_servers()})  # must outlive the requests
    for future in admin.delete_topics(names).values():
        future.result(timeout=30)


def forget_finished(redis: Redis) -> float | None:
    """Delete remembered results, which would otherwise fill Redis. Returns bytes each."""
    keys = list(redis.scan_iter("done:*", count=5000))
    size = None
    if keys:
        size = sum(redis.memory_usage(k) for k in keys[:500]) / min(500, len(keys))
    for i in range(0, len(keys), 5000):
        redis.unlink(*keys[i : i + 5000])
    return size


class Usage(threading.Thread):
    """CPU and memory of the Python services, sampled every second."""

    def __init__(self, processes: dict[str, subprocess.Popen]):
        super().__init__(daemon=True)
        self.processes, self.samples, self.stopped = processes, [], threading.Event()

    def run(self):
        # On Windows a virtual environment starts Python as a child process.
        trees = {
            name: [psutil.Process(p.pid), *psutil.Process(p.pid).children(recursive=True)]
            for name, p in self.processes.items()
        }
        for tree in trees.values():
            for p in tree:
                p.cpu_percent()
        while not self.stopped.wait(1):
            self.samples.append(
                {f"{name}_cpu": sum(p.cpu_percent() for p in tree) for name, tree in trees.items()}
                | {f"{name}_mb": sum(p.memory_info().rss for p in tree) / 2**20
                   for name, tree in trees.items()}
                | {"computer_cpu": psutil.cpu_percent()}
            )

    def finish(self) -> dict:
        self.stopped.set()
        self.join()
        return pd.DataFrame(self.samples).mean().round(1).to_dict() if self.samples else {}


def send(producer, rows: list, rate: float) -> float:
    """Send at a steady rate. Returns the start time in milliseconds."""
    begun, started = time.time() * 1000, time.perf_counter()
    for i, tx in enumerate(rows):
        if (wait := started + i / rate - time.perf_counter()) > 0:
            time.sleep(wait)
        producer.send(kafka.TRANSACTIONS, tx.card, encode(tx))
    producer.flush()
    return begun


class Timings:
    """Reads the writer's timing file as it grows."""

    def __init__(self, path: Path):
        self.file = path.open()
        self.rows, self.part = [], ""

    def wait_for(self, count: int, services: dict) -> list:
        """The next `count` rows. Fails if a service stops or time runs out."""
        deadline = time.monotonic() + DRAIN_LIMIT
        while len(self.rows) < count:
            *lines, self.part = (self.part + self.file.read()).split("\n")
            self.rows += [line.split(",") for line in lines]
            stopped = [n for n, p in services.items() if p.poll() is not None]
            if stopped or time.monotonic() > deadline:
                raise SystemExit(f"FAILED: {len(self.rows)} of {count} saved; stopped: {stopped}")
            time.sleep(0.2)
        taken, self.rows = self.rows[:count], self.rows[count:]
        return taken


def measure(name, rows, rate, seconds, producer, timings, services) -> tuple[dict, pd.DataFrame]:
    usage = Usage(services)
    usage.start()
    begun = send(producer, rows, rate)
    used = usage.finish()
    saved = timings.wait_for(len(rows), services)
    if {r[0] for r in saved} != {tx.trans_num for tx in rows}:
        raise SystemExit("FAILED: the transactions saved are not the ones sent")
    times = pd.DataFrame(
        {"run": name, "sent_ms": [int(r[1]) - begun for r in saved],
         "done_ms": [int(r[2]) - begun for r in saved]}
    ).round(0).astype({"sent_ms": int, "done_ms": int})
    return analyse_run(times, rate, seconds) | {"run": name, "usage": used}, times


def processor() -> str:
    if sys.platform == "win32":
        import winreg

        path = r"HARDWARE\DESCRIPTION\System\CentralProcessor\0"
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, path) as key:
            return winreg.QueryValueEx(key, "ProcessorNameString")[0].strip()
    return platform.processor()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--rates", type=int, nargs="+", default=RATES)
    parser.add_argument("--seconds", type=int, default=SECONDS)
    parser.add_argument("--repeats", type=int, default=REPEATS)
    parser.add_argument("--results", type=Path, default=RESULTS)
    args = parser.parse_args()
    args.results.mkdir(parents=True, exist_ok=True)

    replay, start = load_replay(), to_seconds(START)
    needed = WARM_UP + sum(args.rates) * args.seconds * args.repeats
    rows = [Transaction(*r) for r in
            replay[replay["unix_time"] >= start].head(needed).itertuples(index=False)]
    if len(rows) < needed:
        raise SystemExit(f"only {len(rows)} transactions available, {needed} needed")

    battery, memory = psutil.sensors_battery(), psutil.virtual_memory()
    environment = {
        "cpu": processor(), "logical_cpus": os.cpu_count(),
        "ram_gb": round(memory.total / 2**30, 1),
        "ram_free_gb_at_start": round(memory.available / 2**30, 1),
        "plugged_in": battery.power_plugged if battery else None,
        "os": platform.platform(), "python": platform.python_version(),
    }
    redis = Redis.from_url(redis_url())
    redis.flushdb()
    RedisStore(redis).save(histories_before(replay, start), [])
    del replay

    raw_path = args.results / "writer-timings.tmp"
    runs, all_times, services, bytes_each = [], [], {}, None
    with temporary_database():
        kafka.ensure_topics()
        try:
            for name, extra in (("scorer", []), ("writer", ["--timings", str(raw_path.resolve())])):
                services[name] = subprocess.Popen(
                    [sys.executable, "-m", f"streaming.{name}", "--metrics-port", "0", *extra],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                )
            while not raw_path.exists():
                time.sleep(0.2)
            timings, producer = Timings(raw_path), kafka.ReliableProducer()
            send(producer, rows[:WARM_UP], 500)
            timings.wait_for(WARM_UP, services)

            at = WARM_UP
            for repeat in range(1, args.repeats + 1):
                for rate in args.rates:
                    count = rate * args.seconds
                    run, times = measure(
                        f"{rate}-{repeat}", rows[at : at + count], rate, args.seconds,
                        producer, timings, services,
                    )
                    at += count
                    runs.append(run)
                    all_times.append(times)
                    print(
                        f"{rate:>5}/s #{repeat}  p50 {run['p50_ms']:>6.0f}  p95 {run['p95_ms']:>6.0f}  "
                        f"p99 {run['p99_ms']:>6.0f} ms  saved {run['saved_per_second']:>6.0f}/s  "
                        f"waiting {run['highest_waiting']:>6}  {'kept up' if run['sustained'] else 'FELL BEHIND'}",
                        flush=True,
                    )
                    bytes_each = forget_finished(redis) or bytes_each
        finally:
            for process in services.values():
                for child in psutil.Process(process.pid).children(recursive=True):
                    child.kill()
                process.kill()
                process.wait()
            delete_topics()
            redis.flushdb()
            if raw_path.exists():
                if "timings" in locals():
                    timings.file.close()
                raw_path.unlink()

    pd.concat(all_times).to_csv(args.results / "timings.csv.gz", index=False)
    from streaming.scorer import BATCH_SIZE, load_champion

    summary = {
        "data": "Kaggle kartik2112/fraud-detection (simulated), replayed",
        "measures": "from the producer sending a transaction to PostgreSQL saving it",
        "max_sustained_per_second": max_sustained(runs),
        "settings": {
            "rates": args.rates, "seconds": args.seconds, "repeats": args.repeats,
            "scorers": 1, "writers": 1, "partitions": kafka.PARTITIONS[kafka.TRANSACTIONS],
            "scorer_batch_size": BATCH_SIZE, "model": load_champion()[1],
        },
        "environment": environment,
        "redis_bytes_per_remembered_result": round(bytes_each) if bytes_each else None,
        "runs": runs,
    }
    (args.results / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print("maximum sustained rate tested:", summary["max_sustained_per_second"], "per second")
    from benchmarks.plot import draw

    draw(args.results)


if __name__ == "__main__":
    main()
