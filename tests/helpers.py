"""Stand-ins for the model and Redis, so scoring can be tested without services."""

import json
import socket

import numpy as np

from features.history import CardHistory


class FakeModel:
    """Scores depend on the history features, so wrong history gives wrong scores."""

    threshold = 0.5

    def score_rows(self, df):
        ratio = df["amt_vs_average"].fillna(1.0).to_numpy()
        busy = df["count_24h"].to_numpy() + df["spend_7d"].to_numpy() / 1000
        return 1 / (1 + np.exp(2 - ratio - busy / 10))


class MemoryStore:
    """Same behaviour as RedisStore, including storing everything as JSON."""

    def __init__(self):
        self.cards, self.done = {}, {}

    def load(self, cards, ids):
        return (
            {c: CardHistory.from_dict(json.loads(self.cards[c])) for c in cards if c in self.cards},
            {i: json.loads(self.done[i]) for i in ids if i in self.done},
        )

    def save(self, histories, results):
        self.cards |= {c: json.dumps(h.to_dict()) for c, h in histories.items()}
        self.done |= {r["trans_num"]: json.dumps(r) for r in results}


class FakeExplainer:
    """One predictable reason per row, taken from the row itself."""

    def top_reasons(self, features):
        return [[{"feature": "hour", "effect": float(h) + 1}] for h in features["hour"]]

    def effects(self, features):
        return features[["log_amt", "hour"]].astype(float)


def listening(*ports) -> bool:
    """False only if nothing is listening. Any other fault must fail the test."""
    for port in ports:
        try:
            socket.create_connection(("127.0.0.1", port), timeout=2).close()
        except OSError:
            return False
    return True
