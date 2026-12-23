# Phase 2: features

The data is **simulated**. Run `python -m features.build` to write
`data/processed/features.parquet`: 1,852,394 rows and 13 features.

## Features
| Group | Features |
|---|---|
| Transaction | `log_amt`, `category`, `hour`, `weekday` |
| Distance | `distance_km`, card holder's home to merchant |
| Activity | `count_` and `spend_` over `1h`, `24h` and `7d` |
| Timing | `seconds_since_last` |
| Amount | `amt_vs_average`: amount divided by the card's past average |

## Decisions
- **One class for training and serving.** `CardHistory` handles one transaction
  at a time, as a live service must. Training replays the files through it. This
  is slower than pandas window functions (50.3 s for the feature build on this
  laptop) but leaves no second implementation to disagree with it.
- **Read, then update.** Features are calculated before the transaction joins the
  history, so it never counts itself.
- **Strictly earlier seconds only.** Transactions in the same second do not see
  each other, because their real order is unknown.
- **Windows include their exact edge.** A transaction exactly 24 hours old is in
  the 24-hour window; one second later it is not.
- **Whole cents.** Totals are integers, so they do not depend on the adding order.
- **Missing stays missing.** The first transaction of each of the 999 cards has no
  gap or average. A 0 would wrongly say "just used" or "tiny amount".
- **Keyed card hash.** HMAC-SHA256 with a key in `.env`. A plain hash could be
  reversed by trying every card number. The raw number is dropped in the loader.
- **History crosses split boundaries.** Validation and test transactions see the
  card's earlier activity, as they would live. Labels are never used.

## How leakage is tested
- Changing or deleting all later transactions must not change earlier features.
  Two deliberately leaky features prove that this test can fail.
- A transaction's own amount affects only its own-amount features.
- Flipping every label changes nothing.
- A hand-worked example covers transactions exactly 1 hour, 24 hours and 7 days old.
- On a sample of up to 30 real cards (smallest, largest, tied and random), features
  match a separately written slow calculation.

## First look (training period, medians)
| Feature | Genuine | Fraud |
|---|---|---|
| `amt_vs_average` | 0.66 | 5.16 |
| `spend_24h` | 172.32 | 1,682.46 |
| `seconds_since_last` | 16,495 | 4,835 |
| `count_7d` | 23 | 17 |
| `distance_km` | 78.21 | 77.86 |

Distance looks useless on its own.

## Warning for Phase 3: new cards are always fraud
In the training period, 52 cards first appear more than 30 days in. **All of their
first 20 transactions are fraud.** This looks like a simulator quirk, not real
behaviour: real new cards are mostly genuine. Missing or very low history can
therefore give fraud away. It is not future leakage, but it can inflate results.
Phase 3 should report results with and without these cards.

## Limitations
- Cards have no history at the start of the data, so early features are incomplete.
- Out-of-order transactions raise an error. Phase 4 must decide how to handle them.
