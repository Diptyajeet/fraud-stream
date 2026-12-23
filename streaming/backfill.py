"""Add reasons to flagged transactions stored before reasons existed.

    python -m streaming.backfill
"""

import json

import pandas as pd

from features.explain import Explainer
from features.history import HISTORY_FEATURES
from streaming.database import connect
from streaming.scorer import load_champion


def main() -> None:
    model, version = load_champion()
    with connect() as connection:
        rows = connection.execute(
            "SELECT trans_num, features FROM scored_transactions "
            # Only this model can explain its own scores.
            "WHERE flagged AND reasons IS NULL AND model_version = %s",
            [version],
        ).fetchall()
        if rows:
            features = pd.DataFrame([row[1] for row in rows])
            features = features.astype({name: "float64" for name in HISTORY_FEATURES})
            reasons = Explainer(model).top_reasons(features)
            with connection.transaction(), connection.cursor() as cursor:
                cursor.executemany(
                    "UPDATE scored_transactions SET reasons = %s WHERE trans_num = %s",
                    [(json.dumps(r), row[0]) for r, row in zip(reasons, rows, strict=True)],
                )
    print(f"added reasons to {len(rows)} alerts from {version}")


if __name__ == "__main__":
    main()
