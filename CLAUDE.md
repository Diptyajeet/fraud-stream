# fraud-stream: real-time fraud detection pipeline

## Goal
Score card transactions as they arrive, explain each flagged one, and detect
when the data drifts. This is a portfolio project: I must be able to explain
every line.

## Stack
Python 3.11+, pandas, scikit-learn, XGBoost, SHAP, MLflow, Kafka (KRaft mode),
Redis, PostgreSQL, FastAPI, Streamlit, Prometheus, Grafana, Docker Compose,
pytest

Everything must run on a laptop CPU. No GPU and no paid cloud services.

## Dataset
Kaggle `kartik2112/fraud-detection` (`fraudTrain.csv`, `fraudTest.csv`).
I will download it myself and put it in `data/raw/`.

- It is simulated data. Say so in the README and never present it as real.
- Inspect the real columns and class balance before designing anything.
- Do not commit the data. Do not use names, street addresses or raw card numbers
  as model features. Use the card number only as a grouping key, and hash it
  before it enters Kafka, Redis, PostgreSQL or logs.

## Hard rules
- Split by time, never randomly: train, then validation, then test.
- Features may use only information available before the transaction being
  scored. Include a test that fails if future data leaks in.
- Training and serving must share the same feature code.
- Fit encoders on training data only. Choose thresholds and tune on validation.
  Use the test set once, for the final result.
- Do not report accuracy as a headline metric. Use PR-AUC, precision, recall at
  a fixed false positive rate, and cost.
- Never invent or estimate results. Report only measured numbers, with hardware
  and settings.
- Do not weaken or skip a test to make it pass.
- Keep secrets in `.env`, and commit only `.env.example`.

## Architecture
```text
CSV replay -> Kafka: transactions -> scoring service -> Kafka: scored
                                       |       |            |
                                     Redis   model      PostgreSQL
                                  (card state)              |
                                                 dashboard + drift monitor
```

## Structure
```text
features/    shared feature code for training and serving
training/    data split, training, evaluation, MLflow logging
streaming/   producer, scoring consumer, database writer
api/         FastAPI: score one transaction, health, metrics
monitoring/  drift checks, Prometheus and Grafana config
dashboard/   Streamlit alert review app
benchmarks/  load tests and results
tests/
docs/        one short design note per phase
```

## Phases

### 1. Data and baseline
Explore the data, create the time-based split, and train a logistic regression
baseline.

**Done when:** the split is tested and baseline PR-AUC is saved.

### 2. Features
Build amount, time, distance and per-card history features: transaction count
and spend over the last 1 hour, 24 hours and 7 days, time since the last
transaction, and amount compared with the card's past average.

**Done when:** leakage tests pass and a hand-computed example matches.

### 3. Model
Train XGBoost, handle class imbalance, tune on validation, check probability
calibration, and choose a threshold using a documented cost assumption. Log runs
and register the model in MLflow.

**Done when:** it is compared with the baseline on the same split.

### 4. Streaming
Replay transactions into Kafka in time order, keyed by hashed card. Keep card
state in Redis, score each event, and write results to PostgreSQL.

Handle duplicates, bad messages (dead-letter topic), and consumer restarts.
Kafka may deliver a message twice, so a repeat must not change card state or
create a second result.

**Done when:** streaming features match offline features on a sample, and
restarting the consumer mid-run loses and duplicates nothing.

### 5. Explanations and dashboard
Compute SHAP values for flagged transactions only and store the top reasons.
The dashboard lists alerts, shows reasons in plain words, and lets a reviewer
mark each one as fraud or not fraud.

**Done when:** a flagged transaction shows its reasons and saves a review.

### 6. Monitoring and drift
Track throughput, latency, consumer lag, alert rate, and feature and score drift
using PSI. Add a script that injects artificial drift. Treat true labels as
arriving late, so drift checks must not depend on them.

**Done when:** injected drift raises an alert and normal data mostly does not.

### 7. Retraining and benchmarks
Add a retraining command that promotes a new model only if it beats the current
one on a recent labelled window, with rollback. Load test at several rates and
report p50, p95 and p99 end-to-end latency and maximum sustained throughput.

**Done when:** raw results and plots can be reproduced with one command.

### 8. Polish
One-command startup with Docker Compose, CI for tests, and a README with the
architecture, results, limitations and a short demo.

**Done when:** a new user can run it by following only the README.

## Workflow
- Work on ONE phase at a time, then stop and wait for my approval.
- Before coding: explain the concept simply and show a short plan.
- After coding: run the tests, show the real output, write the design note, and
  ask me 3 interview-style questions about the phase.
- If a result looks too good, look for leakage before celebrating.
- Suggest a commit message at the end of each phase.
