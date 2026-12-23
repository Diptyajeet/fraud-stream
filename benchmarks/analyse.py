"""Turn raw timings into latency percentiles and a maximum sustained rate."""

import numpy as np
import pandas as pd

PERCENTILES = (50, 95, 99)
SETTLE = 10  # seconds ignored before judging whether the waiting line grows
MAX_GROWTH = 0.02  # as a share of the sending rate
MIN_SENT = 0.98  # the sender must reach this share of the requested rate


def percentiles(latency_ms) -> dict[str, float]:
    """Nearest rank: always a latency that really happened."""
    values = np.percentile(latency_ms, PERCENTILES, method="inverted_cdf")
    return {f"p{p}_ms": float(v) for p, v in zip(PERCENTILES, values)}


def waiting(times: pd.DataFrame, seconds: int, step: float = 0.5) -> pd.DataFrame:
    """How many transactions were sent but not yet saved, over the sending period."""
    at = np.arange(0, seconds + step / 2, step)
    sent = np.searchsorted(np.sort(times["sent_ms"]), at * 1000, side="right")
    done = np.searchsorted(np.sort(times["done_ms"]), at * 1000, side="right")
    return pd.DataFrame({"second": at, "waiting": sent - done})


def analyse_run(times: pd.DataFrame, rate: int, seconds: int) -> dict:
    """`times` has sent_ms and done_ms, both counted from the start of the run."""
    line = waiting(times, seconds)
    late = line[line["second"] >= min(SETTLE, seconds / 2)]
    growth = float(np.polyfit(late["second"], late["waiting"], 1)[0])
    span = (times["sent_ms"].max() - times["sent_ms"].min()) / 1000
    sent_rate = (len(times) - 1) / span
    first = float(late["second"].iloc[0])
    finished = times["done_ms"].between(first * 1000, seconds * 1000).sum()
    return {
        "rate": rate,
        "transactions": len(times),
        "sent_per_second": round(sent_rate, 1),
        "saved_per_second": round(finished / (seconds - first), 1),
        **percentiles(times["done_ms"] - times["sent_ms"]),
        "highest_waiting": int(line["waiting"].max()),
        "waiting_growth_per_second": round(growth, 1),
        "sustained": bool(growth <= MAX_GROWTH * rate and sent_rate >= MIN_SENT * rate),
    }


def max_sustained(runs: list[dict]) -> int | None:
    """Highest rate at which every repeat kept up, with no failure at a lower rate."""
    best = None
    for rate in sorted({r["rate"] for r in runs}):
        if not all(r["sustained"] for r in runs if r["rate"] == rate):
            break
        best = rate
    return best
