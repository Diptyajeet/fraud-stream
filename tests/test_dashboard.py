"""The review page, using a real but temporary PostgreSQL database."""

import pytest
from streamlit.testing.v1 import AppTest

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


def open_page():
    page = AppTest.from_file("../dashboard/app.py", default_timeout=30).run()
    assert not page.exception
    return page


def text(page):
    return "\n".join(m.value for m in page.markdown)


def test_alert_shows_reasons_and_saves_a_review_that_survives_reload(database):
    write(database, [result(1), result(2, flagged=False)])
    page = open_page()
    assert "Amount of 100.00" in text(page)
    assert "First transaction seen on this card" in text(page)
    assert "**1** to review" in text(page)

    page.button(key="fraud:t01").click().run()
    assert not page.exception
    assert verdicts(database) == [("t01", "fraud")]
    assert "**0** to review" in text(page)

    again = open_page()  # a new browser session
    assert "**1** reviewed (1 marked as fraud)" in text(again)
    assert not [b for b in again.button if b.key and "t01" in b.key]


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


def test_sorting_and_pages(database):
    write(database, [result(i) for i in range(12)])
    page = open_page()
    first = [b.key for b in page.button if b.key and b.key.startswith("fraud:")]
    assert first == [f"fraud:t{i:02d}" for i in range(11, 1, -1)]
    next(b for b in page.button if b.label == "Next").click().run()
    second = [b.key for b in page.button if b.key and b.key.startswith("fraud:")]
    assert second == ["fraud:t01", "fraud:t00"]
    # Emptying the last page must not leave the reviewer on a page that is gone.
    page.button(key="fraud:t01").click().run()
    page.button(key="fraud:t00").click().run()
    assert not page.exception
    assert len([b for b in page.button if b.key and b.key.startswith("fraud:")]) == 10


def test_score_is_never_shown_as_certain(database):
    write(database, [result(1, score=0.99999), result(2, score=0.9871)])
    captions = " ".join(c.value for c in open_page().caption)
    assert "over 99.9%" in captions and "98.7%" in captions and "100" not in captions


def test_alert_without_reasons_does_not_break_the_page(database):
    old = result(1)
    del old["reasons"]  # saved by a scorer from before reasons existed
    write(database, [old])
    assert "No reasons stored" in text(open_page())
