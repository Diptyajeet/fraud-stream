# Phase 8: packaging

> The separate dashboard service was removed in [Phase 9](phase9.md). The API serves the website.

The data is **simulated**. How to run everything is in the [README](../README.md).

## What happens on `docker compose up`
1. **Setup** checks the data files, creates the database, builds the features and
   trains the model. It skips anything already done.
2. The **scorer, writer, drift monitor, API and dashboard** start.
3. **Demo** loads card histories up to 22 June 2013 into Redis, sends one week of
   transactions, and remembers that it did.

If demo is stopped partway, it sends the week again. That is safe because a repeated
transaction changes nothing. It never reloads histories after the first message, which
would undo what the scorer had saved.

## Decisions
- **One image for all Python services.** They share the same code and packages, so
  separate images would only add size. It contains code only: no data, secrets or model.
- **Programs run in `/work`, a Docker volume.** Code stays in `/app`. MLflow saves the
  full path of each model, so a model trained on Windows cannot load in a container.
  Containers therefore train and keep their own.
- **Setup reuses the settings found in Phase 3** instead of repeating the 8-minute search.
- **Containers keep separate topics, Redis database and PostgreSQL database** from
  programs run outside Docker.
- **CPU-only XGBoost on Linux**, because the usual package adds a large GPU library.
- **Ports open to this computer only**, because nothing has a login.
- **CI uses real Kafka, Redis and PostgreSQL**, but not the Kaggle data, which must not
  be committed. Those tests are listed as skipped.

## How it was tested
Only the files Git would commit were copied to an empty folder and started as a separate
project, on the Phase 7 laptop with Docker limited to 4 GB.

| Check | Result |
|---|---|
| First image build | 4 min 24 s, 1.6 GB |
| First start, until 20,000 transactions were saved | 132 s |
| Highest memory seen, all containers | 2.2 GB, or 2.3 GB with monitoring |
| Stop and start again | No retraining, still 20,000 different rows |
| Scores and features inside Docker | Exactly equal to offline |
| API and stream, same transaction | Same score |
| No `.env`, or no data | Stops and says what to do |
| First CI run on GitHub | 215 passed, 6 skipped (they need the data) |

The model trained in Docker has a validation PR-AUC of 0.9774. The one trained on Windows
has 0.9780, and flags 124 transactions in the demo week instead of 132. The settings are
the same, so the platform is the likely cause, but I did not test that. The README reports
the Windows model.

## Limitations
- Only Windows with Docker Desktop was tested. macOS and Linux were not.
- Containers do not back up their data.
