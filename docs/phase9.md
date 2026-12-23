# Phase 9: website

The data is **simulated**, and every page says so.

## What was built
A website with six pages (Overview, Alerts, Try it, Check a file, Monitoring, Learn),
served by the FastAPI service from Phase 5. The model and the streaming code work as before.

```text
browser -> FastAPI -> /            finished website files (web/dist)
                   -> /api/...     PostgreSQL: alerts, reviews, drift
                                   model: Try it, Check a file (nothing saved)
```

| Tool | Why |
|---|---|
| React, TypeScript | Pages made from small parts, with mistakes in data shapes caught at build time |
| Vite | Builds the site, and reloads it while you edit |
| Tailwind CSS | Styles sit next to the markup. All colours are defined once in `styles.css` |
| TanStack Query | Fetches, caches and refreshes data, and handles loading and errors |
| Recharts | The daily bar chart. The simpler bars are plain HTML |

## Decisions
- **One address for website and API.** No cross-site setup is needed, and Node is only
  used while building, so the final Docker image does not contain it.
- **Examples are not scripted.** Each one is a purchase plus a described card. The server
  builds an evenly spaced 8-week history from it and asks the real model. "Big daytime
  purchase" is flagged too, at 14.3%. I kept that, because it is what the model says.
- **Files use the streaming code** (`Scorer.process`) with a store that remembers nothing.
  Cards build up history inside the file, in time order, and real history cannot change.
- **The Streamlit page from Phase 5 was removed** once this site did everything it did. Its
  tests were moved to the website, not dropped.
- **Undo adds a row.** Reviews are never edited or deleted. Undo saves the verdict
  `cleared`, so the full trail remains.
- **Effects are recomputed only for the current model.** For an alert scored by an older
  model, the page shows the three reasons stored at the time.

## Safety
There is no login, so the site only listens on this computer. Other risks:

| Risk | Protection |
|---|---|
| Another website sends a review through your browser | Requests with a different `Origin` are refused |
| A web address that secretly points to this computer | Only known host names are accepted |
| Text in a file runs as code | React shows it as text, and a content policy blocks outside scripts |
| Text in a download runs as an Excel formula | A `'` is added before `=`, `+`, `-` and `@` |
| A huge file, or a small Excel file that unpacks to gigabytes | Limits of 5 MB, 5,000 rows, and 50 MB unpacked |
| A real card number in a file | Hashed at once. Errors name the row and column, never the value |

## Problems found while testing
- **A chart briefly showed wrong numbers.** Its bars grew from zero, and a screenshot
  caught them at a fifth of their height. That animation is now off.
- **On a phone, choosing an example seemed to do nothing**, because the score was below
  the screen. It now comes right after the examples.
- **An update could have left a blank page.** A browser could keep the old front page, which
  asks for files that no longer exist. It now checks for a new version each time.

## How it was tested

| Check | Result |
|---|---|
| Python tests, in a new environment without Streamlit | 254 passed |
| Website unit tests, including text contrast in both modes | 7 passed |
| Browser tests: desktop light, desktop dark, phone | 62 passed, 1 skipped (keyboard shortcuts on a phone) |
| Largest allowed file, 5,000 rows, on the Phase 7 laptop | 5.6 to 9.2 s in three runs |
| Clean copy: image build without build cache, base images already downloaded | 126 s, 1.6 GB (1.5 GB after Streamlit was removed) |
| Clean copy: start until 20,000 transactions were saved | 112 s |
| Clean copy: a review after restarting the API | Still there |
| Clean copy: a test card number in uploaded files | Not in replies, logs or PostgreSQL |

Browser tests use a stand-in model and a temporary database, so they also run in CI
without the Kaggle data.

## Limitations
- The model learned from 2012 to 2013 purchases in one simulated world. A file of real
  transactions would get scores, but they would mean little.
- Try it uses an evenly spaced card history. Real use is less regular.
- Browser tests ran in Edge. Firefox and Safari were not tested.
- The website shows the newest state every 5 seconds, not instantly.
