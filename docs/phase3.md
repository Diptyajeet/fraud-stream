# Phase 3: model

The data is **simulated**. These scores are far better than real fraud detection
would achieve, for the reasons below.

    python -m training.train_xgboost   # tune, compare, register (about 8 minutes)
    python -m training.final_test      # test set, runs once

## How the data is used
| Period | Rows | Used for |
|---|---|---|
| Train | 1,037,340 | Fitting models and encoders |
| Tune (validation, first half) | 123,639 | Early stopping and choosing settings |
| Select (validation, second half) | 135,696 | Calibration, threshold, comparison |
| Test | 555,719 | One final measurement |

Training filters test rows out while reading the file, and a test confirms that
corrupting them changes nothing.

## Final result: test set, scored once
| Model | PR-AUC | Recall at 0.1% FPR | Flagged | Recall | Precision | Cost |
|---|---|---|---|---|---|---|
| Phase 1 baseline | 0.362 | 36.5% | 13,837 | 68.6% | 10.6% | 150,493 |
| Logistic, Phase 2 features | 0.684 | 62.6% | 12,357 | 85.5% | 14.8% | 128,306 |
| **XGBoost** | **0.958** | **94.0%** | 3,717 | 97.2% | 56.1% | **32,133** |

The last four columns are at each model's own threshold. Flagging nothing would
cost 1,133,325. On validation (select), XGBoost scored 0.978.

**Without new cards** (always fraud in this simulator), XGBoost scores 0.953, so
that quirk explains little of the result.

## Decisions
- **Settings:** 20 random trials with a fixed seed. The best uses depth 6, learning
  rate 0.05 and 398 trees. That is close to the 400-tree limit, so more trees might
  help slightly.
- **No class weight.** The best trial used none.
- **Distance dropped.** It won by a negligible margin (0.9729 with and without), and
  a simpler model is easier to explain. Weekday stayed.
- **No calibration correction.** Scores already match real fraud rates closely, and
  Platt scaling made log loss slightly worse on later rows.
- **Threshold 0.0252**, chosen for the lowest cost. It is low because a missed fraud
  costs far more than a review.

## Cost assumption
A missed fraud costs its full amount, and each flag costs a review of **5, which is
assumed, not measured**. Flagged fraud is assumed to be stopped. XGBoost on select:

| Review cost | Threshold | Flagged | Recall | Cost |
|---|---|---|---|---|
| 2 | 0.0111 | 1,618 | 98.8% | 4,271 |
| **5** | **0.0252** | **1,309** | **98.3%** | **8,366** |
| 10 | 0.0252 | 1,309 | 98.3% | 14,911 |
| 20 | 0.0309 | 1,243 | 98.1% | 27,572 |

## Is 0.978 too good? Leakage checks before using the test set
These were one-off runs on select, with the chosen settings.

| Check | Result |
|---|---|
| Training labels shuffled | 0.009, about chance |
| Phase 1 features only | 0.854 |
| Without the two amount features | 0.800 |
| Future deleted, features rebuilt for 80 real cards | Identical on 98,455 rows |
| Recall on the first fraud in a burst (91) | 95.6% |
| Recall on later frauds (804) | 98.6% |

No leakage was found. The likely reason is the simulator: it draws fraud amounts
from narrow ranges per category. In training, 90% of `grocery_pos` fraud is between
273 and 357, while the genuine median is 105. Trees learn such ranges easily;
logistic regression cannot.

## Limitations
- Real fraudsters adapt and hide among normal amounts. Expect much lower scores.
- History includes earlier frauds that a live system might already have blocked.
- One threshold is used for every amount. Comparing probability x amount with the
  review cost could be cheaper, but would need validating on new data.
- The test set is now used. Changes to this model cannot be judged on it fairly.
- The model is saved with cloudpickle, which can run code when loaded. Only load
  model files you created.
