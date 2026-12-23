"""Retraining, promotion and rollback, on small made-up data."""

import json

import numpy as np
import pandas as pd
import pytest

from features.build import FEATURES, build_features
from training import retrain
from training.dataset import load_before
from training.registry import MODEL_NAME, Registry
from training.retrain import DAY, compare_models, cuts, divide, win_share

START = 1325376000  # 2012-01-01
AS_OF = "2013-05-01"  # 486 days later


def make_table(path):
    """Fraud is large amounts at first. After day 250 it is small amounts at home."""
    rng = np.random.default_rng(0)
    n = 14_000
    day = np.arange(n) / n * 500
    amt = rng.lognormal(3.5, 1, n).round(2)
    category = rng.choice(["home", "travel"], n)
    early = (amt > 120) & (day < 250)
    late = (amt < 15) & (category == "home") & (day >= 250)
    tx = pd.DataFrame(
        {
            "trans_num": [f"t{i:05d}" for i in range(n)],
            "unix_time": START + (day * DAY).astype(int),
            "card": rng.choice([f"c{i}" for i in range(60)], n),
            "category": category, "amt": amt,
            "lat": 40.0, "long": -75.0, "merch_lat": 40.5, "merch_long": -75.0,
            "is_fraud": ((early | late) & (rng.uniform(size=n) < 0.7)).astype(int),
        }
    )
    build_features(tx).assign(source="history").to_parquet(path, index=False)


SETTINGS = {"max_depth": 3, "learning_rate": 0.2}


@pytest.fixture(scope="module")
def table(tmp_path_factory):
    path = tmp_path_factory.mktemp("table") / "features.parquet"
    make_table(path)
    return path


@pytest.fixture
def workspace(tmp_path, monkeypatch, table):
    """A registry whose current model learned only from the early period."""
    import mlflow

    from training.train_xgboost import finish, fit_xgboost

    monkeypatch.chdir(tmp_path)
    phase3 = tmp_path / "phase3.json"
    phase3.write_text(json.dumps({"best_trial": {"features": FEATURES, "settings": SETTINGS}}))
    registry = Registry(f"sqlite:///{(tmp_path / 'mlflow.db').as_posix()}")

    old_cuts = cuts(START + 230 * DAY)
    periods, _ = divide(load_before(old_cuts.labels_end, table), old_cuts)
    model, _ = finish(fit_xgboost(periods, FEATURES, SETTINGS)[0], periods)
    mlflow.set_experiment("test")
    with mlflow.start_run():
        number = registry.add(model, int(periods.select.unix_time.max()))
    registry.save_reference(number, {"model_version": "first"})
    registry.promote(number)

    def run(as_of=AS_OF, table=table):
        return retrain.run(as_of, registry, table, phase3, tmp_path / "reports")

    return registry, run, model


def test_better_model_is_promoted_and_rollback_restores_everything(workspace, table):
    registry, run, first = workspace
    with pytest.raises(SystemExit, match="nothing to roll back"):
        registry.rollback()

    report = run()
    assert report["promote"] and report["win_share"] >= 0.95
    assert report["current"] == f"{MODEL_NAME}/1" and report["new"] == f"{MODEL_NAME}/2"
    champion = registry.champion()
    assert champion.number == "2"
    assert registry.reference("2")["model_version"] == f"{MODEL_NAME}/2"

    # Asking again for the same date would now compare on data the model knows.
    assert champion.labels_until < cuts(retrain.to_seconds(AS_OF)).compare
    assert not run()["promote"]  # an identical model does not beat itself
    assert registry.number("champion") == "2"

    assert registry.rollback() == ("2", "1")
    restored = registry.champion()
    rows = load_before(START + 100 * DAY, table)
    np.testing.assert_array_equal(restored.model.score_rows(rows), first.score_rows(rows))
    assert restored.model.threshold == first.threshold
    assert registry.reference(restored.number) == {"model_version": "first"}
    with pytest.raises(SystemExit, match="nothing to roll back"):
        registry.rollback()


