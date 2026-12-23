import pandas as pd
import pytest

from training.load import load_transactions

ROW = {
    "trans_date_trans_time": "2019-01-01 00:00:18", "cc_num": 4111222233334444,
    "merchant": "m", "category": "travel", "amt": 9.5, "first": "Zebedee",
    "last": "Q", "gender": "F", "street": "1 Road", "city": "X", "state": "NC",
    "zip": 1, "lat": 1.0, "long": 1.0, "city_pop": 1, "job": "j",
    "dob": "1990-01-01", "trans_num": "a", "unix_time": 1325376018,
    "merch_lat": 1.0, "merch_long": 1.0, "is_fraud": 0,
}


def write(tmp_path, *rows):
    path = tmp_path / "x.csv"
    pd.DataFrame(rows).to_csv(path)
    return path


def test_only_needed_columns_are_loaded(tmp_path):
    df = load_transactions(write(tmp_path, ROW))
    assert list(df.columns) == [
        "trans_num", "unix_time", "card", "category", "amt",
        "lat", "long", "merch_lat", "merch_long", "is_fraud",
    ]


def test_raw_card_number_does_not_survive_loading(tmp_path):
    df = load_transactions(write(tmp_path, ROW, ROW | {"trans_num": "b"}))
    assert str(ROW["cc_num"]) not in df.to_csv()
    assert df.card.nunique() == 1 and len(df.card[0]) == 32


def test_missing_column_is_named(tmp_path):
    row = {k: v for k, v in ROW.items() if k != "amt"}
    with pytest.raises(ValueError, match="amt"):
        load_transactions(write(tmp_path, row))


@pytest.mark.parametrize(
    "second, message",
    [
        ({}, "duplicate"),
        ({"trans_num": "b", "amt": None}, "missing values"),
        ({"trans_num": "b", "is_fraud": 2}, "0 or 1"),
    ],
)
def test_bad_rows_are_rejected(tmp_path, second, message):
    with pytest.raises(ValueError, match=message):
        load_transactions(write(tmp_path, ROW, ROW | second))
