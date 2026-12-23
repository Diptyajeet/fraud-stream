import math

import pytest

from features.build import FEATURES
from features.wording import describe

EXAMPLES = {
    "log_amt": [(math.log1p(1701.81), "Amount of 1,701.81")],
    "category": [("misc_net", "Purchase type: other (online)"), ("new_one", "Purchase type: new_one")],
    "hour": [(0, "Made between 00:00 and 00:59"), (23, "Made between 23:00 and 23:59")],
    "weekday": [(0, "Made on a Monday"), (6, "Made on a Sunday")],
    "distance_km": [(78.2, "78 km from the card holder's home")],
    "count_1h": [(0, "No other transactions on this card in the previous hour")],
    "count_24h": [(1, "1 other transaction on this card in the previous 24 hours")],
    "count_7d": [(12, "12 other transactions on this card in the previous 7 days")],
    "spend_1h": [(0, "Nothing spent on this card in the previous hour")],
    "spend_24h": [(4141.21, "4,141.21 spent on this card in the previous 24 hours")],
    "spend_7d": [(5, "5.00 spent on this card in the previous 7 days")],
    "seconds_since_last": [
        (None, "First transaction seen on this card"),
        (1, "1 second since this card's previous transaction"),
        (90, "1.5 minutes since this card's previous transaction"),
        (3600, "1 hour since this card's previous transaction"),
        (200_000, "2.3 days since this card's previous transaction"),
    ],
    "amt_vs_average": [
        (None, "No earlier transactions on this card to compare the amount with"),
        (12.18, "12.2 times this card's average amount"),
    ],
}


def test_every_feature_has_a_sentence():
    assert set(EXAMPLES) == set(FEATURES)


@pytest.mark.parametrize("feature, value, text", [(f, v, t) for f, e in EXAMPLES.items() for v, t in e])
def test_sentences(feature, value, text):
    assert describe(feature, value) == text


def test_unknown_feature_is_an_error():
    with pytest.raises(ValueError, match="no wording"):
        describe("mystery", 1)
