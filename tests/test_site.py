"""The website's API: alerts, reviews, examples and files."""

import csv
import io
import json

import pytest
from fastapi.testclient import TestClient
from openpyxl import Workbook, load_workbook

from api import files
from api.examples import EXAMPLES, build_history, sample_rows, to_time
from api.main import create_app
from features.history import CardHistory
from streaming.scorer import Scorer
from streaming.writer import write
from tests.helpers import FakeExplainer, FakeModel, MemoryStore
from tests.test_dashboard import result, verdicts

RAW_CARD = "4111222233334444"


@pytest.fixture
def store():
    return MemoryStore()


@pytest.fixture
def client(store):
    class Client:
        def ping(self):
            return True

    store.client = Client()
    app = create_app(lambda: Scorer(FakeModel(), "test/1", store, FakeExplainer()))
    with TestClient(app, base_url="http://127.0.0.1") as client:
        yield client


def table(*rows, header="time,card,category,amount"):
    return "\n".join([header, *rows]).encode()


GOOD = "2013-07-01 10:00:00,a,home,20"


# Alerts and reviews


def test_filters_and_counts_agree(client, database):
    write(database, [
        result(1, amt=50, category="home"), result(2, amt=500), result(3, card="cd" * 16),
        result(4, flagged=False),
    ])
    def ids(**q):
        reply = client.get("/api/alerts", params={"show": "all", **q}).json()
        assert reply["total"] == len(reply["items"])
        return {a["trans_num"] for a in reply["items"]}

    assert ids() == {"t01", "t02", "t03"}
    assert ids(category="home") == {"t01"}
    assert ids(min_amount=200) == {"t02"}
    assert ids(search="cdcd") == {"t03"} and ids(search="t02") == {"t02"}
    assert ids(search="%") == set() and ids(search="' OR 1=1 --") == set()


def test_pages_do_not_repeat_or_lose_alerts(client, database):
    write(database, [result(i, score=0.5) for i in range(45)])  # equal scores
    seen = []
    for page in (1, 2, 3):
        seen += [a["trans_num"] for a in client.get(f"/api/alerts?page={page}").json()["items"]]
    assert len(seen) == len(set(seen)) == 45


def test_review_and_undo_keep_the_whole_trail(client, database):
    write(database, [result(1)])
    url = "/api/alerts/t01/review"
    assert client.post(url, json={"verdict": "fraud"}).status_code == 200
    assert client.get("/api/alerts").json()["counts"] == {"to_review": 0, "reviewed": 1, "all": 1}
    client.post(url, json={"verdict": "cleared"})
    assert client.get("/api/alerts").json()["counts"] == {"to_review": 1, "reviewed": 0, "all": 1}
    assert verdicts(database) == [("t01", "fraud"), ("t01", "cleared")]
    assert client.post(url, json={"verdict": "maybe"}).status_code == 422
    assert client.post("/api/alerts/none/review", json={"verdict": "fraud"}).status_code == 404


def test_alert_shows_reasons_and_a_review_survives_a_restart(client, database):
    write(database, [result(1), result(2, flagged=False)])
    assert client.get("/api/alerts").json()["items"][0]["reasons"] == [
        "Amount of 100.00", "First transaction seen on this card",
    ]
    client.post("/api/alerts/t01/review", json={"verdict": "fraud"})
    app = create_app(lambda: Scorer(FakeModel(), "test/1", MemoryStore(), FakeExplainer()))
    with TestClient(app, base_url="http://127.0.0.1") as again:
        assert again.get("/api/alerts/t01").json()["verdict"] == "fraud"


def test_sorting_continues_across_pages(client, database):
    write(database, [result(i, amt=500.0 - i) for i in range(22)])
    def ids(order, page):
        reply = client.get(f"/api/alerts?order={order}&page={page}").json()
        return [a["trans_num"] for a in reply["items"]]

    down = [f"t{i:02d}" for i in range(21, -1, -1)]
    assert ids("score", 1) + ids("score", 2) == down
    assert ids("newest", 1) + ids("newest", 2) == down
    assert ids("amount", 1) + ids("amount", 2) == down[::-1]


