"""Measure one model's scores the same way everywhere."""

import numpy as np
import pandas as pd
from sklearn.metrics import brier_score_loss

from training.cost import OTHER_REVIEW_COSTS, REVIEW_COST, best_threshold, total_cost
from training.load import LABEL
from training.metrics import pr_auc, recall_at_fpr

MAX_FPRS = [0.001, 0.01]


def measure(df: pd.DataFrame, scores, threshold: float) -> dict:
    y, amounts = df[LABEL].to_numpy(), df["amt"].to_numpy()
    flagged = np.asarray(scores) >= threshold
    caught = int((flagged & (y == 1)).sum())
    return {
        "rows": len(df),
        "fraud": int(y.sum()),
        "pr_auc": pr_auc(y, scores),
        "brier": float(brier_score_loss(y, scores)),
        "at_max_fpr": {str(f): recall_at_fpr(y, scores, f) for f in MAX_FPRS},
        "at_threshold": {
            "flagged": int(flagged.sum()),
            "recall": caught / int(y.sum()),
            "precision": caught / int(flagged.sum()) if flagged.any() else None,
            "cost": total_cost(y, amounts, flagged),
            "cost_if_nothing_flagged": total_cost(y, amounts, np.zeros(len(y))),
        },
    }


def measure_slices(df: pd.DataFrame, scores, threshold: float) -> dict:
    """All rows, then without new cards, which in this simulator are always fraud."""
    old = ~df["new_card"].to_numpy()
    return {
        "all": measure(df, scores, threshold),
        "without_new_cards": measure(df[old], np.asarray(scores)[old], threshold),
    }


def cost_sensitivity(df: pd.DataFrame, scores) -> dict:
    """How the best threshold moves if the assumed review cost is wrong."""
    y, amounts, out = df[LABEL].to_numpy(), df["amt"].to_numpy(), {}
    for review in sorted([REVIEW_COST, *OTHER_REVIEW_COSTS]):
        threshold = best_threshold(y, amounts, scores, review)
        flagged = np.asarray(scores) >= threshold
        out[str(review)] = {
            "threshold": threshold if np.isfinite(threshold) else None,
            "flagged": int(flagged.sum()),
            "recall": float(flagged[y == 1].mean()),
            "cost": total_cost(y, amounts, flagged, review),
        }
    return out
