import json

import numpy as np
import pandas as pd
import pytest

from features.build import build_features
from features.history import HISTORY_FEATURES
from streaming.messages import Transaction, encode
from streaming.scorer import Scorer, handle_batch
from tests.helpers import FakeExplainer, FakeModel, MemoryStore

CARDS = [letter * 32 for letter in "abc"]


def make(n=300):
    rng = np.random.default_rng(0)
    times = 1325376000 + np.sort(rng.integers(0, 200, n)) * 5000  # includes ties
    return [
        Transaction(f"t{i:04d}", int(times[i]), str(rng.choice(CARDS)), "home",
                    round(float(rng.uniform(1, 500)), 2))
        for i in range(n)
    ]


TXS = make()
RAW = [encode(tx) for tx in TXS]


class Crash(Exception):
    pass


class Pipeline:
    """A tiny Kafka: a log of messages, a committed position, and two outputs."""

    def __init__(self, raw, batch=20):
        self.raw, self.batch = raw, batch
        self.store = MemoryStore()
        self.committed, self.published, self.rejected = 0, [], []

    def run(self, crash_at=None):
        """Process from the committed position. `crash_at` is (batch number, step)."""
        store, number = self.store, 0
        while self.committed < len(self.raw):
            step = crash_at[1] if crash_at and crash_at[0] == number else None
            scorer = Scorer(FakeModel(), "test/1", CrashingStore(store, step), FakeExplainer())

            def publish(result, _position):
                if step == "during publish" and len(self.published) % 7 == 6:
                    raise Crash
                self.published.append(json.loads(json.dumps(result, allow_nan=False)))

            batch = self.raw[self.committed : self.committed + self.batch]
            handle_batch(batch, scorer, publish, lambda raw, why: self.rejected.append((raw, why)))
            if step == "before commit":
                raise Crash
            self.committed += len(batch)
            number += 1
        return self

    def rows(self):
        """What PostgreSQL would hold: the first result for each transaction."""
        rows = {}
        for result in self.published:
            rows.setdefault(result["trans_num"], result)
        return rows


class CrashingStore:
    def __init__(self, store, step):
        self.store, self.step = store, step

    def load(self, *args):
        return self.store.load(*args)

    def save(self, *args):
        if self.step == "before save":
            raise Crash
        self.store.save(*args)
        if self.step == "after save":
            raise Crash


CLEAN = Pipeline(RAW).run()


def test_streamed_features_equal_offline_features():
    offline = build_features(
        pd.DataFrame(TXS).assign(lat=0.0, long=0.0, merch_lat=0.0, merch_long=0.0, is_fraud=0)
    ).set_index("trans_num")
    rows = CLEAN.rows()
    assert len(rows) == len(TXS)
    streamed = pd.DataFrame({i: r["features"] for i, r in rows.items()}).T.loc[offline.index]
    for name in ["log_amt", "category", "hour", "weekday", *HISTORY_FEATURES]:
        expected = [None if pd.isna(v) else v for v in offline[name]]
        assert list(streamed[name]) == expected, name


@pytest.mark.parametrize("step", ["before save", "after save", "during publish", "before commit"])
@pytest.mark.parametrize("number", [0, 3, 14])
def test_crash_and_restart_loses_and_changes_nothing(step, number):
    pipeline = Pipeline(RAW)
    with pytest.raises(Crash):
        pipeline.run(crash_at=(number, step))
    pipeline.run()
    assert pipeline.rows() == CLEAN.rows()
    assert pipeline.store.cards == CLEAN.store.cards
    # Any repeated output is identical, so it does not matter which copy is kept.
    for result in pipeline.published:
        assert result == CLEAN.rows()[result["trans_num"]]


def test_only_flagged_transactions_get_their_own_reasons():
    results = CLEAN.rows().values()
    assert {r["flagged"] for r in results} == {True, False}
    for r in results:
        expected = [{"feature": "hour", "effect": r["features"]["hour"] + 1.0}]
        assert r["reasons"] == (expected if r["flagged"] else None)


def test_preview_matches_the_stream_and_saves_nothing():
    pipeline = Pipeline(RAW[:200]).run()
    before = dict(pipeline.store.cards), dict(pipeline.store.done)
    scorer = Scorer(FakeModel(), "test/1", pipeline.store, FakeExplainer())
    tx = TXS[200]
    result, known = scorer.preview(tx)
    assert known
    assert result == CLEAN.rows()[tx.trans_num]
    assert not scorer.preview(tx._replace(card="f" * 32))[1]
    assert (pipeline.store.cards, pipeline.store.done) == before
    with pytest.raises(ValueError):
        scorer.preview(tx._replace(unix_time=5))


def test_batch_size_does_not_change_results():
    assert Pipeline(RAW, batch=1).run().rows() == CLEAN.rows()


def test_published_position_is_the_first_copy_of_the_message():
    raw = [b"bad", RAW[0], RAW[1], RAW[0]]
    seen = []
    scorer = Scorer(FakeModel(), "test/1", MemoryStore(), FakeExplainer())
    handle_batch(raw, scorer, lambda r, at: seen.append((r["trans_num"], at)), lambda *r: None)
    assert seen == [("t0000", 1), ("t0001", 2)]


def test_duplicates_change_nothing():
    # Each message twice in a row, then everything once more at the end.
    doubled = [value for value in RAW for _ in range(2)] + RAW
    pipeline = Pipeline(doubled).run()
    assert pipeline.rows() == CLEAN.rows()
    assert pipeline.store.cards == CLEAN.store.cards
    assert pipeline.rejected == []


def test_bad_messages_are_rejected_without_affecting_others():
    late = encode(Transaction("late", 5, TXS[0].card, "home", 1.0))
    bad = [b"{oops", encode(TXS[0]._replace(trans_num="x", amt=-1.0)), late]
    mixed = RAW[:100] + bad + RAW[100:]
    pipeline = Pipeline(mixed).run()
    assert pipeline.rows() == CLEAN.rows()
    assert pipeline.store.cards == CLEAN.store.cards
    assert [raw for raw, _ in pipeline.rejected] == bad
    assert "older" in pipeline.rejected[2][1]


def test_a_store_that_forgets_repeats_would_fail():
    """Proves the crash test can fail: without saved results, history is wrong."""

    class Forgetful(MemoryStore):
        def load(self, cards, ids):
            return super().load(cards, [])

    pipeline = Pipeline(RAW)
    pipeline.store = Forgetful()
    with pytest.raises(Crash):
        pipeline.run(crash_at=(3, "before commit"))
    pipeline.run()
    assert pipeline.store.cards != CLEAN.store.cards or pipeline.rejected