def test_alert_without_reasons_can_still_be_opened(client, database):
    old = result(1, model_version="test/0")
    del old["reasons"]  # saved by a scorer from before reasons existed
    write(database, [old])
    assert client.get("/api/alerts").json()["items"][0]["reasons"] == []
    assert client.get("/api/alerts/t01").json()["effects"] == []


def test_databases_from_before_undo_are_upgraded(database):
    from streaming.database import connect

    database.execute("ALTER TABLE reviews DROP CONSTRAINT reviews_verdict_check")
    database.execute(
        "ALTER TABLE reviews ADD CONSTRAINT reviews_verdict_check "
        "CHECK (verdict IN ('fraud', 'not_fraud'))"
    )
    write(database, [result(1)])
    connect().close()
    database.execute("INSERT INTO reviews (trans_num, verdict) VALUES ('t01', 'cleared')")


def test_alert_shows_only_what_the_model_could_see(client, database):
    write(database, [
        result(1), result(0, trans_num="before", flagged=False),
        result(5, trans_num="after"), result(1, trans_num="other-card", card="cd" * 16),
        result(1, trans_num="old", unix_time=1372500000 - 8 * 86400),
    ])
    reply = client.get("/api/alerts/t01")
    alert = reply.json()
    assert {a["trans_num"] for a in alert["activity"]} == {"t01", "before"}
    assert alert["all_effects"] and alert["effects"][0]["title"] == "Hour of day"
    assert "ab" * 16 not in reply.text  # the full card id stays on the server
    assert client.get("/api/alerts/before").status_code == 404


def test_alert_from_another_model_uses_its_stored_reasons(client, database):
    write(database, [result(1, model_version="test/0")])
    alert = client.get("/api/alerts/t01").json()
    assert not alert["all_effects"]
    assert [e["effect"] for e in alert["effects"]] == [2.0, 1.0]


def test_overview_and_drift(client, database):
    assert client.get("/api/overview").json()["scored"] == 0
    assert client.get("/api/drift").json()["status"] == "never checked"
    write(database, [result(1), result(2, flagged=False)])
    found = {"psi": 0.3, "limit": 0.1, "drifted": True}
    check = {"window_end": 1372500000, "status": "drift", "rows": 5000, "alert_rate": None,
             "features": {"log_amt": {"psi": 0.01, "limit": 0.1, "drifted": False}, "hour": found}}
    database.execute(
        "INSERT INTO drift_checks (window_end, status, result) VALUES (1, 'drift', %s)",
        [json.dumps(check)],
    )
    overview = client.get("/api/overview").json()
    assert (overview["scored"], overview["alerts"]) == (2, 1)
    assert overview["days"] == [{"day": "2013-06-29", "transactions": 2, "alerts": 1}]
    assert overview["drift_status"] == "drift"
    assert client.get("/api/drift").json()["features"][0]["title"] == "Hour of day"


# Examples


def test_every_example_is_valid_and_saves_nothing(client, store):
    for example in EXAMPLES:
        reply = client.post("/api/try", json=example["input"])
        assert reply.status_code == 200, example["id"]
        assert 0 <= reply.json()["score"] <= 1
    assert not store.cards and not store.done
    assert client.post("/api/try", json=EXAMPLES[0]["input"] | {"amount": -1}).status_code == 422


def test_example_history_is_what_it_says():
    when = to_time(2, 12)
    card = {"usual_amount": 70.0, "per_week": 7, "recent_count": 3, "recent_amount": 200.0,
            "recent_hours": 6}
    features = build_history(when, card).features(when, 140.0)
    # One normal purchase a day, the last one a day before the burst: 30 hours ago.
    assert features["count_24h"] == 3 and features["spend_24h"] == 3 * 200
    # So 30, 54, 78, 102, 126 and 150 hours ago are within 7 days (168 hours).
    assert features["count_7d"] == 3 + 6 and features["spend_7d"] == 3 * 200 + 6 * 70
    empty = build_history(when, card | {"per_week": 0, "recent_count": 0})
    assert empty.to_dict() == CardHistory().to_dict()


