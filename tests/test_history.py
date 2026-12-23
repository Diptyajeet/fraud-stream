import json

import pytest

from features.history import DAY, HOUR, HISTORY_FEATURES, CardHistory


def replay(*transactions):
    history, rows = CardHistory(), []
    for time, amount in transactions:
        rows.append(history.features(time, amount))
        history.update(time, amount)
    return rows


# Worked by hand. At D, the earlier ones are exactly 7 days, 24 hours and 1 hour
# old, so all count. One second later, at E, each has left its window.
#            time          amount
A = (0,                    10.0)
B = (6 * DAY,              20.0)
C = (7 * DAY - HOUR,       30.0)
D = (7 * DAY,              60.0)
E = (7 * DAY + 1,          40.0)

# count/spend 1h, count/spend 24h, count/spend 7d, seconds since last, amount/average
EXPECTED = [
    (0, 0,  0, 0,   0, 0,    None,    None),
    (0, 0,  0, 0,   1, 10,   6 * DAY, 20 / 10),
    (0, 0,  1, 20,  2, 30,   23 * HOUR, 30 / 15),
    (1, 30, 2, 50,  3, 60,   HOUR,    60 / 20),
    (1, 60, 2, 90,  3, 110,  1,       40 / 30),
]


def test_hand_worked_example():
    for actual, expected in zip(replay(A, B, C, D, E), EXPECTED, strict=True):
        assert actual == pytest.approx(dict(zip(HISTORY_FEATURES, expected, strict=True)))


def test_long_gap_empties_windows_but_keeps_average_and_last_time():
    last = replay((0, 10.0), (30 * DAY, 50.0))[-1]
    assert last["count_7d"] == 0 and last["spend_7d"] == 0
    assert last["seconds_since_last"] == 30 * DAY
    assert last["amt_vs_average"] == 5


def test_same_second_transactions_do_not_see_each_other():
    _, x, y, z = replay((0, 10.0), (100, 20.0), (100, 20.0), (100, 20.0))
    assert x == y == z
    assert x["count_1h"] == 1 and x["seconds_since_last"] == 100


def test_first_transactions_in_the_same_second_have_no_history():
    first, second = replay((5, 10.0), (5, 10.0))
    assert first == second
    assert second["seconds_since_last"] is None and second["amt_vs_average"] is None


def test_reading_features_does_not_change_state():
    history = CardHistory()
    history.update(0, 10.0)
    assert history.features(50, 5.0) == history.features(50, 5.0)


def test_only_seven_days_are_kept():
    history = CardHistory()
    for day in range(100):
        history.update(day * DAY, 1.0)
    assert len(history.recent) == 8  # days 92 to 99: exactly 7 days old still counts


def test_out_of_order_is_rejected():
    history = CardHistory()
    history.update(100, 1.0)
    with pytest.raises(ValueError, match="time order"):
        history.features(99, 1.0)
    with pytest.raises(ValueError, match="time order"):
        history.update(99, 1.0)


def test_history_survives_saving_at_any_point():
    transactions = [A, B, C, D, D, E, (60 * DAY, 5.0)]
    expected = replay(*transactions)
    for stop in range(len(transactions)):
        history = CardHistory()
        for t in transactions[:stop]:
            history.update(*t)
        history = CardHistory.from_dict(json.loads(json.dumps(history.to_dict())))
        for t, row in zip(transactions[stop:], expected[stop:]):
            assert history.features(*t) == row
            history.update(*t)
