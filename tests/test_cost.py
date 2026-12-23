import numpy as np
import pytest

from training.cost import best_threshold, total_cost

# score   fraud  amount
# 0.9     yes    100
# 0.8     no      50
# 0.7     yes     30
# 0.2     yes      3
Y, AMT, S = [1, 0, 1, 1], [100, 50, 30, 3], [0.9, 0.8, 0.7, 0.2]


def test_total_cost_by_hand():
    # Flag the top two: miss 30 + 3, and pay for two reviews.
    assert total_cost(Y, AMT, [1, 1, 0, 0], 5) == 33 + 10
    assert total_cost(Y, AMT, [0, 0, 0, 0], 5) == 133


@pytest.mark.parametrize(
    "review, expected",
    [
        # Cost of flagging the top 0, 1, 2, 3, 4:
        (5, 0.7),  # 133, 38, 43, 18, 20
        (2, 0.2),  # 133, 35, 37, 9, 8
        (20, 0.9),  # 133, 53, 73, 63, 80
        (200, float("inf")),  # 133, 233, ... so flag nothing
    ],
)
def test_best_threshold_by_hand(review, expected):
    assert best_threshold(Y, AMT, S, review) == expected


def test_equal_scores_are_flagged_together():
    # Flagging only the first would cost 1, but no threshold can do that.
    threshold = best_threshold([1, 0, 0], [10, 10, 10], [0.5, 0.5, 0.5], 1)
    assert threshold == 0.5
    assert total_cost([1, 0, 0], [10] * 3, np.array([0.5] * 3) >= threshold, 1) == 3


def random_case(seed):
    rng = np.random.default_rng(seed)
    y = rng.integers(0, 2, 60)
    return y, rng.uniform(1, 100, 60), np.round(rng.uniform(0, 1, 60) * 0.7 + y * 0.3, 2)


@pytest.mark.parametrize("seed", range(5))
def test_matches_trying_every_threshold(seed):
    y, amt, s = random_case(seed)
    chosen = total_cost(y, amt, s >= best_threshold(y, amt, s, 20), 20)
    assert chosen == pytest.approx(min(total_cost(y, amt, s >= t, 20) for t in [*s, np.inf]))


@pytest.mark.parametrize("seed", range(5))
def test_dearer_reviews_never_mean_more_flags(seed):
    y, amt, s = random_case(seed)
    flags = [(s >= best_threshold(y, amt, s, r)).sum() for r in (0, 1, 5, 20, 80, 200)]
    assert flags == sorted(flags, reverse=True)
