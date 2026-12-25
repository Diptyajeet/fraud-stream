"""Save what the public demo shows: one scored week, and the model in use.

    python -m demo.snapshot

Run it on the computer that has the model and the scored transactions. It asks the
real API, so the demo shows exactly what the server would. Reviews are left out.
Everything in demo/saved becomes PUBLIC: check it before you commit it.
"""

import json
from pathlib import Path

import numpy as np
from fastapi.testclient import TestClient

from api.main import app
from demo.browser import load

SAVED = Path("demo/saved")


def write(name: str, value) -> None:
    (SAVED / name).write_text(json.dumps(value, separators=(",", ":")), encoding="utf-8")


def save_model(scorer) -> None:
    model, trees = scorer.model, scorer.model.model["model"]
    trees.get_booster().save_model(SAVED / "model.json")
    saved = json.loads((SAVED / "model.json").read_text())
    # XGBoost 3 writes the starting score as "[0.005]". The older version in Pyodide
    # misreads the brackets without an error, which makes every score wrong.
    start = saved["learner"]["learner_model_param"]
    start["base_score"] = start["base_score"].strip("[]")
    write("model.json", saved)
    encoder = model.model["encode"]
    write("about.json", {
        "version": scorer.model_version, "threshold": float(model.threshold),
        "slope": float(model.calibrator.slope), "intercept": float(model.calibrator.intercept),
        "rounds": trees.best_iteration + 1,  # training stopped improving here
        "categories": encoder.named_transformers_["one_hot"].categories_[0].tolist(),
        "numeric": list(encoder.transformers_[1][2]),
    })


def main() -> None:
    SAVED.mkdir(exist_ok=True)
    with TestClient(app, base_url="http://127.0.0.1") as client:
        def get(path):
            reply = client.get("/api" + path)
            reply.raise_for_status()
            return reply.json()

        first = get("/alerts?show=all")
        pages = -(-first["total"] // first["page_size"])
        listed = [a for p in range(1, pages + 1) for a in get(f"/alerts?show=all&page={p}")["items"]]
        alerts = [
            a | get(f"/alerts/{a['trans_num']}") | {"verdict": None, "reviews": []} for a in listed
        ]
        examples = get("/examples")
        write("snapshot.json", {
            "overview": get("/overview") | {"redis_up": None, "reviewed": 0, "marked_fraud": 0},
            "categories": get("/categories"), "drift": get("/drift"),
            "examples": examples, "alerts": alerts,
        })
        save_model(app.state.scorer)
        # The server's own answers, for the tests to compare with.
        sample = client.get("/api/sample?format=csv").content
        expected = {
            "try": [client.post("/api/try", json=e["input"]).json() for e in examples],
            "check": client.post("/api/check?format=csv", content=sample).json(),
        }
        write("expected.json", expected)

    from api import scoring

    ours = [scoring.try_one(load(str(SAVED)), e["input"])["score"] for e in examples]
    gap = np.abs(np.array(ours) - [e["score"] for e in expected["try"]]).max()
    print(f"{len(alerts)} alerts saved. Largest score difference in the examples: {gap:.1e}")


if __name__ == "__main__":
    main()
