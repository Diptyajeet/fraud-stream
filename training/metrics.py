"""Metrics for rare-event classification. Accuracy is deliberately absent."""

from sklearn.metrics import average_precision_score, roc_curve


def pr_auc(y_true, scores, weights=None) -> float:
    """Average precision. Random scores give roughly the fraud rate."""
    return float(average_precision_score(y_true, scores, sample_weight=weights))


def recall_at_fpr(y_true, scores, max_fpr: float) -> dict:
    """Best recall whose false positive rate does not exceed `max_fpr`.

    A transaction is flagged when score >= threshold. If no threshold is strict
    enough, nothing is flagged: recall is 0, threshold and precision are None.
    """
    y_true = [int(y) for y in y_true]
    positives = sum(y_true)
    negatives = len(y_true) - positives
    if positives == 0 or negatives == 0:
        raise ValueError("need both fraud and genuine transactions")

    fpr, tpr, thresholds = roc_curve(y_true, scores, drop_intermediate=False)
    # fpr never decreases, so the last allowed point has the highest recall.
    best = int((fpr <= max_fpr).sum()) - 1
    if best <= 0:  # point 0 means "flag nothing"
        return {"recall": 0.0, "fpr": 0.0, "precision": None, "threshold": None}

    caught = tpr[best] * positives
    false_alarms = fpr[best] * negatives
    return {
        "recall": float(tpr[best]),
        "fpr": float(fpr[best]),
        "precision": float(caught / (caught + false_alarms)),
        "threshold": float(thresholds[best]),
    }
