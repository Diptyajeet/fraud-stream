"""What mistakes cost, and the threshold that costs least.

Assumptions, not measurements: a missed fraud loses the full amount, every
flagged transaction costs one review, and a flagged fraud is always stopped.
"""

import numpy as np

REVIEW_COST = 5.0
OTHER_REVIEW_COSTS = [2.0, 10.0, 20.0]


def total_cost(y_true, amounts, flagged, review_cost: float = REVIEW_COST) -> float:
    fraud = np.asarray(y_true) == 1
    flagged = np.asarray(flagged, dtype=bool)
    missed = np.asarray(amounts, dtype=float)[fraud & ~flagged].sum()
    return float(missed + review_cost * flagged.sum())


def best_threshold(y_true, amounts, scores, review_cost: float = REVIEW_COST) -> float:
    """Flag when score >= threshold. Infinity means "flag nothing".

    Every distinct score is tried. On equal cost the higher threshold wins,
    because it bothers fewer customers.
    """
    scores = np.asarray(scores, dtype=float)
    order = np.argsort(-scores, kind="stable")
    ranked = scores[order]
    fraud_amounts = np.where(np.asarray(y_true) == 1, amounts, 0.0)[order]

    # cost[k] is the cost of flagging the k highest scores.
    saved = np.concatenate([[0.0], np.cumsum(fraud_amounts)])
    cost = fraud_amounts.sum() - saved + review_cost * np.arange(len(scores) + 1)
    # A threshold cannot separate equal scores, so only cut where the score changes.
    allowed = np.concatenate([[True], ranked[:-1] != ranked[1:], [True]])
    best = int(np.argmin(np.where(allowed, cost, np.inf)))
    return float("inf") if best == 0 else float(ranked[best - 1])
