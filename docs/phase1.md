# Phase 1: data, time split and baseline

The data is **simulated** (Kaggle `kartik2112/fraud-detection`). Results say
nothing certain about real card fraud.

## Data
- 1,852,394 transactions: 1,296,675 in `fraudTrain.csv`, 555,719 in `fraudTest.csv`.
- No missing values, duplicate rows or shared transaction ids.
- Fraud rate: 0.58% in the training file, 0.39% in the test file. A lower rate
  lowers PR-AUC even for an equally good model, so validation and test PR-AUC
  are not directly comparable.
- Full tables: `reports/data_summary.md`.

## Decision: use `unix_time`, not the date column
`trans_date_trans_time` equals `unix_time` plus seven calendar years, which goes
wrong at leap days. 28 February 2019 holds two days merged together, 29 February
2020 is empty, and weekdays shift by one for part of the data. The date column
would misorder transactions and corrupt "last 24 hours" features in Phase 2.
`unix_time` is ordered and has a stable weekly pattern, so everything uses it,
and dates read 2012-2013. `tests/test_real_data.py` checks this.

## Decision: split by time
| Part | Rows | Fraud | Period (`unix_time`, UTC) |
|---|---|---|---|
| Train | 1,037,340 | 5,968 | 2012-01-01 to 2013-03-06 |
| Validation | 259,335 | 1,538 | 2013-03-06 to 2013-06-21 |
| Test | 555,719 | 2,145 | 2013-06-21 to 2013-12-31 |

The cut is a timestamp, so tied transactions stay together. The test set has not
been scored.

## Decision: a deliberately simple model
Logistic regression on log amount, category, hour and weekday. The scaler and
category list are fitted on training data only. There are no class weights:
imbalance is handled in Phase 3. Personal fields are never loaded.

## Validation results
| Metric | Value |
|---|---|
| PR-AUC | 0.428 (random: 0.006) |
| Recall at 0.1% false positive rate | 37.1%, precision 68.9% |
| Recall at 1% false positive rate | 62.9%, precision 27.3% |

Training PR-AUC is 0.426, so there is no sign of overfitting. Hardware and
settings are in `reports/baseline_metrics.json`.

## Leakage check
One-off validation PR-AUC runs, with the same model and split:

| Features | PR-AUC |
|---|---|
| All, with training labels shuffled | 0.004 |
| Amount only | 0.190 |
| Hour only / category only / weekday only | 0.025 / 0.014 / 0.007 |
| Without amount / hour / category / weekday | 0.113 / 0.239 / 0.357 / 0.440 |

Shuffled labels fall to chance and no single feature explains the score. The
signal is plausible for this simulator: fraud amounts are much larger (median
396.50 against 47.28 in the training file) and fraud clusters between 22:00 and 04:00.

## Limitations
- The strong amount and hour patterns come from the simulator.
- Weekday slightly hurts validation PR-AUC. It stays as planned for now and
  should be reviewed in Phase 3.
- The model knows nothing about each card's history. That is Phase 2.
