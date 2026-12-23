"""Population stability index: how far a feature has moved from training.

Each feature is cut into fixed ranges chosen on training data. PSI compares the
share of transactions in each range, then and now. 0 means identical.
"""

import numpy as np
import pandas as pd

VALUES = {"hour": list(range(24)), "weekday": list(range(7))}


def make_bins(feature: str, values: pd.Series) -> dict:
    """Ranges with about equal shares of `values`, or one bin per distinct value."""
    if feature in VALUES:
        return {"values": VALUES[feature]}
    if feature == "category":
        return {"values": sorted(values.unique().tolist())}
    return {"edges": np.unique(values.quantile(np.arange(0.1, 1, 0.1))).tolist()}


def histogram(values: pd.Series, bins: dict) -> np.ndarray:
    """Count per bin. The last count holds missing or never-seen values."""
    if "values" in bins:
        position = {v: i for i, v in enumerate(bins["values"])}
        index = values.map(position)
        size = len(bins["values"])
    else:
        present = values.astype(float)
        index = pd.Series(np.searchsorted(bins["edges"], present, side="right"), values.index)
        index = index.where(present.notna())
        size = len(bins["edges"]) + 1
    return np.bincount(index.fillna(size).astype(int), minlength=size + 1)


def psi(expected: np.ndarray, actual: np.ndarray) -> float:
    """Half a transaction is added to each bin, so empty bins do not give infinity."""
    e = (np.asarray(expected) + 0.5) / (np.sum(expected) + 0.5 * len(expected))
    a = (np.asarray(actual) + 0.5) / (np.sum(actual) + 0.5 * len(actual))
    return float(((a - e) * np.log(a / e)).sum())