def test_unfair_comparison_is_refused(workspace):
    registry, run, _ = workspace
    # The comparison starts 58 days before --as-of. Put the model's last label inside it.
    overlap = pd.Timestamp(registry.champion().labels_until + 57 * DAY, unit="s")
    with pytest.raises(SystemExit, match="unfair"):
        run(str(overlap.date()))


def test_labels_that_have_not_arrived_change_nothing(workspace, table, tmp_path):
    registry, run, _ = workspace
    expected = run()
    registry.rollback()
    df = pd.read_parquet(table)
    unknown = df.unix_time >= retrain.to_seconds(AS_OF) - 30 * DAY
    assert unknown.any()
    changed = tmp_path / "changed.parquet"
    df.assign(is_fraud=df.is_fraud.where(~unknown, 1 - df.is_fraud)).to_parquet(changed, index=False)
    actual = run(table=changed)
    for key in ("metrics", "win_share", "promote", "new_threshold", "periods"):
        assert actual[key] == expected[key]


def test_a_model_without_a_drift_reference_is_not_put_in_use(workspace):
    import mlflow

    registry, _, model = workspace
    with mlflow.start_run():
        number = registry.add(model, 0)
    with pytest.raises(Exception):
        registry.promote(number)
    assert registry.number("champion") == "1"


def test_periods_do_not_overlap_and_end_before_the_label_delay(table):
    as_of = retrain.to_seconds(AS_OF)
    at = cuts(as_of)
    periods, compare = divide(load_before(at.labels_end, table), at)
    parts = [*periods, compare]
    for earlier, later in zip(parts, parts[1:]):
        assert earlier.unix_time.max() < later.unix_time.min()
    assert compare.unix_time.max() < as_of - 30 * DAY


class Fixed:
    """A model with given scores."""

    def __init__(self, scores, threshold=0.5):
        self.scores, self.threshold = np.asarray(scores), threshold

    def score_rows(self, _):
        return self.scores


def sample(n=4000):
    rng = np.random.default_rng(1)
    y = (rng.uniform(size=n) < 0.05).astype(int)
    rows = pd.DataFrame(
        {"card": rng.integers(0, 200, n), "is_fraud": y, "amt": 100.0, "new_card": False}
    )
    return rows, y, rng


def test_worse_equal_and_lucky_models_are_not_promoted():
    rows, y, rng = sample()
    good = np.clip(y * 0.4 + rng.uniform(0, 0.6, len(y)), 0, 1)
    current = Fixed(good)
    assert not compare_models(rows, Fixed(good), current)["promote"]
    assert not compare_models(rows, Fixed(rng.uniform(size=len(y))), current)["promote"]

    # Slightly higher on this sample only: one fraud moved to the top.
    lucky = good.copy()
    lucky[np.flatnonzero(y)[good[y == 1].argmin()]] = 1.0
    result = compare_models(rows, Fixed(lucky), current)
    new, old = (result["metrics"][n]["all"]["pr_auc"] for n in ("new", "current"))
    assert new > old and result["win_share"] < 0.95 and not result["promote"]


def test_better_ranking_at_a_higher_cost_is_not_promoted():
    rows, y, rng = sample()
    current = Fixed(np.clip(y * 0.4 + rng.uniform(0, 0.6, len(y)), 0, 1))
    perfect_but_silent = Fixed(y * 0.4, threshold=0.9)  # ranks perfectly, flags nothing
    result = compare_models(rows, perfect_but_silent, current)
    assert result["win_share"] == 1 and not result["promote"]


def test_win_share_is_repeatable():
    rows, y, rng = sample()
    a, b = y * 0.3 + rng.uniform(size=len(y)), y * 0.3 + rng.uniform(size=len(y))
    assert win_share(rows, a, b) == win_share(rows, a, b)
