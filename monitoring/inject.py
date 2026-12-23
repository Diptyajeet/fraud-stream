"""Replay transactions with artificial drift, to prove the alarm works.

    python -m monitoring.inject --start 2013-06-29 --kind amounts

Changed transactions would spoil real card histories, so this refuses to run
unless KAFKA_PREFIX names a separate set of topics.
"""

import argparse

import numpy as np
import pandas as pd

from streaming import kafka
from streaming.config import kafka_prefix
from streaming.producer import send_all
from streaming.replay import load_replay, to_seconds
from training.load import ID, TIME


def amounts(df: pd.DataFrame) -> pd.DataFrame:
    """Everything costs 50% more: inflation, or a currency error."""
    return df.assign(amt=(df["amt"] * 1.5).round(2))


def category(df: pd.DataFrame) -> pd.DataFrame:
    """A merchant coding fault: 30% of transactions become "travel"."""
    broken = np.random.default_rng(0).random(len(df)) < 0.3
    return df.assign(category=df["category"].mask(broken, "travel"))


def hours(df: pd.DataFrame) -> pd.DataFrame:
    """A time zone bug: every time is 6 hours late."""
    return df.assign(**{TIME: df[TIME] + 6 * 3600})


KINDS = {"amounts": amounts, "category": category, "hours": hours}
# The feature that must raise the alarm for each kind.
EXPECTED = {"amounts": "log_amt", "category": "category", "hours": "hour"}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--start", required=True, help="first date to send (UTC)")
    parser.add_argument("--days", type=int, default=7)
    parser.add_argument("--kind", choices=KINDS, required=True)
    parser.add_argument("--rate", type=float, default=0, help="per second; 0 means no limit")
    args = parser.parse_args()
    if not kafka_prefix():
        raise SystemExit("Set KAFKA_PREFIX first: this must not reach the real card histories.")

    df, start = load_replay(), to_seconds(args.start)
    df = df[df[TIME].between(start, start + args.days * 86400 - 1)]
    df = KINDS[args.kind](df)
    df[ID] = "drift-" + df[ID]  # never mistaken for the original transaction
    kafka.ensure_topics()
    send_all(df, args.rate)


if __name__ == "__main__":
    main()
