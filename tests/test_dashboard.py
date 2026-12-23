"""Alert queries and reviews, using a real but temporary PostgreSQL database."""

import pytest

from dashboard.data import count_alerts, load_alerts, save_review
from streaming.writer import write


def result(i, flagged=True, **changes):
    return {
        "trans_num": f"t{i:02d}", "unix_time": 1372500000 + i, "card": "ab" * 16,
        "category": "misc_net", "amt": 100.0 + i, "score": 0.5 + i / 100,
        "flagged": flagged, "threshold": 0.025, "model_version": "test/1",
        "features": {"log_amt": 4.6151205168412595, "seconds_since_last": None, "hour": 9},
        "reasons": [
            {"feature": "log_amt", "effect": 2.0}, {"feature": "seconds_since_last", "effect": 1.0}
        ] if flagged else None,
    } | changes


def verdicts(database):
    return database.execute("SELECT trans_num, verdict FROM reviews ORDER BY id").fetchall()


def test_changing_a_verdict_keeps_the_earlier_one(database):
    write(database, [result(1)])
    save_review(database, "t01", "fraud")
    save_review(database, "t01", "not_fraud")
    assert verdicts(database) == [("t01", "fraud"), ("t01", "not_fraud")]
    assert load_alerts(database, "All", "Newest", 10)[0]["verdict"] == "not_fraud"
    assert count_alerts(database) == {"All": 1, "Reviewed": 1, "To review": 0, "fraud": 0}


@pytest.mark.parametrize("trans_num, verdict", [("t01", "maybe"), ("t02", "fraud"), ("no", "fraud")])
def test_invalid_reviews_are_refused(database, trans_num, verdict):
    write(database, [result(1), result(2, flagged=False)])
    with pytest.raises(ValueError):
        save_review(database, trans_num, verdict)
    assert verdicts(database) == []


def test_only_flagged_alerts_and_no_full_card_id_are_loaded(database):
    write(database, [result(1), result(2, flagged=False)])
    alerts = load_alerts(database, "All", "Newest", 10)
    assert [a["trans_num"] for a in alerts] == ["t01"]
    assert alerts[0]["card"] == "abababab"
    assert "features" not in alerts[0]
