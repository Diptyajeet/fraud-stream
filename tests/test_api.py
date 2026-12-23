import pytest
from fastapi.testclient import TestClient
from redis import ConnectionError

from api.main import create_app
from streaming.messages import Transaction
from streaming.scorer import Scorer
from tests.helpers import FakeExplainer, FakeModel, MemoryStore

CARD = "a" * 32
BODY = {"card": CARD, "unix_time": 1372500000, "category": "home", "amt": 900.0}


class Client:
    up = True

    def ping(self):
        if not self.up:
            raise ConnectionError("down")


@pytest.fixture
def scorer():
    store = MemoryStore()
    store.client = Client()
    scorer = Scorer(FakeModel(), "test/1", store, FakeExplainer())
    scorer.process([Transaction("t1", 1372400000, CARD, "home", 100.0)])
    return scorer


@pytest.fixture
def client(scorer):
    with TestClient(create_app(lambda: scorer), base_url="http://127.0.0.1") as client:
        yield client


def test_score_equals_the_stream_and_changes_nothing(client, scorer):
    before = dict(scorer.store.cards), dict(scorer.store.done)
    reply = client.post("/score", json=BODY).json()
    assert client.post("/score", json=BODY).json() == reply
    assert (scorer.store.cards, scorer.store.done) == before

    [streamed], *_ = scorer.process([Transaction("t2", BODY["unix_time"], CARD, "home", 900.0)])
    assert reply["score"] == streamed["score"]
    assert reply["flagged"] and reply["known_card"]
    assert reply["reasons"] == ["Made between 10:00 and 10:59"]


def test_new_card_is_reported(client):
    assert client.post("/score", json=BODY | {"card": "b" * 32}).json()["known_card"] is False


@pytest.mark.parametrize(
    "change", [{"amt": -1}, {"amt": "x"}, {"card": None}, {"unix_time": 1.5}, {"category": ""}]
)
def test_bad_input_is_refused(client, change):
    assert client.post("/score", json=BODY | change).status_code == 422


@pytest.mark.parametrize("card", ["4111222233334444", 4111222233334444])
def test_raw_card_number_is_refused_and_not_repeated(client, card):
    reply = client.post("/score", json=BODY | {"card": card})
    assert reply.status_code == 422
    assert "4111" not in reply.text


def test_time_before_latest_transaction_is_a_conflict(client):
    assert client.post("/score", json=BODY | {"unix_time": 5}).status_code == 409


def test_health(client, scorer):
    assert client.get("/health").json() == {"status": "ok", "model_version": "test/1"}
    scorer.store.client.up = False
    assert client.get("/health").status_code == 503


def test_metrics_count_score_requests(client):
    client.post("/score", json=BODY)
    client.post("/score", json=BODY | {"amt": -1})
    text = client.get("/metrics/").text
    assert 'fraud_api_requests_total{status="200"}' in text
    assert 'fraud_api_requests_total{status="422"}' in text
