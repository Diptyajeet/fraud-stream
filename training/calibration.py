"""Check whether scores behave like probabilities, and correct them if not."""

import numpy as np
import pandas as pd

BINS = [0, 0.001, 0.01, 0.05, 0.1, 0.3, 0.5, 0.7, 0.9, 1.0]
MIN_IMPROVEMENT = 0.01  # correct only if log loss falls by at least 1%


def reliability_table(y_true, scores) -> pd.DataFrame:
    """In each score range, compare the average score with the real fraud rate."""
    df = pd.DataFrame({"y": np.asarray(y_true), "score": np.asarray(scores, dtype=float)})
    groups = df.groupby(pd.cut(df["score"], BINS, include_lowest=True), observed=True)
    out = groups.agg(rows=("y", "size"), mean_score=("score", "mean"), fraud_rate=("y", "mean"))
    out.index = out.index.astype(str)
    return out


def _logit(scores) -> np.ndarray:
    p = np.clip(np.asarray(scores, dtype=float), 1e-7, 1 - 1e-7)
    return np.log(p / (1 - p))


class Calibrator:
    """Platt scaling: stretch and shift scores on the log-odds scale.

    With a positive slope this keeps the order, so PR-AUC does not change.
    """

    def __init__(self, slope: float = 1.0, intercept: float = 0.0):
        self.slope, self.intercept = slope, intercept

    @classmethod
    def fit(cls, y_true, scores) -> "Calibrator":
        from sklearn.linear_model import LogisticRegression  # not needed for scoring

        model = LogisticRegression(alpha=1e-6).fit(_logit(scores).reshape(-1, 1), y_true)
        slope = float(model.coef_[0, 0])
        if slope <= 0:
            raise ValueError("scores rank fraud backwards: calibration cannot fix that")
        return cls(slope, float(model.intercept_[0]))

    def apply(self, scores) -> np.ndarray:
        return 1 / (1 + np.exp(-(self.slope * _logit(scores) + self.intercept)))


def choose_calibrator(y_true, scores) -> tuple[Calibrator, dict]:
    """Learn a correction on the earlier half, and keep it only if it helps later.

    Rows must be in time order. A useful correction is refitted on all rows.
    """
    from sklearn.metrics import log_loss

    y, s = np.asarray(y_true), np.asarray(scores, dtype=float)
    half = len(y) // 2
    trial = Calibrator.fit(y[:half], s[:half])
    before = log_loss(y[half:], Calibrator().apply(s[half:]))
    after = log_loss(y[half:], trial.apply(s[half:]))
    use = after < before * (1 - MIN_IMPROVEMENT)
    chosen = Calibrator.fit(y, s) if use else Calibrator()
    return chosen, {
        "log_loss_before": float(before),
        "log_loss_after": float(after),
        "applied": bool(use),
        "slope": chosen.slope,
        "intercept": chosen.intercept,
    }
