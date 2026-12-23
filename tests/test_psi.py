import math

import numpy as np
import pandas as pd
import pytest

from monitoring.psi import histogram, make_bins, psi


def test_psi_by_hand():
    # 100 rows each: shares 0.8/0.2 became 0.5/0.5. Adding 0.5 to each count of 101.
    expected = (50.5 - 80.5) / 101 * math.log(50.5 / 80.5)
    expected += (50.5 - 20.5) / 101 * math.log(50.5 / 20.5)
    assert psi(np.array([80, 20]), np.array([50, 50])) == pytest.approx(expected)
    assert expected == pytest.approx(0.406, abs=0.001)


def test_same_shape_is_zero_and_empty_bins_are_finite():
    assert psi(np.array([10, 30]), np.array([10, 30])) == 0
    assert math.isfinite(psi(np.array([100, 0]), np.array([0, 100])))
    assert psi(np.array([100, 0]), np.array([0, 100])) > 1


def test_numeric_bins_and_missing_values():
    bins = {"edges": [10, 20]}
    values = pd.Series([5, 10, 15, 20, 99, None])
    # below 10 | 10 to 20 | 20 and over | missing
    assert list(histogram(values, bins)) == [1, 2, 2, 1]


def test_missing_values_from_json_are_counted():
    assert list(histogram(pd.Series([None, None, 5.0], dtype=object), {"edges": [10]})) == [1, 0, 2]


def test_new_category_is_counted_as_other():
    bins = make_bins("category", pd.Series(["home", "travel", "home"]))
    assert list(histogram(pd.Series(["home", "crypto"]), bins)) == [1, 0, 1]


def test_bins_hold_equal_shares_of_training_data():
    values = pd.Series(np.random.default_rng(0).normal(size=10_000))
    counts = histogram(values, make_bins("log_amt", values))
    assert len(counts) == 11 and counts[-1] == 0
    assert all(abs(c - 1000) <= 1 for c in counts[:-1])
