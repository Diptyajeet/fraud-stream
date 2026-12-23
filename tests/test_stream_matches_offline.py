"""The real model and real transactions, through the scoring code without Kafka."""

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from features.explain import Explainer
from streaming.messages import Transaction, encode
from streaming.replay import histories_before, load_replay, to_seconds
from streaming.scorer import Scorer, handle_batch
from tests.helpers import MemoryStore
from training.dataset import TABLE

MODELS = Path("models/phase3.joblib")
pytestmark = pytest.mark.skipif(
    not (TABLE.exists() and MODELS.exists()), reason="feature table or model not built"
)
COUNT = 20_000


def test_seeded_stream_equals_offline_features_and_scores():
    import joblib

    model = joblib.load(MODELS)["xgboost"]
    start = to_seconds("2013-06-22")
    replay = load_replay()
    store = MemoryStore()
    store.save(histories_before(replay, start), [])
    sample = replay[replay.unix_time >= start].head(COUNT)

    results, rejected = [], []
    raw = [encode(Transaction(*row)) for row in sample.itertuples(index=False)]
    scorer = Scorer(model, "test/1", store, Explainer(model))
    for i in range(0, len(raw), 200):
        handle_batch(raw[i : i + 200], scorer, lambda r, _: results.append(r), lambda *r: rejected.append(r))
    assert rejected == [] and len(results) == COUNT

    offline = pd.read_parquet(TABLE, filters=[("trans_num", "in", list(sample.trans_num))])
    offline = offline.set_index("trans_num").loc[[r["trans_num"] for r in results]]
    names = list(results[0]["features"])
    assert set(names) == set(offline.columns) - {
        "unix_time", "card", "is_fraud", "distance_km", "source"
    }
    streamed = pd.DataFrame([r["features"] for r in results], index=offline.index)
    pd.testing.assert_frame_equal(
        streamed, offline[names], check_dtype=False, check_exact=True
    )
    np.testing.assert_array_equal([r["score"] for r in results], model.score_rows(offline))
