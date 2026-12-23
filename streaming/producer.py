"""Replay transactions into Kafka in time order.

    python -m streaming.producer --start 2013-06-22 --limit 10000 --rate 500
"""

import argparse
import time

from streaming import kafka
from streaming.messages import Transaction, encode
from streaming.replay import load_replay, to_seconds
from training.load import TIME


def send_all(df, rate: float = 0) -> None:
    """Send rows in order, at most `rate` per second (0 means no limit)."""
    producer = kafka.ReliableProducer()
    started = time.perf_counter()
    for i, row in enumerate(df.itertuples(index=False)):
        if rate and (wait := started + i / rate - time.perf_counter()) > 0:
            time.sleep(wait)
        tx = Transaction(*row)
        # The card is the key, so all its transactions share a partition, in order.
        producer.send(kafka.TRANSACTIONS, tx.card, encode(tx))
    producer.flush()
    print(f"sent {len(df)} in {time.perf_counter() - started:.1f} s")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--start", required=True, help="first date to send (UTC), as in unix_time")
    parser.add_argument("--limit", type=int, default=10_000, help="how many to send")
    parser.add_argument("--rate", type=float, default=0, help="per second; 0 means no limit")
    args = parser.parse_args()

    df = load_replay()
    df = df[df[TIME] >= to_seconds(args.start)].head(args.limit)
    kafka.ensure_topics()
    send_all(df, args.rate)


if __name__ == "__main__":
    main()
