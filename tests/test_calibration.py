import numpy as np
import pytest
from sklearn.metrics import log_loss

from training.calibration import Calibrator, choose_calibrator, reliability_table

RNG = np.random.default_rng(0)
TRUE_P = RNG.beta(0.5, 5, 20000)
Y = (RNG.uniform(size=20000) < TRUE_P).astype(int)
DISTORTED = TRUE_P**0.3  # same order, far too high


def test_correction_improves_distorted_scores_and_keeps_order():
    calibrator, info = choose_calibrator(Y, DISTORTED)
    fixed = calibrator.apply(DISTORTED)
    assert info["applied"]
    assert log_loss(Y, fixed) < 0.8 * log_loss(Y, DISTORTED)
    assert fixed.mean() == pytest.approx(Y.mean(), abs=0.005)
    assert (np.diff(fixed[np.argsort(DISTORTED)]) >= 0).all()


def test_good_scores_are_left_alone():
    calibrator, info = choose_calibrator(Y, TRUE_P)
    assert not info["applied"]
    np.testing.assert_allclose(calibrator.apply(TRUE_P), np.clip(TRUE_P, 1e-7, 1 - 1e-7))


def test_backwards_scores_are_rejected():
    with pytest.raises(ValueError, match="backwards"):
        Calibrator.fit(Y, 1 - TRUE_P)


def test_reliability_table_by_hand():
    table = reliability_table([0, 1, 1], [0.35, 0.45, 0.95])
    assert list(table.rows) == [2, 1]
    assert list(table.mean_score) == pytest.approx([0.4, 0.95])
    assert list(table.fraud_rate) == pytest.approx([0.5, 1.0])
