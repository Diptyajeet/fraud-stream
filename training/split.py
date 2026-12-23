"""Time-based split: train, then validation, then test. Never random."""

from typing import NamedTuple

import pandas as pd


class Split(NamedTuple):
    train: pd.DataFrame
    val: pd.DataFrame
    test: pd.DataFrame


def time_split(
    history: pd.DataFrame,
    test: pd.DataFrame,
    time_col: str,
    id_col: str,
    val_fraction: float = 0.2,
) -> Split:
    """Cut `history` at a timestamp into train and validation; keep `test` as is.

    The cut is a timestamp, not a row number, so transactions that share a
    timestamp always land on the same side. `id_col` breaks ties when sorting,
    which makes the result independent of the input row order.
    """
    if not 0 < val_fraction < 1:
        raise ValueError("val_fraction must be between 0 and 1")
    if history.empty or test.empty:
        raise ValueError("history and test must both contain rows")
    if history[time_col].isna().any() or test[time_col].isna().any():
        raise ValueError("missing timestamps: these rows cannot be placed in time")
    if history[time_col].max() >= test[time_col].min():
        raise ValueError("history overlaps the test period")

    history = history.sort_values([time_col, id_col], ignore_index=True)
    test = test.sort_values([time_col, id_col], ignore_index=True)
    train, val = split_at(history, time_col, validation_start(history, time_col, val_fraction))
    return Split(train, val, test)


def validation_start(history: pd.DataFrame, time_col: str, val_fraction: float):
    """Timestamp after which roughly the latest `val_fraction` of rows fall."""
    return history[time_col].sort_values().iloc[int(len(history) * (1 - val_fraction))]


def split_at(df: pd.DataFrame, time_col: str, cut) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Rows strictly before `cut`, and rows from `cut` onwards."""
    before = df[df[time_col] < cut].reset_index(drop=True)
    after = df[df[time_col] >= cut].reset_index(drop=True)
    if before.empty or after.empty:
        raise ValueError("one side of the split is empty")
    return before, after
