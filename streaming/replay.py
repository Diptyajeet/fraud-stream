"""Read transactions for replay from the feature table. Labels are never read."""

from collections import defaultdict
from pathlib import Path

import numpy as np
import pandas as pd

from features.history import CardHistory
from streaming.messages import Transaction
from training.dataset import TABLE
from training.load import CARD, ID, TIME


def load_replay(path: Path = TABLE) -> pd.DataFrame:
    """All transactions in time order, with only the message fields."""
    df = pd.read_parquet(path, columns=[ID, TIME, CARD, "category", "log_amt"])
    df["amt"] = np.expm1(df["log_amt"]).round(2)
    return df.sort_values([TIME, ID], ignore_index=True)[list(Transaction._fields)]


def to_seconds(date: str) -> int:
    return int(pd.Timestamp(date, tz="UTC").timestamp())


def histories_before(df: pd.DataFrame, start: int) -> dict[str, CardHistory]:
    """Each card's history from every transaction before `start`."""
    histories = defaultdict(CardHistory)
    past = df[df[TIME] < start]
    for card, when, amount in zip(past[CARD], past[TIME], past["amt"]):
        histories[card].update(when, amount)
    return dict(histories)
