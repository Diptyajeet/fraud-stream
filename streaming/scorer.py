"""Score transactions from Kafka.

    python -m streaming.scorer

For each batch: check, skip repeats, calculate features, score, save to Redis,
publish, and only then commit the Kafka position. A crash anywhere means the
batch is read again, and Redis makes the second pass give the same answers.
"""

import argparse
import json
import os
import time
from typing import NamedTuple

# One thread per scorer, set before XGBoost loads. On small batches the extra threads
# only wait in a busy loop: about 9 CPU cores for no more speed (docs/phase7.md).
os.environ.setdefault("OMP_NUM_THREADS", "1")

import pandas as pd

from features.basic import basic_features
from features.history import HISTORY_FEATURES, CardHistory
from streaming.messages import BadMessage, Transaction, decode

GROUP = "scorer"
BATCH_SIZE = 200
BATCH_WAIT = 0.1  # seconds to wait for a batch to fill


class Processed(NamedTuple):
    results: list[dict]  # one per distinct valid transaction; repeats come first
    reasons: list[str | None]  # one per input: None if fine, or why it was rejected
    new: int  # how many results are not repeats


class Summary(NamedTuple):
    new: int
    repeated: int
    rejected: int
    flagged: int  # new ones only


class Scorer:
    """The scoring logic, without Kafka. `store` is a RedisStore or a test copy."""

    def __init__(self, model, model_version: str, store, explainer):
        self.model = model
        self.explainer = explainer
        self.model_version = model_version
        self.store = store

    def process(self, transactions: list[Transaction]) -> Processed:
        histories, done = self.store.load(
            [tx.card for tx in transactions], [tx.trans_num for tx in transactions]
        )
        repeats, fresh, rows, reasons, changed = {}, {}, [], [], {}
        for tx in transactions:
            reason = None
            if tx.trans_num in done:
                repeats[tx.trans_num] = done[tx.trans_num]
            elif tx.trans_num not in fresh:
                history = histories.setdefault(tx.card, CardHistory())
                try:
                    row = history.features(tx.unix_time, tx.amt)
                except ValueError:
                    reason = "older than the card's latest transaction"
                else:
                    history.update(tx.unix_time, tx.amt)
                    changed[tx.card] = history
                    fresh[tx.trans_num] = tx
                    rows.append(row)
            reasons.append(reason)

        new = self._score(list(fresh.values()), rows)
        if new:
            self.store.save(changed, new)
        # Publish repeats again: the crash may have come before the first publish.
        return Processed([*repeats.values(), *new], reasons, len(new))

    def preview(self, tx: Transaction) -> tuple[dict, bool]:
        """Score a "what if" transaction without saving anything.

        Also says whether the card is known. Raises ValueError if the time is
        before the card's latest transaction.
        """
        histories, _ = self.store.load([tx.card], [])
        history = histories.get(tx.card, CardHistory())
        return self.score_with(tx, history), tx.card in histories

    def score_with(self, tx: Transaction, history: CardHistory) -> dict:
        """Score one transaction against a given history, saving nothing."""
        return self._score([tx], [history.features(tx.unix_time, tx.amt)])[0]

    def effects(self, features: dict) -> list[dict]:
        """How much each feature raised or lowered a stored score, largest first."""
        row = pd.DataFrame([features])
        row = row.astype({name: "float64" for name in HISTORY_FEATURES if name in row})
        effects = self.explainer.effects(row).iloc[0]
        order = effects.abs().sort_values(ascending=False).index
        return [{"feature": f, "effect": round(float(effects[f]), 4)} for f in order]

    def _score(self, transactions: list[Transaction], rows: list[dict]) -> list[dict]:
        if not transactions:
            return []
        history = pd.DataFrame(rows, columns=HISTORY_FEATURES)
        optional = ["seconds_since_last", "amt_vs_average"]
        history = history.astype({name: "float64" for name in optional})
        features = pd.concat([basic_features(pd.DataFrame(transactions)), history], axis=1)
        scores = self.model.score_rows(features)
        flagged = scores >= self.model.threshold
        # Explaining is slow, so do it only for flagged transactions.
        reasons = iter(self.explainer.top_reasons(features[flagged]) if flagged.any() else [])
        # NaN is not valid JSON, so missing values become null.
        records = features.astype(object).where(features.notna(), None).to_dict("records")
        return [
            {
                **tx._asdict(),
                "score": float(score),
                "flagged": bool(is_flagged),
                "threshold": float(self.model.threshold),
                "model_version": self.model_version,
                "features": record,
                "reasons": next(reasons) if is_flagged else None,
            }
            for tx, score, is_flagged, record in zip(
                transactions, scores, flagged, records, strict=True
            )
        ]


