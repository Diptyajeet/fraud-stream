import numpy as np
import pandas as pd
import pytest

from features.basic import basic_features
from training.split import Split
from training.train_baseline import fit_and_evaluate


def make(n, seed):
    rng = np.random.default_rng(seed)
    amt = rng.uniform(1, 1000, n)
    return pd.DataFrame(
        {
            "unix_time": 1325376000 + np.arange(n) * 3600,
            "category": rng.choice(["home", "travel"], n),
            "amt": amt,
            "is_fraud": (amt > 900).astype(int),
        }
    )


# test=None: any attempt to touch the test set would crash.
SPLIT = Split(make(500, 0), make(200, 1), None)


def test_learns_an_obvious_pattern_and_reports_metrics():
    _, metrics = fit_and_evaluate(SPLIT)
    val = metrics["validation"]
    assert val["pr_auc"] > 5 * val["random_pr_auc"]
    assert set(val["at_max_fpr"]) == {"0.001", "0.01"}


def test_same_input_gives_same_result():
    assert fit_and_evaluate(SPLIT)[1] == fit_and_evaluate(SPLIT)[1]


def test_validation_data_does_not_influence_fitting():
    odd_val = SPLIT.val.assign(amt=SPLIT.val.amt * 1e6, category="never_seen")
    a, _ = fit_and_evaluate(SPLIT)
    b, _ = fit_and_evaluate(SPLIT._replace(val=odd_val))

    def fitted(model):
        encoders = model["encode"].named_transformers_
        return encoders["scale"].mean_[0], [list(c) for c in encoders["one_hot"].categories_]

    assert fitted(a) == fitted(b)
    assert "never_seen" not in fitted(b)[1][0]
    np.testing.assert_array_equal(a["model"].coef_, b["model"].coef_)


def test_unseen_category_can_be_scored():
    model, _ = fit_and_evaluate(SPLIT)
    row = SPLIT.val.head(1).assign(category="never_seen")
    score = model.predict_proba(basic_features(row))[0, 1]
    assert 0 <= score <= 1
