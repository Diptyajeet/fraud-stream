"""Build the feature table by replaying transactions in time order.

    python -m features.build
"""

import time
from pathlib import Path

import pandas as pd

from features.basic import CATEGORICAL, NUMERIC, basic_features
from features.distance import distance_km
from features.history import HISTORY_FEATURES, CardHistory
from training.load import CARD, ID, LABEL, TIME, load_transactions

FEATURES = [*NUMERIC, *CATEGORICAL, "distance_km", *HISTORY_FEATURES]
RAW = Path("data/raw")
OUTPUT = Path("data/processed/features.parquet")


def history_features(transactions: pd.DataFrame, earlier: dict | None = None) -> pd.DataFrame:
    """Replay time-ordered rows. Features are read before the state is updated.

    `earlier` holds card histories to continue from. It is updated in place.
    """
    cards = {} if earlier is None else earlier
    columns = {name: [] for name in HISTORY_FEATURES}
    for card, when, amount in zip(
        transactions[CARD], transactions[TIME], transactions["amt"]
    ):
        history = cards.setdefault(card, CardHistory())
        for name, value in history.features(when, amount).items():
            columns[name].append(value)
        history.update(when, amount)

    out = pd.DataFrame(columns, index=transactions.index)
    optional = ["seconds_since_last", "amt_vs_average"]
    return out.astype({name: "float64" for name in optional})  # None becomes NaN


def build_features(transactions: pd.DataFrame) -> pd.DataFrame:
    """Return id, time, hashed card, label and FEATURES, sorted by time."""
    tx = transactions.sort_values([TIME, ID], ignore_index=True)
    distance = distance_km(tx["lat"], tx["long"], tx["merch_lat"], tx["merch_long"])
    return pd.concat(
        [
            tx[[ID, TIME, CARD, LABEL]],
            basic_features(tx),
            distance.rename("distance_km"),
            history_features(tx),
        ],
        axis=1,
    )


def main() -> None:
    # One replay over both files: test-period cards keep their earlier history.
    # `source` lets Phase 3 separate the test period again.
    tx = pd.concat(
        [
            load_transactions(RAW / "fraudTrain.csv").assign(source="history"),
            load_transactions(RAW / "fraudTest.csv").assign(source="test"),
        ],
        ignore_index=True,
    )
    started = time.perf_counter()
    table = build_features(tx).merge(tx[[ID, "source"]], on=ID, validate="1:1")
    seconds = time.perf_counter() - started
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    table.to_parquet(OUTPUT, index=False)
    print(f"{len(table):,} rows, {len(FEATURES)} features in {seconds:.1f} s -> {OUTPUT}")
    print("Missing values:", table.isna().sum().loc[lambda n: n > 0].to_dict())


if __name__ == "__main__":
    main()
