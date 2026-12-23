"""The whole Phase 3 run, on a small made-up feature table."""

import json

import numpy as np
import pandas as pd
import pytest

from features.build import build_features
from training import final_test, train_xgboost
from training.dataset import NEW_CARD_SECONDS, load_periods, load_test, mark_new_cards

DAY = 24 * 3600


def make_table():
    rng = np.random.default_rng(0)
    n = 6000
    amt = rng.lognormal(3.5, 1, n).round(2)
    fraud = (amt > 120) & (rng.uniform(size=n) < 0.5)
    tx = pd.DataFrame(
        {
            "trans_num": [f"t{i:05d}" for i in range(n)],
            "unix_time": 1325376000 + np.arange(n) * 7200,  # 500 days
            "card": rng.choice(list("abcdefgh"), n),
            "category": rng.choice(["home", "travel"], n),
            "amt": amt,
            "lat": 40.0, "long": -75.0,
            "merch_lat": 40 + rng.uniform(-1, 1, n), "merch_long": -75.0,
            "is_fraud": fraud.astype(int),
        }
    )
    source = np.where(np.arange(n) < 4500, "history", "test")
    return build_features(tx).assign(source=source)


def run(folder, table):
    path = folder / "features.parquet"
    table.to_parquet(path, index=False)
    report = train_xgboost.run(
        path, 2, f"sqlite:///{(folder / 'mlflow.db').as_posix()}",
        folder / "models.joblib", folder / "validation.json",
    )
    return path, report


def stable(report):
    """Everything except timings and the registry version."""
    text = json.dumps([report["results"], report["best_trial"]["settings"]])
    return text, [t["tune_pr_auc"] for t in report["all_trials"]]


@pytest.fixture(scope="module")
def finished(tmp_path_factory):
    folder = tmp_path_factory.mktemp("phase3")
    with pytest.MonkeyPatch.context() as patch:
        patch.chdir(folder)  # MLflow writes its artifacts here
        table = make_table()
        path, report = run(folder, table)
        yield folder, table, path, report


def test_periods_are_in_time_order_and_exclude_test(finished):
    _, table, path, _ = finished
    p = load_periods(path)
    assert p.train.unix_time.max() < p.tune.unix_time.min()
    assert p.tune.unix_time.max() < p.select.unix_time.min()
    assert sum(map(len, p)) == (table.source == "history").sum()
    assert all((part.source == "history").all() for part in p)


def test_changing_test_rows_does_not_change_training(finished, tmp_path, monkeypatch):
    _, table, _, report = finished
    is_test = table.source == "test"
    spoiled = table.assign(
        is_fraud=table.is_fraud.where(~is_test, 1), log_amt=table.log_amt.where(~is_test, -99.0)
    )
    monkeypatch.chdir(tmp_path)
    # Also shows that the same seed gives the same result.
    assert stable(run(tmp_path, spoiled)[1]) == stable(report)


def test_all_three_models_are_compared_and_beat_random(finished):
    report = finished[3]
    assert set(report["results"]) == {"baseline", "logistic_history", "xgboost"}
    for result in report["results"].values():
        m = result["metrics"]["all"]
        assert m["pr_auc"] > 3 * m["fraud"] / m["rows"]


def test_final_test_runs_once(finished, tmp_path):
    folder, _, path, _ = finished
    out = tmp_path / "test.json"
    report = final_test.run(path, folder / "models.joblib", out)
    assert report["results"]["xgboost"]["metrics"]["all"]["rows"] == len(load_test(path))
    before = out.read_bytes()
    with pytest.raises(SystemExit, match="already been used"):
        final_test.run(path, folder / "models.joblib", out)
    assert out.read_bytes() == before


def test_new_card_marker_by_hand_and_uses_only_the_past():
    late = NEW_CARD_SECONDS + 1
    df = pd.DataFrame(
        {
            "card": ["old", "new", "new", "new"],
            "unix_time": [0, late, late + 29 * DAY, late + 30 * DAY],
        }
    )
    expected = [False, True, True, False]
    assert list(mark_new_cards(df)) == expected
    for n in range(1, 5):  # deleting later rows changes nothing earlier
        assert list(mark_new_cards(df.head(n))) == expected[:n]


def test_new_card_marker_remembers_earlier_data():
    earlier = pd.DataFrame({"card": ["a", "b"], "unix_time": [0, 100 * DAY]})
    now = pd.DataFrame({"card": ["a", "b", "c"], "unix_time": [200 * DAY] * 3})
    assert list(mark_new_cards(now, earlier)) == [False, False, True]
