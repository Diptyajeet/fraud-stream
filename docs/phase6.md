# Phase 6: monitoring and drift

The data is **simulated**.

    $env:METRICS_FROM = "host"                         # watch programs outside Docker
    docker compose up -d --wait prometheus grafana
    python -m monitoring.drift                         # plus the scorer and writer

Grafana: http://127.0.0.1:3000. Prometheus alerts: http://127.0.0.1:9090/alerts.
`python -m monitoring.drift --once` checks once and prints the result.

## How drift is found
The monitor compares the latest 7 days in PostgreSQL with the training period, using
PSI for each model feature and for the score. It never reads labels or reviews.

- **Seven days**, because shorter windows look like weekday drift.
- **At least 1,000 transactions**, because smaller samples give a noisy PSI.
- **Each feature has its own limit**: 1.5 times the most it moved in 15 normal
  validation weeks, and at least 0.05.

After a new model is promoted, run `python -m monitoring.reference` again.

## Results
Measured on the weeks after validation (`reports/drift_evaluation.json`):

| Weeks | Drift alarms |
|---|---|
| Normal, 22 June to 29 November | 0 of 23 |
| December | 4 of 4 |
| Amounts up 50% | 6 of 6, lowest PSI 0.22 |
| 30% of transactions miscoded as travel | 6 of 6, lowest PSI 0.75 |
| Clock 6 hours late | 6 of 6, lowest PSI 0.09 |

December alarms are correct: transactions double, so activity features really move.
The model still needs a person to decide whether that matters.

## The first limits missed a fault
I first used the common rule of thumb, 0.2, as the minimum. It gave no false alarms
but missed the clock fault in all 6 weeks. In normal validation weeks `hour` never
moved more than 0.002, so 0.09 is a very large change for that feature. The minimum
is now 0.05, just above random noise in the smallest window.

This means the clock result is **not fully independent**: the rule was changed after
seeing it fail on these weeks. The new limits still raised no false alarms.

## Metrics and alerts
Each service publishes throughput, latency, waiting messages and outcomes on its own
port (scorer 8100, writer 8101, drift 8102, API 8001). A repeated message is counted
separately, not as a new transaction.

| Alert | Fires when |
|---|---|
| `Drift` | A feature's PSI is above its limit |
| `UnusualAlertRate` | The flagged share is outside its normal range |
| `ServiceDown` | The scorer, writer or drift monitor is silent for 30 s |
| `FallingBehind` | More than 1,000 messages wait for 2 minutes |
| `MessagesRejected` | More than 1% of messages are rejected |

Checked live through real services: a normal week raised no alert, the clock fault
raised `Drift` for `hour`, and stopping the scorer raised `ServiceDown` after 32 s.
`FallingBehind`, `UnusualAlertRate` and `MessagesRejected` were checked for valid
syntax and metric names, but were not made to fire live.

## Limitations
- Small shifts are missed. When planning, a 10% rise in amounts gave a PSI of only 0.02.
- PSI looks at one feature at a time, so it misses changes in how features combine.
- It cannot see fraudsters changing tactics while the data looks the same. That needs
  labels, which arrive late.
- A 7-day window reacts slowly: a fault must affect enough of the week to show.
- Alerts appear on screen only. Nothing sends a message.
- Latency here covers each service separately. End-to-end latency is Phase 7.
