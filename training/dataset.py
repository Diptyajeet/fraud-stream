"""Load the feature table for modelling.

`load_periods` filters test rows out while reading, so tuning cannot see them.
Only training/final_test.py calls `load_test`. Retraining uses `load_before`, which
simulates time moving on into the test period.
"""

from pathlib import Path
from typing import NamedTuple

import numpy as np
import pandas as pd

from training.load import CARD, TIME
from training.split import split_at, validation_start

TABLE = Path("data/processed/features.parquet")
VAL_FRACTION = 0.2
NEW_CARD_SECONDS = 30 * 24 * 3600


class Periods(NamedTuple):
    train: pd.DataFrame  # fit models and encoders
    tune: pd.DataFrame  # early stopping and settings
    select: pd.DataFrame  # calibration, threshold, model comparison


def mark_new_cards(df: pd.DataFrame, earlier: pd.DataFrame | None = None) -> pd.Series:
    """True while a card is under 30 days old, looking only at the past.

    Cards seen in the first 30 days of data are never marked: they may be old
    cards whose earlier history we simply do not have.
    """
    seen = df[[CARD, TIME]] if earlier is None else pd.concat([earlier, df])[[CARD, TIME]]
    first = df[CARD].map(seen.groupby(CARD)[TIME].min())
    arrived_later = first > seen[TIME].min() + NEW_CARD_SECONDS
    return arrived_later & (df[TIME] - first < NEW_CARD_SECONDS)


def _read(path: Path, source: str, columns=None) -> pd.DataFrame:
    return pd.read_parquet(path, filters=[("source", "==", source)], columns=columns)


def _add_columns(df: pd.DataFrame, earlier=None) -> pd.DataFrame:
    return df.assign(
        amt=np.expm1(df["log_amt"]).round(2), new_card=mark_new_cards(df, earlier)
    )


def load_periods(path: Path = TABLE) -> Periods:
    history = _add_columns(_read(path, "history"))
    train, val = split_at(history, TIME, validation_start(history, TIME, VAL_FRACTION))
    middle = val[TIME].min() + (val[TIME].max() - val[TIME].min()) // 2
    return Periods(train, *split_at(val, TIME, middle))


def load_before(end: int, path: Path = TABLE) -> pd.DataFrame:
    """Every row before `end`, for retraining. Later rows are not read at all."""
    df = pd.read_parquet(path, filters=[(TIME, "<", end)])
    return _add_columns(df.reset_index(drop=True))


def load_test(path: Path = TABLE) -> pd.DataFrame:
    earlier = _read(path, "history", [CARD, TIME])
    return _add_columns(_read(path, "test"), earlier)
