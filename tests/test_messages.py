import json

import pytest

from streaming.messages import BadMessage, Transaction, decode, encode

TX = Transaction("t1", 1325376018, "a" * 32, "travel", 9.5)


def test_round_trip():
    assert decode(encode(TX)) == TX


@pytest.mark.parametrize("raw", [None, b"", b"{oops", b"\xff\xfe", b"[1]", b"null"])
def test_garbage_is_rejected(raw):
    with pytest.raises(BadMessage):
        decode(raw)


@pytest.mark.parametrize(
    "change, reason",
    [
        ({"trans_num": ""}, "trans_num"),
        ({"trans_num": 7}, "trans_num"),
        ({"unix_time": 1.5}, "unix_time"),
        ({"unix_time": True}, "unix_time"),
        ({"unix_time": -1}, "unix_time"),
        ({"category": None}, "category"),
        ({"amt": "9.5"}, "amt"),
        ({"amt": 0}, "amt"),
        ({"amt": float("nan")}, "amt"),
        ({"amt": float("inf")}, "amt"),
    ],
)
def test_bad_fields_are_named(change, reason):
    with pytest.raises(BadMessage, match=reason):
        decode(json.dumps(TX._asdict() | change).encode())


def test_missing_field_is_named():
    data = TX._asdict()
    del data["amt"]
    with pytest.raises(BadMessage, match="missing fields: amt"):
        decode(json.dumps(data).encode())


def test_raw_card_number_is_rejected_without_repeating_it():
    with pytest.raises(BadMessage) as error:
        decode(encode(TX._replace(card="4111222233334444")))
    assert "4111" not in str(error.value)
