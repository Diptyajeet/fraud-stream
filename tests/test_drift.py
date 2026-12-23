import json

import numpy as np
import pandas as pd
import pytest

from monitoring import inject
from monitoring.drift import MIN_ROWS, check, latest_window, save
from monitoring.reference import MIN_LIMIT, WEEK, build_reference, weeks

START = 1372464000
FEATURES = ["log_amt", "category", "hour", "score"]


def make(n, start=START, days=7, seed=0):
    rng = np.random.default_rng(seed)
    times = start + np.sort(rng.integers(0, days * 86400, n))
    times[0], times[-1] = start, start + days * 86400 - 1
    score = rng.uniform(0, 1, n) ** 8
    return pd.DataFrame(
        {
            "unix_time": times, "hour": times // 3600 % 24, "log_amt": rng.normal(4, 1, n),
            "category": rng.choice(["home", "travel", "misc_net"], n), "score": score,
            "flagged": score >= 0.5,
        }
    )


REFERENCE = build_reference(
    make(50_000, seed=1), make(40_000, days=28, seed=2), FEATURES, 0.5, "test/1"
)
NORMAL = make(5000)


def test_normal_week_raises_nothing():
    result = check(NORMAL, REFERENCE)
    assert result["status"] == "normal" and not result["alert_rate"]["unusual"]


@pytest.mark.parametrize(
    "change, feature",
    [
        (lambda d: d.assign(log_amt=d.log_amt + 0.5), "log_amt"),
        (lambda d: d.assign(category="home"), "category"),
        (lambda d: d.assign(category="never seen"), "category"),
        (lambda d: d.assign(hour=12), "hour"),
        (lambda d: d.assign(log_amt=np.nan), "log_amt"),
    ],
)
def test_only_the_changed_feature_raises_the_alarm(change, feature):
    result = check(change(NORMAL), REFERENCE)
    assert result["status"] == "drift" and result["drifted"] == [feature]


def test_unusual_alert_rate_is_separate_from_drift():
    result = check(NORMAL.assign(flagged=True), REFERENCE)
    assert result["status"] == "normal" and result["alert_rate"]["unusual"]


@pytest.mark.parametrize(
    "window", [NORMAL.head(0), pd.DataFrame(), make(MIN_ROWS - 1), make(5000, days=3)]
)
def test_too_little_data_is_not_judged(window):
    assert check(window, REFERENCE)["status"] == "not enough data"


def test_limits_come_from_normal_weeks_with_a_minimum():
    for entry in REFERENCE["features"].values():
        expected = max(MIN_LIMIT, 1.5 * entry["highest_normal"])
        assert entry["limit"] == pytest.approx(expected, abs=2e-4)


def test_part_weeks_are_left_out():
    found = weeks(make(1000, days=17))
    assert list(found) == [START, START + WEEK]


def test_drift_code_never_mentions_labels_or_reviews():
    import inspect

    from monitoring import drift, evaluate

    for module in (drift, evaluate):
        source = inspect.getsource(module)
        assert "is_fraud" not in source and "LABEL" not in source and "reviews" not in source


def test_injected_changes():
    df = pd.DataFrame({"trans_num": ["a"] * 1000, "unix_time": 0, "category": "home", "amt": 10.0})
    assert (inject.amounts(df).amt == 15).all()
    assert (inject.hours(df).unix_time == 6 * 3600).all()
    assert (inject.category(df).category == "travel").mean() == pytest.approx(0.3, abs=0.05)
    assert set(inject.KINDS) == set(inject.EXPECTED)


def test_injection_refuses_the_main_topics(monkeypatch):
    monkeypatch.delenv("KAFKA_PREFIX", raising=False)
    monkeypatch.setattr("sys.argv", ["inject", "--start", "2013-06-29", "--kind", "amounts"])
    with pytest.raises(SystemExit, match="KAFKA_PREFIX"):
        inject.main()


def test_window_is_the_latest_seven_days_of_one_model(database):
    from streaming.writer import write

    def row(i, time, version="test/1"):
        return {
            "trans_num": str(i), "unix_time": time, "card": "a" * 32, "category": "home", "amt": 1,
            "score": 0.1, "flagged": False, "threshold": 0.5, "model_version": version,
            "features": {"hour": i, "seconds_since_last": None}, "reasons": None,
        }

    assert latest_window(database, "test/1").empty
    write(database, [
        row(0, START), row(1, START + 1), row(2, START + WEEK), row(3, START + 2 * WEEK, "other/1"),
    ])
    window = latest_window(database, "test/1")
    assert sorted(window.hour) == [1, 2]  # exactly 7 days old is out: windows never overlap
    save(database, check(window, REFERENCE))
    status, result = database.execute("SELECT status, result FROM drift_checks").fetchone()
    assert status == "not enough data" and result["rows"] == 2
    json.dumps(result)
