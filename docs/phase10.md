# Phase 10: public demo

https://diptyajeet.github.io/fraud-stream/ shows the project to anyone, with nothing to
install. The data is **simulated** (Kaggle lists the dataset as CC0, public domain).

## The problem
The real system needs a server, Kafka, Redis and PostgreSQL, and has no login. GitHub Pages
is free and never sleeps, but only serves files.

## How it works
```text
real system -> demo.snapshot -> demo/saved: one scored week + the model
                                     |
GitHub Pages -> same website ->  Overview, Alerts, Monitoring: read the saved week
                             ->  Try it, Check a file: Python in the browser (Pyodide)
```

- **The pages are the same.** Only `ask()` in `web/src/api.ts` changes: the demo answers in
  the browser (`demo.ts`) instead of calling the server.
- **The Python is the same.** `api/scoring.py`, the feature code, the calibration and the
  file reader run unchanged. Rewriting them in JavaScript would have created a second
  version that could slowly drift apart from the first.
- **Three things differ.** XGBoost calculates the SHAP values, because the shap library
  cannot run in a browser. A small class replaces the scikit-learn encoder, and empty
  stand-ins replace SciPy, because the visitor would download them for nothing.
- **The model runs in a worker**, a separate thread, so the page never freezes.
- **Reviews** are saved in the visitor's own browser. **Files** are never sent anywhere.

## What is public
The model, 124 alerts, the recent activity of those cards, and 8-character card prefixes
that were hashed with a secret key. Not public: the raw data, the key and full card ids.
Tests check this.

## Problems found
- **Every score was wrong, with no error.** Pyodide has XGBoost 2.1 and the project uses 3.5,
  which writes the starting score as `[0.00575]`. The older version misread the brackets.
  Scores were wrong by up to 0.86. `demo.snapshot` now removes the brackets. I found this
  only because the trial compared real scores, instead of checking that the model loaded.
- **Some first visits never finished.** Large downloads sometimes stopped partway, and a
  browser waits for them forever. Each file now has a watchdog that starts it again after
  8 seconds without data.
- **The download was twice as big as needed.** Asking for XGBoost also fetched SciPy.

## How it was tested

| Check | Result |
|---|---|
| 3,124 stored transactions, browser version of XGBoost against the server | Largest score difference 0.00000008 |
| The same rows, SHAP values | Largest difference 0.000002 |
| All 6 examples and the 60-row sample file, in a real browser | Same scores (within 0.000001), flags and reasons as the server |
| Download for the model, first visit | 14.3 MB from the CDN, plus the model and code |
| Time until the first score, laptop from [Phase 7](phase7.md), home internet | 8.5 to 10.2 s in 5 first visits |
| Time on a repeat visit | 5.0 to 6.5 s in 5 visits |

Tests also cover no connection, a stalled download, reviews after a reload, Excel files,
and that no file is sent anywhere. The demo is published only if every test passes.

## Limitations
- It does not show the streaming part: there is no Kafka, Redis or PostgreSQL behind it.
- Pyodide comes from a public CDN (jsDelivr). If that is down, Try it and Check a file show
  an error, and the other pages still work.
- The saved week changes only when someone runs `python -m demo.snapshot` and commits it.
- The first use on a slow phone or connection will take longer than measured here.
