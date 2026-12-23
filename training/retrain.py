"""Train a new model as if today were --as-of, and use it only if it is better.

    python -m training.retrain --as-of 2013-11-01

    ... train ...| tune 28 d | select 28 d | compare 28 d | no labels yet 30 d | as-of

Restart the scorer and the drift monitor after a promotion.
"""

import argparse
import json
from pathlib import Path
from typing import NamedTuple

import mlflow
import numpy as np
import pandas as pd

from monitoring.reference import reference_for
from streaming.replay import to_seconds
from training.cost import total_cost
from training.dataset import TABLE, Periods, load_before
from training.evaluate import measure_slices
from training.load import CARD, LABEL, TIME
from training.metrics import pr_auc
from training.registry import EXPERIMENT, MODEL_NAME, Registry
from training.train_xgboost import REPORT_PATH as PHASE3_REPORT
from training.train_xgboost import finish, fit_xgboost

DAY = 24 * 3600
LABEL_DELAY = 30 * DAY
PERIOD = 28 * DAY  # whole weeks, so every weekday counts equally
RESAMPLES = 500
CONFIDENCE = 0.95
REPORTS = Path("reports/retraining")


class Cuts(NamedTuple):
    tune: int
    select: int
    compare: int
    labels_end: int


def cuts(as_of: int) -> Cuts:
    end = as_of - LABEL_DELAY
    return Cuts(end - 3 * PERIOD, end - 2 * PERIOD, end - PERIOD, end)


def divide(df: pd.DataFrame, at: Cuts) -> tuple[Periods, pd.DataFrame]:
    """The rows for building the new model, and the rows for comparing."""
    def between(start, end):
        return df[(df[TIME] >= start) & (df[TIME] < end)].reset_index(drop=True)

    periods = Periods(
        between(0, at.tune), between(at.tune, at.select), between(at.select, at.compare)
    )
    compare = between(at.compare, at.labels_end)
    if any(part.empty for part in (*periods, compare)):
        raise SystemExit("not enough labelled history before that date")
    return periods, compare


def win_share(rows: pd.DataFrame, new: np.ndarray, old: np.ndarray, seed: int = 0) -> float:
    """Share of random re-samples in which the new model has the higher PR-AUC.

    Whole cards are re-sampled, because one card's transactions are not
    independent. A tie is not a win.
    """
    rng = np.random.default_rng(seed)
    codes, cards = pd.factorize(rows[CARD])
    y, wins = rows[LABEL].to_numpy(), 0
    for _ in range(RESAMPLES):
        picks = np.bincount(rng.integers(0, len(cards), len(cards)), minlength=len(cards))
        weights = picks[codes]
        if (weights * y).sum() == 0:
            continue
        wins += pr_auc(y, new, weights) > pr_auc(y, old, weights)
    return wins / RESAMPLES


def compare_models(rows: pd.DataFrame, new, old) -> dict:
    y, amounts = rows[LABEL].to_numpy(), rows["amt"].to_numpy()
    scores = {"new": new.score_rows(rows), "current": old.score_rows(rows)}
    models = {"new": new, "current": old}
    cost = {
        name: total_cost(y, amounts, scores[name] >= models[name].threshold) for name in models
    }
    wins = win_share(rows, scores["new"], scores["current"])
    return {
        "metrics": {n: measure_slices(rows, scores[n], models[n].threshold) for n in models},
        "win_share": wins,
        "promote": bool(wins >= CONFIDENCE and cost["new"] <= cost["current"]),
    }


def run(
    as_of: str, registry: Registry, table: Path = TABLE, phase3: Path = PHASE3_REPORT,
    reports: Path = REPORTS,
) -> dict:
    at = cuts(to_seconds(as_of))
    champion = registry.champion()
    if champion.labels_until >= at.compare:
        raise SystemExit(
            f"unfair comparison: {champion.version} has already seen labels from the "
            "comparison period. Choose a later --as-of."
        )
    # Newer rows are never read, so late labels cannot leak in.
    periods, compare = divide(load_before(at.labels_end, table), at)

    best = json.loads(phase3.read_text())["best_trial"]
    trees, _ = fit_xgboost(periods, best["features"], best["settings"])
    model, selected = finish(trees, periods)
    result = compare_models(compare, model, champion.model)

    mlflow.set_experiment(EXPERIMENT)
    with mlflow.start_run(run_name=f"retrain {as_of}"):
        mlflow.log_params({"as_of": as_of, "threshold": model.threshold, "against": champion.version})
        mlflow.log_metrics(
            {f"{n}.pr_auc": m["all"]["pr_auc"] for n, m in result["metrics"].items()}
            | {"win_share": result["win_share"], "promoted": float(result["promote"])}
        )
        number = registry.add(model, int(periods.select[TIME].max())) if result["promote"] else None
    if number:
        validation = pd.concat([periods.tune, periods.select], ignore_index=True)
        reference = reference_for(model, f"{MODEL_NAME}/{number}", periods.train, validation)
        registry.save_reference(number, reference)
        registry.promote(number)

    report = {
        "data": "Kaggle kartik2112/fraud-detection (simulated)",
        "note": "Simulates later retraining with labels from the Phase 3 test period. "
        "This is not a second test result.",
        "as_of": as_of,
        "periods": {
            name: {"rows": len(p), "fraud": int(p[LABEL].sum()),
                   "start": str(pd.to_datetime(p[TIME].min(), unit="s")),
                   "end": str(pd.to_datetime(p[TIME].max(), unit="s"))}
            for name, p in {**periods._asdict(), "compare": compare}.items()
        },
        "current": champion.version,
        "new": f"{MODEL_NAME}/{number}" if number else "not registered",
        "new_threshold": selected["threshold"],
        "current_threshold": champion.model.threshold,
        **result,
    }
    reports.mkdir(parents=True, exist_ok=True)
    (reports / f"{as_of}.json").write_text(json.dumps(report, indent=2) + "\n")
    return report


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--as-of", required=True, help="pretend today is this date (UTC)")
    report = run(parser.parse_args().as_of, Registry())
    print(f"\n{'model':<10}{'cards':<20}{'PR-AUC':>8}{'recall':>8}{'prec.':>7}{'cost':>9}")
    for name, slices in report["metrics"].items():
        for part, m in slices.items():
            t = m["at_threshold"]
            print(f"{name:<10}{part:<20}{m['pr_auc']:>8.4f}{t['recall']:>8.3f}{t['precision'] or 0:>7.3f}{t['cost']:>9.0f}")
    print(f"new model has the higher PR-AUC in {report['win_share']:.1%} of re-samples")
    if report["promote"]:
        print(f"PROMOTED {report['new']} over {report['current']}. Restart the scorer and drift monitor.")
    else:
        print(f"NOT promoted: {report['current']} stays in use.")


if __name__ == "__main__":
    main()
