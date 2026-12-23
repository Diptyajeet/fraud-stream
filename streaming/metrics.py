"""Numbers each service publishes for Prometheus to collect.

Transactions are counted only after their Kafka position is committed. Every metric has
a label, so a service publishes only the ones it has used.
"""

import time

from confluent_kafka import OFFSET_INVALID, Consumer
from prometheus_client import Counter, Gauge, Histogram, start_http_server

from streaming.config import setting

LATENCY_BUCKETS = [0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10, 30, 60, 300]
LAG_EVERY = 5  # seconds

TRANSACTIONS = Counter(
    "fraud_transactions", "Messages by outcome: new, repeated or rejected", ["outcome"]
)
FLAGGED = Counter("fraud_flagged", "New transactions flagged as fraud", ["service"])
WRITTEN = Counter("fraud_rows_written", "New rows in PostgreSQL", ["service"])
LATENCY = Histogram(
    "fraud_latency_seconds",
    "From a message entering Kafka to this service finishing with it",
    ["service"],
    buckets=LATENCY_BUCKETS,
)
LAG = Gauge("fraud_kafka_lag", "Messages waiting to be processed", ["service"])


def serve(port: int) -> None:
    """Publish on http://127.0.0.1:port/metrics. Port 0 turns this off."""
    if port:
        # In a container, METRICS_HOST lets Prometheus connect from its own container.
        start_http_server(port, addr=setting("METRICS_HOST", "127.0.0.1"))


def record_scored(summary, messages: list) -> None:
    TRANSACTIONS.labels("new").inc(summary.new)
    TRANSACTIONS.labels("repeated").inc(summary.repeated)
    TRANSACTIONS.labels("rejected").inc(summary.rejected)
    FLAGGED.labels("scorer").inc(summary.flagged)
    record_latency("scorer", messages)


def sent_ms(message) -> int | None:
    """When the original transaction was sent, as passed on by the scorer."""
    return next((int(v) for k, v in message.headers() or [] if k == "sent_ms"), None)


def record_latency(service: str, messages: list) -> None:
    now = time.time()
    for message in messages:
        LATENCY.labels(service).observe(max(0, now - message.timestamp()[1] / 1000))


class LagWatcher:
    """Updates the lag every few seconds, because asking Kafka takes time."""

    def __init__(self, service: str, consumer: Consumer):
        self.gauge, self.consumer, self.next = LAG.labels(service), consumer, 0.0

    def update(self) -> None:
        if time.monotonic() < self.next:
            return
        self.next = time.monotonic() + LAG_EVERY
        assigned = self.consumer.assignment()
        if not assigned:
            return
        committed = self.consumer.committed(assigned, timeout=5)
        total = 0
        for partition in committed:
            first, end = self.consumer.get_watermark_offsets(partition, timeout=5)
            done = first if partition.offset == OFFSET_INVALID else partition.offset
            total += max(0, end - done)
        self.gauge.set(total)
