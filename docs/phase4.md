# Phase 4: streaming

The data is **simulated** and replayed from files.

    docker compose up -d --wait kafka redis postgres  # Kafka, Redis, PostgreSQL
    python -m streaming.seed --start 2013-06-22       # starting card histories
    python -m streaming.scorer                        # terminal 1
    python -m streaming.writer                        # terminal 2
    python -m streaming.producer --start 2013-06-22 --limit 20000 --rate 500

`seed` refuses to overwrite existing state unless given `--reset`.

## Flow
producer -> `transactions` -> scorer (Redis, model) -> `scored` -> writer -> PostgreSQL

Bad messages go to `transactions.dead-letter` with a `reason` header.

## Why a repeat or a crash is safe
Kafka delivers at least once, so the scorer must expect repeats. For each batch it:

1. reads card histories and any finished results from Redis;
2. reuses the finished result for a repeat, and leaves the history alone;
3. calculates features with `CardHistory`, the class used in training, and scores;
4. saves histories **and** results in one Redis transaction, so never only one;
5. publishes, waits for Kafka to confirm, and only then commits its position.

| Crash | What happens after restart |
|---|---|
| Before step 4 finishes | Nothing was saved, so the batch is processed normally |
| After step 4 | Results are found in Redis and published again, identically |
| After publishing | Published twice, but PostgreSQL's primary key keeps one row |

## Decisions
- **Hashed card as the message key.** A card's transactions stay in one partition,
  so they arrive in order.
- **Batches of up to 200.** Scoring 1 or 100 transactions takes about 8 ms either way.
- **Seeding.** Without earlier history every card would look new, and new cards are
  always fraud in this simulator.
- **Late transactions are dead-lettered.** Adding one would change features already used.
- **Redis writes to disk on every change** (`appendfsync always`). It is slower, but a
  Redis crash cannot forget history that Kafka thinks is done.
- **`127.0.0.1`, not `localhost`.** Windows tries IPv6 first, while Docker's ports are
  IPv4 only. That made Kafka time out.
- **No labels or coordinates are sent.** The model does not use distance.

## How it was tested
| Test | Result |
|---|---|
| Offline match, 20,000 real transactions, no services | Features and scores exactly equal |
| Simulated crash at 4 steps, in 3 different batches | Same results and histories as no crash |
| Real services: 20,000 transactions, scorer and writer force-stopped partway, 2,000 sent twice, 3 bad messages | 20,000 rows, all scores and features equal to offline; 3 dead letters |
| Normal run at 2,000 per second for 10 s | 20,000 rows, 124 flagged, no lag left |

`tests/test_services.py` runs against the real services, using separate topics and
databases. It is skipped only when nothing is listening on their ports.

## Limitations
- Speed was not measured properly. That is Phase 7.
- Redis recognises repeats for 7 days. An older repeat would normally be rejected as
  late, and PostgreSQL would still refuse a second row.
- A crash can put the same bad message in the dead-letter topic twice.
- One Kafka node means no spare copy if its disk fails.
- MLflow stores absolute paths. If the project folder moves, run
  `python -m training.train_xgboost` again to register the model there.
