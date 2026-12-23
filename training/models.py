"""The models being compared. Every encoder is fitted on training rows only."""

import numpy as np
from sklearn.base import BaseEstimator, ClassifierMixin
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline, make_pipeline
from sklearn.preprocessing import FunctionTransformer, OneHotEncoder, StandardScaler

from features.basic import CATEGORICAL
from features.history import HISTORY_FEATURES
from training.calibration import Calibrator


def history_logistic() -> Pipeline:
    """Logistic regression with the Phase 2 features.

    Counts, spends and gaps are skewed, so they are logged. Missing values become
    the training median, plus a flag saying the value was missing.
    """
    skewed = make_pipeline(
        FunctionTransformer(np.log1p, feature_names_out="one-to-one"),
        SimpleImputer(strategy="median", add_indicator=True),
        StandardScaler(),
    )
    encode = ColumnTransformer(
        [
            ("skewed", skewed, HISTORY_FEATURES),
            ("scale", StandardScaler(), ["log_amt", "distance_km"]),
            ("one_hot", OneHotEncoder(handle_unknown="ignore"), CATEGORICAL),
        ]
    )
    return Pipeline([("encode", encode), ("model", LogisticRegression(max_iter=1000))])


def tree_encoder(features: list[str]) -> ColumnTransformer:
    """Trees need no scaling and handle missing values, so only encode category."""
    numeric = [f for f in features if f != "category"]
    return ColumnTransformer(
        [
            ("one_hot", OneHotEncoder(handle_unknown="ignore", sparse_output=False), ["category"]),
            ("keep", "passthrough", numeric),
        ]
    )


class CalibratedModel(ClassifierMixin, BaseEstimator):
    """A fitted model, its score correction and its threshold, kept together."""

    def __init__(self, model, calibrator: Calibrator, threshold: float):
        self.model = model
        self.calibrator = calibrator
        self.threshold = threshold

    def __sklearn_is_fitted__(self) -> bool:
        return True

    @property
    def classes_(self):
        return np.array([0, 1])

    def score_rows(self, df) -> np.ndarray:
        """Fraud probability for each row of the feature table."""
        return self.calibrator.apply(self.model.predict_proba(df)[:, 1])

    def predict_proba(self, df) -> np.ndarray:
        p = self.score_rows(df)
        return np.column_stack([1 - p, p])

    def predict(self, df) -> np.ndarray:
        return (self.score_rows(df) >= self.threshold).astype(int)
