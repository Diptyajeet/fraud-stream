# Phase 5: explanations and dashboard

> The Streamlit page described here was replaced by the [website](phase9.md) and removed.
> The explanations, queries and review rules are still used.

The data is **simulated**. Start the Phase 4 services first, then:

    python -m streamlit run dashboard/app.py   # http://127.0.0.1:8501
    python -m api.main                         # http://127.0.0.1:8001/docs

`python -m streaming.backfill` adds reasons to alerts stored before this phase.

## How an alert is explained
SHAP gives each feature an effect on the score, in log-odds. The effects plus a base
value add up to the model's score. The scorer keeps up to three features that raised
the score the most and stores them with the result.

## Decisions
- **Flagged transactions only.** Explaining one alert took about 5 ms in a quick check,
  and few transactions are flagged (124 of 20,000).
- **Explained inside the scorer.** Reasons are saved in the same Redis transaction as
  the result, so a repeat publishes the same reasons.
- **Category is one reason.** The model sees 14 yes/no columns. SHAP effects add up,
  so the columns are summed.
- **Sentences state facts.** "Amount of 723.23", not "suspiciously large". SHAP shows
  what the model reacted to, not what caused a fraud.
- **Scores are never shown as 100%.** Anything above 99.9% reads "over 99.9%".
- **Reviews are added, never overwritten.** The newest verdict is the current one.
- **The API is read-only.** It scores a "what if" without saving. Only the Kafka
  stream changes card history, because it handles order and repeats.
- **Private by default.** The page and API accept connections only from this computer,
  because neither has a login. They show a shortened card hash and never the
  simulator's true label. The API does not repeat rejected input, which could be a
  real card number.

## How it was tested
- Effects add up to the score, with and without calibration.
- Every feature has a sentence, including when the card has no history.
- The forced-restart test on real services still passes, and all flagged rows (and no
  others) have reasons.
- Automated page tests on a temporary PostgreSQL database: reasons, saving, reloading,
  changing a verdict, sorting and pages.
- By hand: marked a real alert as fraud, reloaded, and found it in PostgreSQL. That
  test review was then deleted.

## Limitations
- Related features share credit in SHAP. Spend over 1 hour, 24 hours and 7 days overlap,
  so their split is partly arbitrary.
- A fact can look harmless, such as "6 other transactions in 7 days", because the page
  does not show what would be normal.
- After a click, the next alert moves up under the mouse. A double click could mark it
  too. Verdicts can be corrected under "Reviewed".
- There are no user accounts, so reviews do not record who made them.
- Only flagged transactions are reviewed, so verdicts say nothing about missed fraud.
  Phase 7 must not treat them as a fair sample.
