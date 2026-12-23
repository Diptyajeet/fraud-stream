"""Load the raw CSVs, keeping only the columns the features need.

Names, addresses and birth dates are never read. The card number is replaced by
a keyed hash before this module returns. Coordinates are used only for distance.
Time comes from `unix_time`: `trans_date_trans_time` mishandles leap days, so it
is out of order and gives inconsistent weekdays (see docs/phase1.md).
"""

import pandas as pd

from features.card import hash_card, load_key

ID = "trans_num"
TIME = "unix_time"
LABEL = "is_fraud"
CARD = "card"
RAW_CARD = "cc_num"
COLUMNS = [
    ID, TIME, RAW_CARD, "category", "amt", "lat", "long", "merch_lat", "merch_long", LABEL,
]


def load_transactions(path) -> pd.DataFrame:
    header = pd.read_csv(path, nrows=0).columns
    missing = [c for c in COLUMNS if c not in header]
    if missing:
        raise ValueError(f"{path}: missing columns {missing}")

    df = pd.read_csv(path, usecols=COLUMNS, dtype={RAW_CARD: str})[COLUMNS]
    if df.isna().any().any():
        raise ValueError(f"{path}: missing values in required columns")
    if not df[ID].is_unique:
        raise ValueError(f"{path}: duplicate transaction ids")
    if not df[LABEL].isin([0, 1]).all():
        raise ValueError(f"{path}: {LABEL} must be 0 or 1")

    key = load_key()
    hashes = {number: hash_card(number, key) for number in df[RAW_CARD].unique()}
    df[RAW_CARD] = df[RAW_CARD].map(hashes)
    return df.rename(columns={RAW_CARD: CARD})
