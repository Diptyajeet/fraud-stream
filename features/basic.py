"""Features that need only the transaction itself. Shared by training and serving."""

import numpy as np
import pandas as pd

NUMERIC = ["log_amt"]
CATEGORICAL = ["category", "hour", "weekday"]


def basic_features(transactions: pd.DataFrame) -> pd.DataFrame:
    when = pd.to_datetime(transactions["unix_time"], unit="s")
    return pd.DataFrame(
        {
            # Amounts are heavily skewed; the log stops a few huge ones dominating.
            "log_amt": np.log1p(transactions["amt"]),
            "category": transactions["category"],
            "hour": when.dt.hour,
            "weekday": when.dt.day_of_week,  # Monday = 0
        }
    )
