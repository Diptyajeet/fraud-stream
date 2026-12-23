"""Score the frozen Phase 3 models on the test set. Runs once.

    python -m training.final_test

Refuses to run if a result exists: choosing a model after seeing test results
would turn the test set into another validation set.
"""

import hashlib
import json
from pathlib import Path

import joblib

from training.dataset import TABLE, load_test
from training.evaluate import measure_slices
from training.train_xgboost import MODELS_PATH

REPORT_PATH = Path("reports/phase3_test.json")


def run(table: Path = TABLE, models_path: Path = MODELS_PATH, report_path: Path = REPORT_PATH) -> dict:
    if report_path.exists():
        raise SystemExit(f"{report_path} exists: the test set has already been used.")
    models = joblib.load(models_path)
    test = load_test(table)
    report = {
        "data": "Kaggle kartik2112/fraud-detection (simulated), test period",
        "models_sha256": hashlib.sha256(models_path.read_bytes()).hexdigest(),
        "results": {
            name: {
                "threshold": model.threshold,
                "metrics": measure_slices(test, model.score_rows(test), model.threshold),
            }
            for name, model in models.items()
        },
    }
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, indent=2) + "\n")
    return report


if __name__ == "__main__":
    print(json.dumps(run(), indent=2))
