"""Tune XGBoost, compare it with logistic regression, and register it in MLflow.

    python -m training.train_xgboost

Uses training and validation rows only. The test set is for final_test.py.
"""

import json
import os
import platform
import time
from pathlib import Path


import joblib
import mlflow
import numpy as np
import pandas as pd
import xgboost
from sklearn.pipeline import Pipeline
from xgboost import XGBClassifier

from features.build import FEATURES
from monitoring.reference import reference_for
from training.calibration import choose_calibrator, reliability_table
from training.cost import REVIEW_COST, best_threshold
from training.dataset import TABLE, Periods, load_periods
from training.evaluate import cost_sensitivity, measure_slices
from training.load import LABEL, TIME
from training.metrics import pr_auc
from training.models import CalibratedModel, history_logistic, tree_encoder
from training.registry import CHAMPION, EXPERIMENT, MODEL_NAME, TRACKING, Registry
from training.train_baseline import build_model as phase1_baseline

SEED = 0
TRIALS = 20
MAX_TREES = 400
STOP_AFTER = 25  # trees without improvement
THREADS = max(1, (os.cpu_count() or 2) - 4)  # leave the laptop usable
OPTIONAL_FEATURES = [["weekday"], ["distance_km"], ["weekday", "distance_km"]]
MODELS_PATH = Path("models/phase3.joblib")
REPORT_PATH = Path("reports/phase3_validation.json")


def random_settings(rng: np.random.Generator, imbalance: float) -> dict:
    """`imbalance` is genuine rows per fraud: the usual full class weight."""
    return {
        "max_depth": int(rng.integers(3, 9)),
        "learning_rate": float(rng.choice([0.05, 0.1, 0.2])),
        "min_child_weight": int(rng.choice([1, 5, 20])),
        "subsample": float(rng.choice([0.7, 0.85, 1.0])),
        "colsample_bytree": float(rng.choice([0.6, 0.8, 1.0])),
        "reg_lambda": float(rng.choice([1.0, 5.0, 10.0])),
        "scale_pos_weight": float(rng.choice([1.0, imbalance**0.5, imbalance])),
    }


def fit_xgboost(periods: Periods, features: list[str], settings: dict) -> tuple[Pipeline, float]:
    """Fit on train, stop early on tune. Returns the model and its tune PR-AUC."""
    encoder = tree_encoder(features)
    x_train = encoder.fit_transform(periods.train[features])
    x_tune = encoder.transform(periods.tune[features])
    model = XGBClassifier(
        **settings,
        n_estimators=MAX_TREES,
        early_stopping_rounds=STOP_AFTER,
        eval_metric="aucpr",
        tree_method="hist",
        random_state=SEED,
        n_jobs=THREADS,
    )
    model.fit(x_train, periods.train[LABEL], eval_set=[(x_tune, periods.tune[LABEL])], verbose=False)
    score = pr_auc(periods.tune[LABEL], model.predict_proba(x_tune)[:, 1])
    return Pipeline([("encode", encoder), ("model", model)]), score


def tune(periods: Periods, trials: int) -> tuple[Pipeline, dict, list[dict]]:
    """Try random settings, then try dropping the weak features from the best."""
    rng = np.random.default_rng(SEED)
    fraud = periods.train[LABEL].sum()
    imbalance = float((len(periods.train) - fraud) / fraud)
    log, best, best_score = [], None, -1.0

    def attempt(name: str, features: list[str], settings: dict) -> None:
        nonlocal best, best_score
        started = time.perf_counter()
        model, score = fit_xgboost(periods, features, settings)
        entry = {
            "name": name,
            "settings": settings,
            "features": features,
            "trees": model["model"].best_iteration + 1,
            "tune_pr_auc": score,
            "seconds": round(time.perf_counter() - started, 1),
        }
        log.append(entry)
        print(f"{name:<28} {score:.4f}  {entry['trees']} trees  {entry['seconds']} s", flush=True)
        if score > best_score:
            best, best_score = (model, entry), score

    for i in range(trials):
        attempt(f"trial {i}", FEATURES, random_settings(rng, imbalance))
    settings = best[1]["settings"]
    for dropped in OPTIONAL_FEATURES:
        kept = [f for f in FEATURES if f not in dropped]
        attempt("without " + ", ".join(dropped), kept, settings)
    return *best, log


