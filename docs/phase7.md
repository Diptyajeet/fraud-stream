# Phase 7: retraining and benchmarks

The data is **simulated**.

    python -m training.retrain --as-of 2013-11-01   # promotes only a better model
    python -m training.rollback                     # brings back the previous model
    python -m benchmarks.run                        # all results and plots, about 12 minutes

Restart the scorer and the drift monitor after a promotion or a rollback.

## Retraining
The command acts as if `--as-of` were today. Labels from the latest 30 days are
never read, because they would not have arrived yet.

| Period, as of 1 November 2013 | Transactions | Used for |
|---|---|---|
| To 9 July | 1,350,721 | Training |
| 10 July to 6 August | 79,438 | Early stopping |
| 7 August to 3 September | 78,286 | Threshold |
| 4 September to 1 October | 64,115 | Comparing the two models |

A new model is promoted only if both are true:

1. It has the higher PR-AUC in at least 95% of 500 random re-samples of cards.
   Whole cards are re-sampled because one card's transactions are related.
2. It costs no more than the current model, each at its own threshold.

The command refuses to compare if the current model has seen labels from the
comparison period. Settings come from Phase 3; there is no new search.

### Result: not promoted

| Comparison period | PR-AUC | Recall | Precision | Cost |
|---|---|---|---|---|
| Current model | 0.962 | 97.2% | 59.9% | 5,707 |
| New model | 0.966 | 97.2% | 55.9% | 5,987 |

The new model won 91.6% of re-samples, below 95%, and cost more. Both rules said no.

These rows come from the Phase 3 test period. The comparison simulates time moving
on; it is **not a second test result**.

### Rollback
MLflow aliases mark the model in use (`champion`) and the one before it
(`previous`). The drift reference is stored with each model, so both switch together.
Rollback goes one step back only.

## Load test
Each time runs from the producer sending a transaction to PostgreSQL saving it.
Every rate ran for 30 seconds, three times, with one scorer and one writer.

Laptop: Intel Core Ultra 5 125H, 15.7 GB RAM, plugged in, Windows 11, Python 3.14.6,
with Kafka, Redis and PostgreSQL in Docker on the same machine. Only 1.0 GB of RAM
was free at the start.

| Sent per second | p50 | p95 | p99 | Scorer CPU cores | Kept up |
|---|---|---|---|---|---|
| 100 | 235 ms | 418 ms | 522 ms | 0.14 | 3 of 3 |
| 500 | 277 ms | 450 ms | 551 ms | 0.28 | 3 of 3 |
| 1,000 | 350 ms | 528 ms | 614 ms | 0.42 | 3 of 3 |
| 1,500 | 347 ms | 501 ms | 571 ms | 0.57 | 3 of 3 |
| **2,000** | 328 ms | 495 ms | 576 ms | 0.81 | **3 of 3** |
| 3,000 | 5.8 s | 12.1 s | 12.6 s | 0.90 | 1 of 3 |

Values are the median of the three repeats. **The highest rate that kept up every
time was 2,000 per second.** The real limit is between 2,000 and 3,000; no rate in
between was tested.

"Kept up" means the number waiting grew by less than 2% of the sending rate after
the first 10 seconds. This was fixed before the first full run.

At 3,000 the scorer uses about 0.9 of a core. It is one Python process, so it is the
likely limit. The writer uses about a quarter of a core or less.

### One problem found and fixed
In the first full run the scorer used about **9 CPU cores even at 100 per second**.
XGBoost's extra threads were waiting in a busy loop. Limiting it to one thread cut
that to 0.14 cores. The maximum rate stayed at 2,000 and latency hardly changed.
The first run is kept in `benchmarks/results/before-one-thread/`.

## Limitations
- **2,000 per second cannot run for long with these settings.** Redis remembers every
  finished transaction for 7 days, at 721 bytes each. By calculation, its 512 MB would
  fill after roughly 700,000 transactions, about 6 minutes at that rate. The load test
  deletes them between runs. The dataset itself has only about 20,000 a week.
  A real system would need more memory or a shorter time.
- Everything shares one laptop, including the sender, so results vary with other load.
- 30 seconds shows whether the queue grows, not how the system behaves over hours.
- Reviewer verdicts are not used for training. They cover flagged transactions only.
- One retraining date was run, so this does not show how often retraining helps.
