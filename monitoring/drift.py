"""Compare the latest 7 days in PostgreSQL with training, and raise an alarm.

    python -m monitoring.drift          # keep checking, publish metrics on port 8102
    python -m monitoring.drift --once   # check once and print

Uses features and scores only. True labels arrive too late to help here.
"""

import argparse
import json
import time

import pandas as pd

from monitoring.psi import histogram, psi
from monitoring.reference import WEEK
from streaming.database import connect
from training.registry import CHAMPION, Registry

MIN_ROWS = 1000  # fewer give a noisy PSI
MIN_SPAN = 0.95 * WEEK  # missing days would look like weekday drift
NEWEST = "SELECT max(unix_time) FROM scored_transactions WHERE model_version = %s"
WINDOW = """
    SELECT unix_time, score, flagged, features FROM scored_transactions
    WHERE model_version = %s AND unix_time > %s
"""


def check(window: pd.DataFrame, reference: dict) -> dict:
    """`window` has the model's features plus score, flagged and unix_time."""
    rows = len(window)
    span = int(window["unix_time"].max() - window["unix_time"].min()) if rows else 0
    result = {
        "window_end": int(window["unix_time"].max()) if rows else None,
        "rows": rows,
        "status": "not enough data",
        "features": {},
        "alert_rate": None,
    }
    if rows < MIN_ROWS or span < MIN_SPAN:
        return result

    for name, entry in reference["features"].items():
        value = psi(entry["counts"], histogram(window[name], entry["bins"]))
        result["features"][name] = {
            "psi": round(value, 4), "limit": entry["limit"], "drifted": value > entry["limit"],
        }
    rate, allowed = float(window["flagged"].mean()), reference["alert_rate"]
    result["alert_rate"] = {
        "value": rate, **allowed, "unusual": not allowed["low"] <= rate <= allowed["high"],
    }
    drifted = [name for name, r in result["features"].items() if r["drifted"]]
    result["status"] = "drift" if drifted else "normal"
    result["drifted"] = drifted
    return result


def latest_window(connection, version: str) -> pd.DataFrame:
    """The last 7 days of transaction time, not of clock time, so replays work."""
    newest = connection.execute(NEWEST, [version]).fetchone()[0]
    if newest is None:
        return pd.DataFrame()
    rows = connection.execute(WINDOW, [version, newest - WEEK]).fetchall()
    features = pd.DataFrame([row[3] for row in rows])
    return features.assign(
        unix_time=[r[0] for r in rows], score=[r[1] for r in rows], flagged=[r[2] for r in rows]
    )


def save(connection, result: dict) -> None:
    connection.execute(
        "INSERT INTO drift_checks (window_end, status, result) VALUES (%s, %s, %s)",
        [result["window_end"], result["status"], json.dumps(result)],
    )


def summary(result: dict) -> str:
    text = f"{result['status']} ({result['rows']} transactions)"
    if result.get("drifted"):
        found = (f"{n} {result['features'][n]['psi']:.2f}" for n in result["drifted"])
        text += ": " + ", ".join(found)
    if result["alert_rate"] and result["alert_rate"]["unusual"]:
        text += f"; unusual alert rate {result['alert_rate']['value']:.2%}"
    return text


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--once", action="store_true")
    parser.add_argument("--every", type=float, default=30, help="seconds between checks")
    parser.add_argument("--metrics-port", type=int, default=8102, help="0 turns metrics off")
    args = parser.parse_args()

    registry = Registry()
    reference = registry.reference(registry.number(CHAMPION))
    publish = None
    if args.metrics_port and not args.once:
        from monitoring.metrics import publish_drift as publish
        from streaming.metrics import serve

        serve(args.metrics_port)
    checked = None
    with connect() as connection:
        while True:
            window = latest_window(connection, reference["model_version"])
            state = (len(window), None if window.empty else int(window["unix_time"].max()))
            if state != checked:  # do not save the same check again
                result, checked = check(window, reference), state
                save(connection, result)
                print(summary(result), flush=True)
                if publish:
                    publish(result)
            if args.once:
                return
            time.sleep(args.every)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