def finish(model, periods: Periods) -> tuple[CalibratedModel, dict]:
    """Choose the correction and threshold on `select`, then measure there."""
    df = periods.select
    raw = model.predict_proba(df)[:, 1]
    calibrator, calibration = choose_calibrator(df[LABEL], raw)
    scores = calibrator.apply(raw)
    threshold = best_threshold(df[LABEL], df["amt"], scores, REVIEW_COST)
    calibration["reliability_before"] = reliability_table(df[LABEL], raw).to_dict("index")
    calibration["reliability_after"] = reliability_table(df[LABEL], scores).to_dict("index")
    return CalibratedModel(model, calibrator, threshold), {
        "threshold": threshold,
        "metrics": measure_slices(df, scores, threshold),
        "calibration": calibration,
        "review_cost_sensitivity": cost_sensitivity(df, scores),
    }


def register(model: CalibratedModel, best: dict, log: list, results: dict, periods: Periods, tracking: str):
    """Log every trial and the chosen model, then mark it as the current one."""
    registry = Registry(tracking)
    mlflow.set_experiment(EXPERIMENT)
    with mlflow.start_run(run_name="phase3"):
        for entry in log:
            with mlflow.start_run(run_name=entry["name"], nested=True):
                mlflow.log_params(entry["settings"] | {"features": ",".join(entry["features"])})
                mlflow.log_metrics({"tune_pr_auc": entry["tune_pr_auc"], "trees": entry["trees"]})
        mlflow.log_params(best["settings"] | {"threshold": model.threshold, "review_cost": REVIEW_COST})
        for name, result in results.items():
            for part, m in result["metrics"].items():
                mlflow.log_metrics(
                    {
                        f"{name}.{part}.pr_auc": m["pr_auc"],
                        f"{name}.{part}.cost": m["at_threshold"]["cost"],
                    }
                )
        version = registry.add(model, int(periods.select[TIME].max()))
    validation = pd.concat([periods.tune, periods.select], ignore_index=True)
    registry.save_reference(
        version, reference_for(model, f"{MODEL_NAME}/{version}", periods.train, validation)
    )
    registry.promote(version)

    # What we registered must score exactly like what we measured.
    sample = periods.select.head(1000)
    loaded = registry.champion().model
    np.testing.assert_array_equal(loaded.score_rows(sample), model.score_rows(sample))
    return version


def run(
    table: Path = TABLE,
    trials: int = TRIALS,
    tracking: str = TRACKING,
    models_path: Path = MODELS_PATH,
    report_path: Path = REPORT_PATH,
) -> dict:
    started = time.perf_counter()
    periods = load_periods(table)
    xgb, best, log = tune(periods, trials)

    fitted = {
        "baseline": phase1_baseline().fit(periods.train, periods.train[LABEL]),
        "logistic_history": history_logistic().fit(periods.train, periods.train[LABEL]),
        "xgboost": xgb,
    }
    finished = {name: finish(model, periods) for name, model in fitted.items()}
    models = {name: model for name, (model, _) in finished.items()}
    results = {name: result for name, (_, result) in finished.items()}
    version = register(models["xgboost"], best, log, results, periods, tracking)

    report = {
        "data": "Kaggle kartik2112/fraud-detection (simulated)",
        "measured_on": "select: the later half of validation. Thresholds were chosen "
        "on the same rows, so costs here are slightly optimistic.",
        "rows": {name: len(part) for name, part in periods._asdict().items()},
        "review_cost": REVIEW_COST,
        "results": results,
        "best_trial": best,
        "all_trials": log,
        "registered": {"name": MODEL_NAME, "version": version, "alias": CHAMPION},
        "environment": {
            "cpu": platform.processor(),
            "threads": THREADS,
            "seed": SEED,
            "python": platform.python_version(),
            "xgboost": xgboost.__version__,
            "total_seconds": round(time.perf_counter() - started, 1),
        },
    }
    for path in (models_path, report_path):
        path.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(models, models_path)
    report_path.write_text(json.dumps(report, indent=2) + "\n")
    return report


def main() -> None:
    report = run()
    print(f"\n{'model':<18}{'cards':<20}{'PR-AUC':>8}{'recall@0.1%':>13}{'flagged':>9}{'recall':>8}{'prec.':>7}{'cost':>10}")
    for name, result in report["results"].items():
        for part, m in result["metrics"].items():
            t = m["at_threshold"]
            print(
                f"{name:<18}{part:<20}{m['pr_auc']:>8.4f}{m['at_max_fpr']['0.001']['recall']:>13.3f}"
                f"{t['flagged']:>9}{t['recall']:>8.3f}{t['precision'] or 0:>7.3f}{t['cost']:>10.0f}"
            )
    print("Total seconds:", report["environment"]["total_seconds"])


if __name__ == "__main__":
    main()
