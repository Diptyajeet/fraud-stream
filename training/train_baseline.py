"""Train the logistic regression baseline and save its validation results.

    python -m training.train_baseline

The test set is loaded to check the split, but it is never scored here.
"""

import json
import os
import platform
import time
from pathlib import Path

import joblib
import pandas as pd
import sklearn
from sklearn.compose import ColumnTransformer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from features.basic import CATEGORICAL, NUMERIC, basic_features
from training.load import ID, LABEL, TIME, load_transactions
from training.metrics import pr_auc, recall_at_fpr
from training.split import Split, time_split

VAL_FRACTION = 0.2
MAX_FPRS = [0.001, 0.01]
RAW = Path("data/raw")
MODEL_PATH = Path("models/baseline.joblib")
REPORT_PATH = Path("reports/baseline_metrics.json")


def build_model() -> Pipeline:
    # Hour is one-hot encoded because fraud peaks late at night, and a single
    # "hour" weight could only describe a steady rise or fall through the day.
    encode = ColumnTransformer(
        [
            ("scale", StandardScaler(), NUMERIC),
            ("one_hot", OneHotEncoder(handle_unknown="ignore"), CATEGORICAL),
        ]
    )
    return Pipeline([("encode", encode), ("model", LogisticRegression(max_iter=1000))])


def evaluate(model: Pipeline, df: pd.DataFrame) -> dict:
    scores = model.predict_proba(basic_features(df))[:, 1]
    return {
        "pr_auc": pr_auc(df[LABEL], scores),
        "random_pr_auc": float(df[LABEL].mean()),
        "at_max_fpr": {str(f): recall_at_fpr(df[LABEL], scores, f) for f in MAX_FPRS},
    }


def fit_and_evaluate(split: Split) -> tuple[Pipeline, dict]:
    """Fit on train only, then measure on train and validation."""
    model = build_model()
    model.fit(basic_features(split.train), split.train[LABEL])
    return model, {
        "train": evaluate(model, split.train),
        "validation": evaluate(model, split.val),
    }


def describe(df: pd.DataFrame) -> dict:
    when = pd.to_datetime(df[TIME], unit="s")
    return {
        "rows": len(df),
        "fraud": int(df[LABEL].sum()),
        "start": str(when.min()),
        "end": str(when.max()),
    }


def main() -> None:
    split = time_split(
        load_transactions(RAW / "fraudTrain.csv"),
        load_transactions(RAW / "fraudTest.csv"),
        TIME,
        ID,
        VAL_FRACTION,
    )
    started = time.perf_counter()
    model, metrics = fit_and_evaluate(split)
    seconds = time.perf_counter() - started

    report = {
        "data": "Kaggle kartik2112/fraud-detection (simulated)",
        "metrics": metrics,
        "test_set": "not scored",
        "split": {name: describe(part) for name, part in split._asdict().items()},
        "settings": {
            "val_fraction": VAL_FRACTION,
            "features": NUMERIC + CATEGORICAL,
            "model": "LogisticRegression(max_iter=1000), no class weights",
            "iterations": int(model["model"].n_iter_[0]),
        },
        "environment": {
            "cpu": platform.processor(),
            "logical_cpus": os.cpu_count(),
            "os": platform.platform(),
            "python": platform.python_version(),
            "scikit_learn": sklearn.__version__,
            "fit_and_evaluate_seconds": round(seconds, 1),
        },
    }
    MODEL_PATH.parent.mkdir(exist_ok=True)
    REPORT_PATH.parent.mkdir(exist_ok=True)
    joblib.dump(model, MODEL_PATH)
    REPORT_PATH.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
