"""These tests must fail if a feature can see the future, itself or the label."""

import numpy as np
import pandas as pd
import pytest

from features.build import FEATURES, build_features


def make(n=400, seed=0):
    rng = np.random.default_rng(seed)
    return pd.DataFrame(
        {
            "trans_num": [f"t{i:04d}" for i in range(n)],
            # Few distinct times, so some transactions share a second.
            "unix_time": 1325376000 + np.sort(rng.integers(0, 200, n)) * 5000,
            "card": rng.choice(["a", "b", "c"], n),
            "category": rng.choice(["home", "travel"], n),
            "amt": rng.uniform(1, 500, n).round(2),
            "lat": 40.0, "long": -75.0,
            "merch_lat": 40.5, "merch_long": -75.5,
            "is_fraud": rng.integers(0, 2, n),
        }
    )


TX = make()
CUT = TX.unix_time.iloc[200]


def past(table):
    return table[table.unix_time < CUT].reset_index(drop=True)


def assert_ignores_future(build):
    expected = past(build(TX))
    future = TX.unix_time >= CUT
    changed = TX.assign(amt=TX.amt.where(~future, 99999.0), card=TX.card.where(~future, "a"))
    pd.testing.assert_frame_equal(past(build(changed)), expected)
    pd.testing.assert_frame_equal(past(build(TX[~future])), expected)


def test_future_transactions_do_not_change_past_features():
    assert_ignores_future(build_features)


def leaky_average(tx):
    out = build_features(tx)
    amt = tx.set_index("trans_num").amt.reindex(out.trans_num).to_numpy()
    average = pd.Series(amt).groupby(out.card).transform("mean")  # whole file
    return out.assign(amt_vs_average=amt / average)


def leaky_next_gap(tx):
    out = build_features(tx)
    return out.assign(seconds_since_last=-out.groupby("card").unix_time.diff(-1))


@pytest.mark.parametrize("leaky", [leaky_average, leaky_next_gap])
def test_the_check_above_catches_leaky_features(leaky):
    with pytest.raises(AssertionError):
        assert_ignores_future(leaky)


def test_own_amount_only_affects_own_amount_features():
    last = TX.trans_num.iloc[-1]
    changed = TX.assign(amt=TX.amt.where(TX.trans_num != last, 12345.0))
    before, after = build_features(TX), build_features(changed)
    own = ["log_amt", "amt_vs_average"]
    pd.testing.assert_frame_equal(before.drop(columns=own), after.drop(columns=own))


def test_labels_do_not_affect_features():
    flipped = TX.assign(is_fraud=1 - TX.is_fraud)
    pd.testing.assert_frame_equal(
        build_features(flipped)[FEATURES], build_features(TX)[FEATURES]
    )


def test_cards_do_not_affect_each_other():
    together = build_features(TX)
    alone = build_features(TX[TX.card == "b"])
    pd.testing.assert_frame_equal(
        together[together.card == "b"].reset_index(drop=True), alone
    )


def test_input_order_and_ties_do_not_matter():
    assert TX.duplicated(["card", "unix_time"]).any()  # the data does contain ties
    expected = build_features(TX)
    shuffled = TX.sample(frac=1, random_state=1)
    pd.testing.assert_frame_equal(build_features(shuffled), expected)
    # Renaming ids reverses the order inside each tie.
    renamed = TX.assign(trans_num=TX.trans_num.to_numpy()[::-1])
    a = build_features(renamed).sort_values(["unix_time", "card", "log_amt"])
    b = expected.sort_values(["unix_time", "card", "log_amt"])
    pd.testing.assert_frame_equal(
        a[FEATURES].reset_index(drop=True), b[FEATURES].reset_index(drop=True)
    )