def handle_batch(raw: list[bytes | None], scorer: Scorer, publish, reject) -> Summary:
    """Process one batch of message values.

    `publish(result, position)` and `reject(raw, reason)` send output. `position` says
    which message in the batch the result belongs to. The caller must
    confirm they arrived before committing the batch.
    """
    good, positions = [], []
    for position, value in enumerate(raw):
        try:
            good.append(decode(value))
            positions.append(position)
        except BadMessage as error:
            reject(value, str(error))
    results, reasons, new = scorer.process(good)
    for position, reason in zip(positions, reasons, strict=True):
        if reason:
            reject(raw[position], reason)
    # Reversed, so that the first copy of a repeated transaction wins.
    first = {tx.trans_num: at for tx, at in reversed(list(zip(good, positions)))}
    for result in results:
        publish(result, first[result["trans_num"]])
    late = sum(reason is not None for reason in reasons)
    return Summary(
        new=new,
        repeated=len(good) - late - new,
        rejected=len(raw) - len(good) + late,
        flagged=sum(r["flagged"] for r in results[len(results) - new :]),
    )


def load_champion():
    """The model in use, and its version."""
    from training.registry import Registry

    champion = Registry().champion()
    return champion.model, champion.version


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--stop-when-idle", type=float, help="exit after this many quiet seconds")
    parser.add_argument("--metrics-port", type=int, default=8100, help="0 turns metrics off")
    args = parser.parse_args()

    from redis import Redis

    from features.explain import Explainer
    from streaming import kafka, metrics
    from streaming.config import redis_url
    from streaming.state import RedisStore

    model, version = load_champion()
    store = RedisStore(Redis.from_url(redis_url()))
    scorer = Scorer(model, version, store, Explainer(model))
    kafka.ensure_topics()
    producer = kafka.ReliableProducer()
    consumer = kafka.make_consumer(GROUP)
    consumer.subscribe([kafka.TRANSACTIONS])
    metrics.serve(args.metrics_port)
    lag = metrics.LagWatcher("scorer", consumer)

    messages = []

    def publish(result: dict, position: int) -> None:
        # Pass on when the transaction was sent, so the writer can time the whole trip.
        sent = str(messages[position].timestamp()[1]).encode()
        producer.send(
            kafka.SCORED, result["card"], json.dumps(result).encode(), headers={"sent_ms": sent}
        )

    def reject(raw: bytes | None, reason: str) -> None:
        print(f"rejected: {reason}", flush=True)
        producer.send(kafka.DEAD_LETTER, None, raw or b"", headers={"reason": reason.encode()})

    print(f"scoring with {version}", flush=True)
    total, last_message = 0, time.monotonic()
    try:
        while True:
            messages = kafka.read_batch(consumer, BATCH_SIZE, BATCH_WAIT)
            lag.update()
            if messages:
                summary = handle_batch([m.value() for m in messages], scorer, publish, reject)
                producer.flush()
                consumer.commit(asynchronous=False)
                metrics.record_scored(summary, messages)
                total += summary.new + summary.repeated
                last_message = time.monotonic()
                print(f"scored {total}", flush=True)
            elif not consumer.assignment():
                last_message = time.monotonic()  # still joining: not idle yet
            elif args.stop_when_idle and time.monotonic() - last_message > args.stop_when_idle:
                break
    except KeyboardInterrupt:
        pass
    finally:
        consumer.close()


if __name__ == "__main__":
    main()
