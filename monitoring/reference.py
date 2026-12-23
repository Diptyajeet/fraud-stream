"""Save what normal looks like: training histograms, and a limit for each feature.

    python -m monitoring.reference

Limits come from validation weeks only. Labels are never used. The reference is stored
with the model in MLflow, and a readable copy is saved in reports/.
"""

import json
from pathlib import Path

import numpy as np
import pandas as pd

from monitoring.psi import histogram, make_bins, psi
from training.dataset import TABLE, load_periods
from training.load import LABEL, TIME
from training.registry import Registry

PATH = Path("reports/drift_reference.json")
WEEK = 7 * 24 * 3600
WARM_UP = 60 * 24 * 3600  # card histories are still filling up at the start of the data
# Just above random noise in the smallest window allowed (about 0.04 for 1,000 rows).
# The common rule of thumb, 0.2, missed a 6-hour clock error: see docs/phase6.md.
MIN_LIMIT = 0.05
MARGIN = 1.5  # room above the most a normal week moved


def weeks(df: pd.DataFrame, start: int | None = None) -> dict[int, pd.DataFrame]:
    """Complete 7-day blocks by start time. A part week would look like drift."""
    start = int(df[TIME].min()) if start is None else start
    number = (df[TIME] - start) // WEEK
    complete = (df[TIME].max() + 1 - start) // WEEK
    return {
        start + int(n) * WEEK: rows for n, rows in df.groupby(number) if 0 <= n < complete
    }


def build_reference(train, validation, features: list[str], threshold: float, version: str) -> dict:
    """`features` includes "score", which both tables must already contain."""
    normal_weeks = list(weeks(validation).values())
    entries = {}
    for name in features:
        bins = make_bins(name, train[name])
        counts = histogram(train[name], bins)
        highest = max(psi(counts, histogram(week[name], bins)) for week in normal_weeks)
        entries[name] = {
            "bins": bins,
            "counts": counts.tolist(),
            "highest_normal": round(highest, 4),
            "limit": round(max(MIN_LIMIT, MARGIN * highest), 4),
        }
    rates = [float((week["score"] >= threshold).mean()) for week in normal_weeks]
    return {
        "model_version": version,
        "validation_weeks": len(normal_weeks),
        "features": entries,
        # Outside these, the share of flagged transactions counts as unusual.
        "alert_rate": {"low": min(rates) / MARGIN, "high": max(rates) * MARGIN},
    }


def reference_for(model, version: str, train: pd.DataFrame, validation: pd.DataFrame) -> dict:
    """The reference for one model, from the periods it was built on."""
    train = train[train[TIME] >= train[TIME].min() + WARM_UP]
    used = list(model.model["encode"].feature_names_in_)
    train, validation = (
        df[[*used, TIME]].assign(score=model.score_rows(df.drop(columns=LABEL)))
        for df in (train, validation)
    )
    return build_reference(train, validation, [*used, "score"], model.threshold, version)


def main() -> None:
    registry = Registry()
    champion = registry.champion()
    if champion.number != "1":
        raise SystemExit("retraining saves its own reference; this rebuilds only the first model's")
    periods = load_periods(TABLE)
    validation = pd.concat([periods.tune, periods.select], ignore_index=True)
    reference = reference_for(champion.model, champion.version, periods.train, validation)
    registry.save_reference(champion.number, reference)
    PATH.write_text(json.dumps(reference, indent=2) + "\n")
    print(f"{champion.version}, {reference['validation_weeks']} validation weeks -> {PATH}")
    for name, entry in reference["features"].items():
        print(f"  {name:<20} highest normal {entry['highest_normal']:.3f}  limit {entry['limit']:.3f}")
    print("  alert rate", {k: round(v, 4) for k, v in reference["alert_rate"].items()})


if __name__ == "__main__":
    main()
