import pandas as pd
import pytest

from training.split import time_split


def make(start, periods, prefix):
    return pd.DataFrame(
        {
            "t": pd.date_range(start, periods=periods, freq="h"),
            "id": [f"{prefix}{i:03d}" for i in range(periods)],
        }
    )


HISTORY = make("2020-01-01", 100, "h")
TEST = make("2020-02-01", 20, "t")


def split(history=HISTORY, test=TEST, **kwargs):
    return time_split(history, test, "t", "id", **kwargs)


def test_periods_are_in_order():
    s = split()
    assert s.train.t.max() < s.val.t.min()
    assert s.val.t.max() < s.test.t.min()


def test_sizes_and_no_row_lost_or_repeated():
    s = split()
    assert (len(s.train), len(s.val), len(s.test)) == (80, 20, 20)
    ids = pd.concat(s).id
    assert ids.is_unique
    assert set(ids) == set(HISTORY.id) | set(TEST.id)


def test_input_order_does_not_matter():
    # Include tied timestamps: these are what the id tie-break is for.
    history = HISTORY.assign(t=HISTORY.t.dt.floor("4h"))
    expected = split(history)
    actual = split(history.sample(frac=1, random_state=1), TEST.sample(frac=1, random_state=2))
    for a, b in zip(actual, expected):
        pd.testing.assert_frame_equal(a, b)


def test_equal_timestamps_stay_together():
    history = HISTORY.copy()
    history.loc[70:89, "t"] = history.loc[70, "t"]  # tie spans the 80% cut
    s = split(history)
    assert set(s.train.t).isdisjoint(s.val.t)
    assert len(s.train) == 70


def test_overlap_with_test_is_rejected():
    with pytest.raises(ValueError, match="overlaps"):
        split(test=make("2020-01-04", 20, "t"))


def test_boundary_timestamp_shared_with_test_is_rejected():
    with pytest.raises(ValueError, match="overlaps"):
        split(test=make(HISTORY.t.max(), 5, "t"))


def test_missing_timestamp_is_rejected():
    history = HISTORY.copy()
    history.loc[3, "t"] = pd.NaT
    with pytest.raises(ValueError, match="missing timestamps"):
        split(history)


@pytest.mark.parametrize("fraction", [0, 1, -0.1])
def test_bad_fraction_is_rejected(fraction):
    with pytest.raises(ValueError, match="val_fraction"):
        split(val_fraction=fraction)
