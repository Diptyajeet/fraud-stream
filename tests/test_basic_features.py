import math

import pandas as pd

from features.basic import CATEGORICAL, NUMERIC, basic_features

# 1325376018 is Sunday 2012-01-01 00:00:18 UTC; the second row is 47 hours later.
TX = pd.DataFrame(
    {
        "unix_time": [1325376018, 1325376018 + 47 * 3600],
        "amt": [0.0, 99.0],
        "category": ["travel", "home"],
        "is_fraud": [0, 1],
    }
)


def test_values_by_hand():
    f = basic_features(TX)
    assert list(f.hour) == [0, 23]
    assert list(f.weekday) == [6, 0]  # Sunday, Monday
    assert list(f.log_amt) == [0.0, math.log(100)]
    assert list(f.category) == ["travel", "home"]


def test_label_is_neither_used_nor_required():
    expected = basic_features(TX)
    assert list(expected.columns) == NUMERIC + CATEGORICAL
    pd.testing.assert_frame_equal(basic_features(TX.assign(is_fraud=[1, 0])), expected)
    pd.testing.assert_frame_equal(basic_features(TX.drop(columns="is_fraud")), expected)
