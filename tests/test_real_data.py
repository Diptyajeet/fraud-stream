"""Checks on the real Kaggle files. Skipped only when they are not downloaded (CI)."""

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from features.build import build_features
from features.history import WINDOWS
from training.load import CARD, ID, TIME, load_transactions
from training.split import time_split

TRAIN, TEST = Path("data/raw/fraudTrain.csv"), Path("data/raw/fraudTest.csv")
pytestmark = pytest.mark.skipif(
    not (TRAIN.exists() and TEST.exists()), reason="Kaggle files not in data/raw"
)


@pytest.fixture(scope="module")
def files():
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("CARD_HASH_KEY", "test-only-key-" + "x" * 32)
        return load_transactions(TRAIN), load_transactions(TEST)


def test_split_on_real_files(files):
    history, test = files
    s = time_split(history, test, TIME, ID)
    assert s.train[TIME].max() < s.val[TIME].min()
    assert s.val[TIME].max() < s.test[TIME].min()
    ids = pd.concat([s.train[ID], s.val[ID], s.test[ID]])
    assert ids.is_unique and len(ids) == len(history) + len(test)


def test_why_unix_time_is_used_instead_of_the_date_column():
    df = pd.read_csv(
        TRAIN, usecols=["trans_date_trans_time", "unix_time"],
        parse_dates=["trans_date_trans_time"],
    )
    date, unix = df["trans_date_trans_time"], pd.to_datetime(df["unix_time"], unit="s")
    assert (unix + pd.DateOffset(years=7) == date).all()
    assert unix.is_monotonic_increasing
    assert not date.is_monotonic_increasing


def slow_history(card: pd.DataFrame) -> pd.DataFrame:
    """Same definitions as CardHistory, written separately: look back from each row."""
    times, amounts = card[TIME].to_numpy(), card["amt"].to_numpy()
    rows = []
    for time, amount in zip(times, amounts):
        row = {}
        for name, length in WINDOWS.items():
            inside = (times < time) & (times >= time - length)
            row[f"count_{name}"] = inside.sum()
            row[f"spend_{name}"] = amounts[inside].sum()
        before = times < time
        row["seconds_since_last"] = time - times[before].max() if before.any() else np.nan
        row["amt_vs_average"] = amount / amounts[before].mean() if before.any() else np.nan
        rows.append(row)
    return pd.DataFrame(rows)


def test_history_matches_a_separate_slow_calculation(files):
    tx = pd.concat(files, ignore_index=True)
    size = tx.groupby(CARD).size().sort_values()
    tied = tx.loc[tx.duplicated([CARD, TIME]), CARD].unique()
    assert len(tied) > 0
    sample = {*size.index[:5], *size.index[-5:], *tied[:5], *size.sample(15, random_state=0).index}
    tx = tx[tx[CARD].isin(sample)]

    fast = build_features(tx)
    for card, rows in tx.sort_values([TIME, ID]).groupby(CARD):
        expected = slow_history(rows)
        actual = fast.loc[fast[CARD] == card, expected.columns].reset_index(drop=True)
        pd.testing.assert_frame_equal(actual, expected, check_dtype=False)
