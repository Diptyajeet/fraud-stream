import pytest

from training.metrics import pr_auc, recall_at_fpr

# Ranked by score: 0.80 fraud, 0.40 genuine, 0.35 fraud, 0.10 genuine
Y = [0, 0, 1, 1]
S = [0.10, 0.40, 0.35, 0.80]


def test_pr_auc_by_hand():
    # First fraud: precision 1/1. Second fraud: precision 2/3. Each adds recall 1/2.
    assert pr_auc(Y, S) == pytest.approx(0.5 * 1 + 0.5 * 2 / 3)


def test_constant_scores_give_the_fraud_rate():
    assert pr_auc([1] + [0] * 9, [0.5] * 10) == pytest.approx(0.1)


@pytest.mark.parametrize("max_fpr", [0.0, 0.4])
def test_strict_limit_catches_one_fraud(max_fpr):
    assert recall_at_fpr(Y, S, max_fpr) == pytest.approx(
        {"recall": 0.5, "fpr": 0.0, "precision": 1.0, "threshold": 0.80}
    )


def test_looser_limit_catches_both():
    assert recall_at_fpr(Y, S, 0.5) == pytest.approx(
        {"recall": 1.0, "fpr": 0.5, "precision": 2 / 3, "threshold": 0.35}
    )


def test_nothing_flagged_when_top_score_is_genuine():
    result = recall_at_fpr([0, 1], [0.9, 0.1], 0.0)
    assert result == {"recall": 0.0, "fpr": 0.0, "precision": None, "threshold": None}


def test_single_class_is_rejected():
    with pytest.raises(ValueError, match="both"):
        recall_at_fpr([0, 0], [0.1, 0.2], 0.01)
