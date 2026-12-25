"""Score made-up transactions and files, saving nothing.

The server and the public demo, which runs in the visitor's browser, both use this.
"""

from datetime import UTC, datetime

from api import examples, files
from features.wording import describe, title
from streaming.messages import Transaction
from streaming.scorer import Scorer


def explain(effects: list[dict], features: dict) -> list[dict]:
    """Add plain words to each effect."""
    return [
        e | {"title": title(e["feature"]), "text": describe(e["feature"], features[e["feature"]])}
        for e in effects
    ]


def try_one(scorer: Scorer, card: dict) -> dict:
    when = examples.to_time(card["weekday"], card["hour"])
    tx = Transaction("try", when, "0" * 32, card["category"], card["amount"])
    result = scorer.score_with(tx, examples.build_history(when, card))
    return {
        "score": result["score"], "flagged": result["flagged"], "threshold": result["threshold"],
        "effects": explain(scorer.effects(result["features"]), result["features"]),
    }


class Forget:
    """A store that remembers nothing, so a file cannot touch real card history."""

    def load(self, cards, ids):
        return {}, {}

    def save(self, histories, results):
        pass


def score_file(live: Scorer, body: bytes, file_format: str) -> dict:
    """Raises BadFile if the whole file cannot be used."""
    transactions, problems = files.to_transactions(files.read_rows(body, file_format))
    # The same code as the stream, so cards in the file build up history in time order.
    scorer = Scorer(live.model, live.model_version, Forget(), live.explainer)
    first = {}
    for tx in transactions:
        first.setdefault(tx.card, tx.trans_num)
    rows = [
        {
            "row": int(r["trans_num"]),
            "time": datetime.fromtimestamp(r["unix_time"], UTC),
            "category": r["category"], "amount": r["amt"], "score": r["score"],
            "flagged": r["flagged"], "first_on_card": first[r["card"]] == r["trans_num"],
            "reasons": [
                describe(x["feature"], r["features"][x["feature"]]) for x in r["reasons"] or []
            ],
        }
        for r in scorer.process(transactions).results
    ]
    rows.sort(key=lambda r: r["row"])
    return {"rows": rows, "problems": problems, "threshold": float(live.model.threshold)}


def results_file(rows: list[dict], file_format: str) -> bytes:
    rows = [r | {"time": f"{r['time']:%Y-%m-%d %H:%M:%S}"} for r in rows]
    columns = ["row", "time", "category", "amount", "score", "flagged", "reasons"]
    return files.write_rows(rows, columns, file_format)
