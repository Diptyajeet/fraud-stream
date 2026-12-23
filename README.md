# fraud-stream

Scores card transactions as they arrive, explains each one it flags, and warns when
the data starts to look different from what the model learned.

> **This uses simulated data** (Kaggle
> [`kartik2112/fraud-detection`](https://www.kaggle.com/datasets/kartik2112/fraud-detection)).
> No real people, cards or payments are involved. The results show how the system
> works, not how well it would catch real fraud.

![Marking an alert as fraud in the dashboard](docs/images/review.gif)

## How it works

```mermaid
flowchart LR
    CSV[CSV replay] --> T[Kafka: transactions]
    T --> S[Scorer]
    S <--> R[(Redis: card history)]
    S --> K[Kafka: scored]
    S --> D[Kafka: bad messages]
    K --> W[Writer] --> P[(PostgreSQL)]
    P <--> B[Review dashboard]
    P --> M[Drift monitor]
    S & W & M -. metrics .-> G[Prometheus and Grafana]
```

- **Same features in training and live.** One class calculates card history for both,
  and a test checks that streamed scores equal offline scores exactly.
- **Safe to crash.** Kafka may deliver a message twice. Redis and PostgreSQL recognise
  repeats, so force-stopping a service loses and duplicates nothing.
- **Card numbers are hashed** with a secret key before they are used anywhere.

## Run it

You need [Docker Desktop](https://www.docker.com/products/docker-desktop/) (or Docker
with Compose) with at least 4 GB of memory, about 6 GB of free disk space, and a free
Kaggle account.

**1. Get the data.** Download the
[dataset](https://www.kaggle.com/datasets/kartik2112/fraud-detection), unzip it, and put
`fraudTrain.csv` and `fraudTest.csv` in a folder named `data/raw` inside this project.

**2. Create your secrets**, once, from the project folder. This writes random values to `.env`.

Windows (PowerShell):

```powershell
docker run --rm python:3.14-slim python -c "import secrets as s; print('CARD_HASH_KEY=' + s.token_hex(32)); print('POSTGRES_PASSWORD=' + s.token_hex(16))" | Set-Content -Encoding ascii .env
```

macOS or Linux:

```bash
docker run --rm python:3.14-slim python -c "import secrets as s; print('CARD_HASH_KEY=' + s.token_hex(32)); print('POSTGRES_PASSWORD=' + s.token_hex(16))" > .env
```

**3. Start everything:**

```
docker compose --profile monitoring up --build
```

The first start took about 7 minutes on the laptop below: 4.4 to build the image, then
2.2 to build the features, train the model and score a demo week. Later starts take
under a minute. When you see `Demo week sent`, open:

| Page | Address |
|---|---|
| Review alerts | http://127.0.0.1:8501 |
| Try one transaction | http://127.0.0.1:8001/docs |
| Monitoring | http://127.0.0.1:3000 |

To send more transactions, in a second terminal:

```
docker compose run --rm --no-deps setup python -m streaming.producer --start 2013-06-28 --limit 40000 --rate 250
```

Press Ctrl+C to stop. Your data is kept. `docker compose down -v` deletes **all** of
this project's stored data, including reviews.

### If something goes wrong

| Problem | What to do |
|---|---|
| `copy .env.example to .env and fill it in` | Do step 2 |
| `MISSING DATA` | Do step 1, and check the folder is `data/raw` |
| `password authentication failed` | `.env` changed after the first start. Restore it, or start again with `docker compose down -v` |
| `port is already allocated` | Close the program using that port |
| A service stops with code 137 | Docker ran out of memory: give it at least 4 GB, or leave out `--profile monitoring` |

## Results

### Model
Measured once on the last six months, which were never used to build or tune the model
(555,719 transactions, 2,145 of them fraud).

| Model | PR-AUC | Recall at 0.1% false positives | Recall | Precision | Cost |
|---|---|---|---|---|---|
| Logistic regression | 0.362 | 36.5% | 68.6% | 10.6% | 150,493 |
| Logistic regression with card history | 0.684 | 62.6% | 85.5% | 14.8% | 128,306 |
| **XGBoost with card history** | **0.958** | **94.0%** | **97.2%** | **56.1%** | **32,133** |

Recall, precision and cost are at each model's own threshold, chosen on validation
data. Cost assumes 5 per manual review plus the amount of each missed fraud.
[Full results](reports/phase3_test.json)

### Speed
From sending a transaction to saving its score in PostgreSQL. Median of three 30-second
runs per rate, one scorer.

| Sent per second | p50 | p95 | p99 | Kept up |
|---|---|---|---|---|
| 100 | 235 ms | 418 ms | 522 ms | 3 of 3 |
| 1,000 | 350 ms | 528 ms | 614 ms | 3 of 3 |
| **2,000** | 328 ms | 495 ms | 576 ms | **3 of 3** |
| 3,000 | 5,756 ms | 12,144 ms | 12,634 ms | 1 of 3 |

Laptop with an Intel Core Ultra 5 125H and 15.7 GB of RAM, Windows 11, Kafka, Redis and
PostgreSQL in Docker, Python services outside it.
[Full results](benchmarks/results/summary.json)

![Latency at each sending rate](docs/images/latency.png)

### Drift alarms
- Normal weeks: **0 of 23** raised an alarm.
- Weeks with an artificial fault: **18 of 18** did (higher amounts, miscoded categories,
  a clock 6 hours wrong).
- December also raised one every week, correctly: transactions double.

One limit was lowered after the first version missed the clock fault, so that result is
not fully independent. [Details](docs/phase6.md)

![Monitoring page during a replay](docs/images/monitoring.png)

## Limitations
- **The data is simulated**, so patterns are cleaner than real ones. For example, every
  early transaction on a new card is fraud. Without those cards PR-AUC is 0.953.
- **2,000 per second cannot run for long.** Redis remembers finished transactions for
  7 days and, by calculation, would fill in about 6 minutes at that rate.
- **Small drift is missed**, such as a 10% rise in amounts.
- **Drift is not proof of a worse model.** Measuring that needs labels, which arrive late.
- **No logins.** Every page is open to this computer only. Do not put it on a network.
- One Kafka server and one of each service: a design to learn from, not for production.

## Development

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
docker compose up -d --wait kafka redis postgres
.venv\Scripts\python -m pytest -rs
```

On macOS or Linux, use `.venv/bin/python`. Python 3.14 was used throughout.

Tests that need the Kaggle data are listed as skipped until you have built it:

| Command | What it does |
|---|---|
| `python -m features.build` | Build the feature table |
| `python -m training.train_baseline` | Logistic regression baseline |
| `python -m training.train_xgboost` | Search for settings, train, register (about 8 minutes) |
| `python -m training.retrain --as-of 2013-11-01` | Train a new model and use it only if it is better |
| `python -m training.rollback` | Go back to the previous model |
| `python -m benchmarks.run` | Load test and plots (about 12 minutes) |

The test set has been used, so `training.final_test` refuses to run again.

## Design notes
[1. Data and baseline](docs/phase1.md) ·
[2. Features](docs/phase2.md) ·
[3. Model](docs/phase3.md) ·
[4. Streaming](docs/phase4.md) ·
[5. Explanations and dashboard](docs/phase5.md) ·
[6. Monitoring and drift](docs/phase6.md) ·
[7. Retraining and benchmarks](docs/phase7.md) ·
[8. Packaging](docs/phase8.md)

## Licence
The code is under the [MIT licence](LICENSE). The Kaggle dataset is not included and has
its own terms.
