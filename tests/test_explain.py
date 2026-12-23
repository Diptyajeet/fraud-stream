import numpy as np
import pandas as pd
import pytest
from xgboost import XGBClassifier

from features.build import FEATURES
from features.explain import Explainer
from training.calibration import Calibrator
from training.models import CalibratedModel, Pipeline, tree_encoder


def make_rows(n=2000):
    rng = np.random.default_rng(0)
    df = pd.DataFrame({f: rng.uniform(0, 10, n) for f in FEATURES})
    df["category"] = rng.choice(["home", "travel", "misc_net"], n)
    df.loc[::10, "amt_vs_average"] = np.nan
    risk = (df.log_amt > 7) * 2 + (df.category == "travel") * 2 + (df.spend_24h > 8)
    return df, (risk + rng.normal(0, 0.5, n) > 3).astype(int)


ROWS, LABELS = make_rows()


@pytest.fixture(scope="module", params=[(1.0, 0.0), (0.7, -0.4)], ids=["raw", "calibrated"])
def model(request):
    encoder = tree_encoder(FEATURES)
    trees = XGBClassifier(n_estimators=40, max_depth=4, random_state=0)
    trees.fit(encoder.fit_transform(ROWS), LABELS)
    pipeline = Pipeline([("encode", encoder), ("model", trees)])
    return CalibratedModel(pipeline, Calibrator(*request.param), 0.5)


def test_effects_add_up_to_the_score(model):
    explainer = Explainer(model)
    effects = explainer.effects(ROWS)
    assert set(effects.columns) == set(FEATURES)  # category is one column again
    log_odds = effects.sum(axis=1) + explainer.base
    np.testing.assert_allclose(1 / (1 + np.exp(-log_odds)), model.score_rows(ROWS), atol=1e-4)


def test_top_reasons_are_the_largest_that_raised_the_score(model):
    explainer = Explainer(model)
    effects = explainer.effects(ROWS)
    for (_, row), reasons in zip(effects.iterrows(), explainer.top_reasons(ROWS), strict=True):
        expected = row[row > 0].sort_values(ascending=False).head(3)
        assert [r["effect"] for r in reasons] == pytest.approx(list(expected), abs=1e-4)
        assert all(r["effect"] >= 0 for r in reasons)


def test_reasons_find_what_really_drives_the_label(model):
    risky = ROWS[(ROWS.log_amt > 8) & (ROWS.category == "travel")].head(50)
    for reasons in Explainer(model).top_reasons(risky):
        assert {"log_amt", "category"} <= {r["feature"] for r in reasons}


def test_a_row_is_explained_the_same_alone_or_in_a_batch(model):
    explainer = Explainer(model)
    assert explainer.top_reasons(ROWS.iloc[5:6]) == [explainer.top_reasons(ROWS.head(20))[5]]
