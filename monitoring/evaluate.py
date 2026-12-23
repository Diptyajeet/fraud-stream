"""Measure the drift alarm: false alarms on normal weeks, detection on changed ones.

    python -m monitoring.evaluate

Uses weeks after the validation period, which did not influence the limits.
Labels are never read.
"""

import json
from pathlib import Path

import pandas as pd

from features.basic import basic_features
from features.build import history_features
from features.history import CardHistory
from monitoring.drift import check, summary
from monitoring.inject import EXPECTED, KINDS
from monitoring.reference import WEEK, weeks
from streaming.replay import histories_before, load_replay, to_seconds
from training.load import TIME
from training.registry import Registry

PATH = Path("reports/drift_evaluation.json")
START = "2013-06-22"
DECEMBER = to_seconds("2013-12-01")
INJECT_EVERY = 4  # change every fourth normal week


def check_week(rows: pd.DataFrame, histories: dict, model, reference: dict) -> dict:
    """Build features exactly as the stream would, then check. Updates `histories`."""
    rows = rows.reset_index(drop=True)
    features = pd.concat([basic_features(rows), history_features(rows, histories)], axis=1)
    scores = model.score_rows(features)
    return check(
        features.assign(unix_time=rows[TIME], score=scores, flagged=scores >= model.threshold),
        reference,
    )


def copy(histories: dict) -> dict:
    return {card: CardHistory.from_dict(h.to_dict()) for card, h in histories.items()}


def main() -> None:
    registry = Registry()
    champion = registry.champion()
    model, reference = champion.model, registry.reference(champion.number)
    replay, start = load_replay(), to_seconds(START)
    histories = histories_before(replay, start)

    normal, injected = [], []
    for i, (begin, rows) in enumerate(weeks(replay[replay[TIME] >= start], start).items()):
        day = str(pd.Timestamp(begin, unit="s").date())
        in_december = begin + WEEK > DECEMBER
        if i % INJECT_EVERY == 0 and not in_december:
            for kind, change in KINDS.items():
                result = check_week(change(rows), copy(histories), model, reference)
                caught = EXPECTED[kind] in result.get("drifted", [])
                injected.append({"week": day, "kind": kind, "caught": caught, **result})
        result = check_week(rows, histories, model, reference)
        normal.append({"week": day, "december": in_december, **result})
        print(day, "december" if in_december else "        ", summary(result), flush=True)

    def alarms(found):
        return {
            "weeks": len(found),
            "drift_alarms": sum(r["status"] == "drift" for r in found),
            "unusual_alert_rate": sum(r["alert_rate"]["unusual"] for r in found),
        }

    totals = {
        "normal_weeks": alarms([r for r in normal if not r["december"]]),
        "december_weeks": alarms([r for r in normal if r["december"]]),
        "injected": {
            kind: {
                "weeks": sum(r["kind"] == kind for r in injected),
                "caught": sum(r["caught"] for r in injected if r["kind"] == kind),
                "unusual_alert_rate": sum(
                    r["alert_rate"]["unusual"] for r in injected if r["kind"] == kind
                ),
                "lowest_psi": min(
                    r["features"][EXPECTED[kind]]["psi"] for r in injected if r["kind"] == kind
                ),
                "limit": reference["features"][EXPECTED[kind]]["limit"],
            }
            for kind in KINDS
        },
    }
    PATH.write_text(json.dumps({"totals": totals, "normal": normal, "injected": injected}, indent=1) + "\n")
    print(json.dumps(totals, indent=2))


if __name__ == "__main__":
    main()
