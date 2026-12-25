# fraud-stream

[![tests](https://github.com/Diptyajeet/fraud-stream/actions/workflows/tests.yml/badge.svg)](https://github.com/Diptyajeet/fraud-stream/actions/workflows/tests.yml)
[![Live demo](https://img.shields.io/badge/live_demo-open-1b64be)](https://diptyajeet.github.io/fraud-stream/)
![Python 3.14](https://img.shields.io/badge/python-3.14-blue)
[![MIT licence](https://img.shields.io/badge/licence-MIT-green)](LICENSE)

**A real-time fraud detection system that runs on one laptop.** It scores card
transactions as they arrive, explains each one it flags, and warns when the data starts
to look different from what the model learned.

**[Open the live demo](https://diptyajeet.github.io/fraud-stream/)**: nothing to install, works on phones. It shows a saved week
of transactions, and the real model runs inside your browser.

> **This uses simulated data** (Kaggle
> [`kartik2112/fraud-detection`](https://www.kaggle.com/datasets/kartik2112/fraud-detection)).
> No real people, cards or payments are involved. The results show how the system
> works, not how well it would catch real fraud.

![The website: overview, trying an example, an alert with its reasons, and checking a file](docs/images/site.gif)

**Contents:** [Key results](#key-results) · [How it works](#how-it-works) ·
[Run it](#run-it) · [Results in detail](#results-in-detail) ·
[Limitations](#limitations) · [Project guide](#project-guide)

## Key results

| | |
|---|---|
| **Fraud caught** | 97.2% of fraud in the test period, with 56.1% of alerts being real fraud |
| **Compared with a simple model** | PR-AUC of 0.958, against 0.362 |
| **Speed** | 2,000 transactions per second, 99% of them saved within 0.6 seconds |
| **Reliability** | Force-stopping services mid-run lost and duplicated nothing |
| **Drift alarms** | None in 23 normal weeks, and one in all 18 weeks with an artificial fault |

## How it works

1. **Replay.** Past transactions are sent one by one, as if they were happening now.
2. **Remember.** For each card, the system keeps recent history: how often it was used,
   how much was spent, and its usual amount.
3. **Score.** A model compares the new transaction with that history and gives it a
   fraud score.
4. **Explain.** If the score is high, it stores the main reasons in plain words, such as
   "11.9 times this card's average amount".
5. **Review.** A person opens the website and marks each alert as fraud or not fraud.
6. **Watch.** A monitor compares the latest week with the training data, and raises an
   alarm if they differ too much.

```mermaid
flowchart TD
    CSV[CSV replay] --> T[Kafka: transactions]
    T --> S[Scorer]
    S <--> R[(Redis: card history)]
    S --> D[Kafka: bad messages]
    S --> K[Kafka: scored]
    K --> W[Writer]
    W --> P[(PostgreSQL)]
    P <--> B[Website and API]
    P --> M[Drift monitor]
```

The scorer, writer, drift monitor and API also send their measurements to Prometheus,
and Grafana shows them.

### The website

| Page | What you can do |
|---|---|
| Overview | See totals, alerts per day and system health |
| Alerts | Search and filter alerts, see what moved each score, decide, and undo |
| Try it | Change a made-up purchase and watch the real model score it. Six examples are ready |
| Check a file | Score up to 5,000 transactions from CSV, JSON or Excel, and download the results |
| Monitoring | See whether new data still looks like the training data |
| Learn | Read what the terms mean, with no background needed |

It works on phones, in light and dark mode, and from the keyboard. Uploaded files are not
stored and never change card history.

The [live demo](https://diptyajeet.github.io/fraud-stream/) is the same website without a
server: a saved week instead of a live stream, and your reviews and files stay in your
browser. [How it works](docs/phase10.md)

Three design choices matter most:

- **Same features in training and live.** One class calculates card history for both,
  and a test checks that streamed scores equal offline scores exactly.
- **Safe to crash.** Kafka may deliver a message twice. Redis and PostgreSQL recognise
  repeats, so force-stopping a service loses and duplicates nothing.
- **Card numbers are hashed** with a secret key before they are used anywhere.

## Run it

You need [Docker Desktop](https://www.docker.com/products/docker-desktop/) (or Docker
with Compose) with at least 4 GB of memory, about 6 GB of free disk space, and a free
Kaggle account. You do not need Python.

**1. Get the code and the data.**

```
git clone https://github.com/Diptyajeet/fraud-stream.git
cd fraud-stream
```

Download the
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

The first start took 4 to 7 minutes on the laptop below, depending on downloads: 2 to 4.4
to build the image, then about 2 to build the features, train the model and score a demo
week. Later starts take under a minute. When you see `Demo week sent`, open:

| Page | Address |
|---|---|
| **Website** | http://127.0.0.1:8001 |
| API reference | http://127.0.0.1:8001/docs |
| System measurements (Grafana) | http://127.0.0.1:3000 |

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

## Results in detail

<details>
<summary><b>What the terms mean</b></summary>

| Term | Meaning |
|---|---|
| PR-AUC | How well the model ranks fraud above genuine transactions. 1 is perfect. Guessing scores about 0.004 here, because fraud is so rare |
| Recall | Share of all fraud that was flagged |
| Precision | Share of flagged transactions that really were fraud |
| False positives | Genuine transactions flagged by mistake |
| p50, p95, p99 | Half, 95% and 99% of transactions finished within this time |
| Drift | The data no longer looks like what the model learned from |

Accuracy is not reported. Calling everything genuine would score over 99% and catch no
fraud.
</details>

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

## Project guide

### Built with

| Job | Tools |
|---|---|
| Model and explanations | XGBoost, scikit-learn, SHAP, pandas, MLflow |
| Streaming and storage | Kafka, Redis, PostgreSQL |
| Website | React, TypeScript, Vite, Tailwind CSS, TanStack Query, Recharts |
| Public demo | Pyodide, GitHub Pages |
| API | FastAPI |
| Monitoring | Prometheus, Grafana |
| Packaging and tests | Docker Compose, pytest, Vitest, Playwright, GitHub Actions |

### Folders

| Folder | What is inside |
|---|---|
| [`features/`](features) | Feature code shared by training and live scoring |
| [`training/`](training) | Time-based split, training, evaluation, retraining, rollback |
| [`streaming/`](streaming) | Producer, scorer and database writer |
| [`web/`](web) | The website |
| [`demo/`](demo) | The public demo: saved week, model, and the code that runs in the browser |
| [`api/`](api) | Serves the website and scores transactions over HTTP |
| [`dashboard/`](dashboard) | Database queries behind the website |
| [`monitoring/`](monitoring) | Drift checks, alert rules, Grafana dashboard |
| [`benchmarks/`](benchmarks) | Load test and its results |
| [`tests/`](tests) | Automated tests |
| [`docs/`](docs) | One short design note per phase |

### Run the tests

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
docker compose up -d --wait kafka redis postgres
.venv\Scripts\python -m pytest -rs
```

On macOS or Linux, use `.venv/bin/python`. Python 3.14 was used throughout.

To work on the website you also need Node 24. From the `web` folder, with the Python
environment active:

| Command | What it does |
|---|---|
| `npm ci` | Install the website's packages |
| `npm run dev` | Open the site at http://127.0.0.1:5173 and reload it on each change (needs `python -m api.main` running) |
| `npm run build` | Build the files that the API serves |
| `npm test` | Unit tests |
| `npm run build:demo` | Build the public demo (run `python -m demo.bundle` from the project folder first) |
| `npm run e2e:demo` | Test the public demo in a real browser |
| `npm run e2e` | Tests in a real browser, on a temporary database. Uses Edge, so on macOS or Linux run `npx playwright install chromium` and set `CI=1` |

Tests that need the Kaggle data are listed as skipped until you have built it:

| Command | What it does |
|---|---|
| `python -m features.build` | Build the feature table |
| `python -m training.train_baseline` | Logistic regression baseline |
| `python -m training.train_xgboost` | Search for settings, train, register (about 8 minutes) |
| `python -m training.retrain --as-of 2013-11-01` | Train a new model and use it only if it is better |
| `python -m training.rollback` | Go back to the previous model |
| `python -m benchmarks.run` | Load test and plots (about 12 minutes) |
| `python -m demo.snapshot` | Save the current model and scored week for the public demo. Its output is public |

The test set has been used, so `training.final_test` refuses to run again.

### Design notes
Each one explains the decisions, the results and what went wrong.

[1. Data and baseline](docs/phase1.md) ·
[2. Features](docs/phase2.md) ·
[3. Model](docs/phase3.md) ·
[4. Streaming](docs/phase4.md) ·
[5. Explanations and dashboard](docs/phase5.md) ·
[6. Monitoring and drift](docs/phase6.md) ·
[7. Retraining and benchmarks](docs/phase7.md) ·
[8. Packaging](docs/phase8.md) ·
[9. Website](docs/phase9.md) ·
[10. Public demo](docs/phase10.md)

## Licence
The code is under the [MIT licence](LICENSE). The Kaggle dataset is not included and has
its own terms.