# Files


@pytest.mark.parametrize("file_format", files.FORMATS)
def test_every_format_gives_the_same_answer(client, store, file_format):
    data = client.get(f"/api/sample?format={file_format}").content
    reply = client.post(f"/api/check?format={file_format}", content=data).json()
    assert reply["problems"] == [] and len(reply["rows"]) == len(sample_rows())
    csv_data = client.get("/api/sample?format=csv").content
    expected = client.post("/api/check?format=csv", content=csv_data).json()["rows"]
    assert [r["score"] for r in reply["rows"]] == [r["score"] for r in expected]
    assert not store.cards and not store.done


def test_card_history_builds_up_inside_a_file_even_when_unsorted(client):
    rows = ["2013-07-01 12:00:00,a,home,900", GOOD, "2013-07-01 11:00:00,b,home,20"]
    reply = client.post("/api/check?format=csv", content=table(*rows)).json()["rows"]
    assert [r["row"] for r in reply] == [2, 3, 4]
    assert [r["first_on_card"] for r in reply] == [False, True, True]
    alone = client.post("/api/check?format=csv", content=table(rows[0])).json()["rows"]
    assert reply[0]["score"] != alone[0]["score"]


def test_bad_rows_are_named_and_good_rows_still_scored(client):
    data = table(
        GOOD, "", "nonsense,a,home,20", "2013-07-01,a,home,-5", "2013-07-01,a,pets,5",
        "2013-07-01,a,home,", "2013-07-01,a,home,nan",
    )
    reply = client.post("/api/check?format=csv", content=data).json()
    assert [r["row"] for r in reply["rows"]] == [2]
    assert reply["problems"] == [
        {"row": 4, "problem": "time is not a date"},
        {"row": 5, "problem": "amount must be a positive number"},
        {"row": 6, "problem": "category is not one the model knows"},
        {"row": 7, "problem": "amount is empty"},
        {"row": 8, "problem": "amount must be a positive number"},
    ]


def test_kaggle_column_names_and_unix_time_work(client):
    data = table("1372672800,home,20", header="unix_time,category,amt")
    ours = client.post("/api/check?format=csv", content=table(GOOD)).json()["rows"]
    assert client.post("/api/check?format=csv", content=data).json()["rows"] == ours


def test_raw_card_numbers_never_come_back(client):
    rows = [f"2013-07-01,{RAW_CARD},home,20", f"{RAW_CARD},x,home,20", f"2013-07-01,x,{RAW_CARD},2",
            f"2013-07-01,x,home,{RAW_CARD}x"]
    for save_as in ("", "&save_as=csv", "&save_as=json"):
        reply = client.post(f"/api/check?format=csv{save_as}", content=table(*rows))
        assert reply.status_code == 200 and "4111" not in reply.text


@pytest.mark.parametrize("file_format, data, message", [
    ("csv", b"", "no transactions"),
    ("csv", b"\xff\xfe\x00", "valid CSV"),
    ("csv", b"time,amount\n1,2", "Missing columns: category"),
    ("json", b"{}", "list of objects"),
    ("json", b"[1]", "list of objects"),
    ("json", b"{oops", "valid JSON"),
    ("xlsx", b"not a zip", "valid XLSX"),
])
def test_unusable_files_get_one_clear_message(client, file_format, data, message):
    reply = client.post(f"/api/check?format={file_format}", content=data)
    assert reply.status_code == 422 and message in reply.json()["detail"]


