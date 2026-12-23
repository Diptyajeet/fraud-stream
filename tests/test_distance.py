import math

import pytest

from features.distance import distance_km


def test_known_distances():
    assert distance_km(40.0, -75.0, 40.0, -75.0) == 0
    # A quarter of the way round the equator.
    assert distance_km(0.0, 0.0, 0.0, 90.0) == pytest.approx(math.pi / 2 * 6371)
    # One degree north is the same length everywhere.
    assert distance_km(50.0, 8.0, 51.0, 8.0) == pytest.approx(math.pi / 180 * 6371)