def test_size_limits(client, monkeypatch):
    monkeypatch.setattr(files, "MAX_ROWS", 3)
    assert "more than 3 rows" in client.post(
        "/api/check?format=csv", content=table(*[GOOD] * 4)).json()["detail"]
    data = client.get("/api/sample?format=xlsx").content
    monkeypatch.setattr(files, "MAX_UNZIPPED", 100)
    assert "unpacked" in client.post("/api/check?format=xlsx", content=data).json()["detail"]
    monkeypatch.setattr(files, "MAX_BYTES", 10)
    assert client.post("/api/check?format=csv", content=table(GOOD)).status_code == 413


@pytest.mark.parametrize("start", "=+-@")
def test_exports_cannot_carry_formulas(client, database, start):
    write(database, [result(1, trans_num=start + "cmd()")])
    text = client.get("/api/alerts/export?format=csv").content.decode("utf-8-sig")
    assert next(csv.DictReader(io.StringIO(text)))["trans_num"] == "'" + start + "cmd()"
    book = load_workbook(io.BytesIO(client.get("/api/alerts/export?format=xlsx").content))
    cell = book.active["A2"]
    assert cell.data_type == "s" and cell.value == "'" + start + "cmd()"


def test_export_uses_the_same_filters_as_the_page(client, database):
    write(database, [result(1, amt=50), result(2, amt=500)])
    rows = client.get("/api/alerts/export?format=json&min_amount=200").json()
    assert [r["trans_num"] for r in rows] == ["t02"]
    assert rows[0]["reasons"][0] == "Amount of 100.00"


def test_excel_dates_are_read(client):
    from datetime import datetime

    book = Workbook()
    for row in (["Time", "Card", "Category", "Amount"], [datetime(2013, 7, 1, 10), "a", "home", 20]):
        book.active.append(row)
    data = io.BytesIO()
    book.save(data)
    ours = client.post("/api/check?format=csv", content=table(GOOD)).json()["rows"]
    assert client.post("/api/check?format=xlsx", content=data.getvalue()).json()["rows"] == ours


# Safety


def test_other_websites_cannot_use_the_api(client, database):
    write(database, [result(1)])
    url, body = "/api/alerts/t01/review", {"verdict": "fraud"}
    for origin in ("https://evil.example", "http://127.0.0.1:9999", "null"):
        assert client.post(url, json=body, headers={"Origin": origin}).status_code == 403
    assert verdicts(database) == []
    assert client.post(url, json=body, headers={"Origin": "http://127.0.0.1"}).status_code == 200
    # A name that points at this computer, as in a DNS rebinding attack.
    assert client.get("/api/overview", headers={"Host": "evil.example"}).status_code == 400


def test_pages_may_not_load_outside_scripts_or_be_framed(client):
    policy = client.get("/health").headers["Content-Security-Policy"]
    assert "default-src 'self'" in policy and "frame-ancestors 'none'" in policy


def test_website_files_are_served_without_hiding_the_api(monkeypatch, tmp_path):
    import api.main as main

    (tmp_path / "index.html").write_text("<h1>site</h1>")
    monkeypatch.setattr(main, "WEBSITE", tmp_path)
    app = create_app(lambda: Scorer(FakeModel(), "test/1", MemoryStore(), FakeExplainer()))
    with TestClient(app, base_url="http://127.0.0.1") as client:
        page = client.get("/")
        assert page.text == "<h1>site</h1>"
        assert page.headers["Cache-Control"] == "no-cache"  # so an update is noticed
        assert len(client.get("/api/categories").json()) == 14
        assert client.get("/api/nothing").status_code == 404
        assert client.get("/../api/main.py").status_code == 404


def test_database_problems_are_explained(client, monkeypatch):
    monkeypatch.setenv("POSTGRES_HOST", "127.0.0.2")
    monkeypatch.setenv("POSTGRES_DB", "missing_database")
    reply = client.get("/api/alerts")
    assert reply.status_code == 503 and reply.json() == {"detail": "PostgreSQL is not reachable"}
