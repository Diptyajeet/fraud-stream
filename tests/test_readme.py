"""Every number in the README must come from a saved report."""

import json
import re
from pathlib import Path
from statistics import median

README = Path("README.md").read_text(encoding="utf-8")


def rows(start: str) -> dict[str, list[str]]:
    """The first table after `start`: first cell -> other cells, without bold marks."""
    lines = README[README.index(start):].splitlines()
    first = next(i for i, line in enumerate(lines) if line.startswith("|"))
    table = {}
    for line in lines[first + 2:]:
        if not line.startswith("|"):
            break
        name, *cells = [c.strip().replace("*", "") for c in line.strip("|").split("|")]
        table[name] = cells
    return table


def test_model_results():
    results = json.loads(Path("reports/phase3_test.json").read_text())["results"]
    names = {
        "Logistic regression": "baseline",
        "Logistic regression with card history": "logistic_history",
        "XGBoost with card history": "xgboost",
    }
    table = rows("### Model")
    assert set(table) == set(names)
    for title, name in names.items():
        m = results[name]["metrics"]["all"]
        t = m["at_threshold"]
        assert table[title] == [
            f"{m['pr_auc']:.3f}", f"{m['at_max_fpr']['0.001']['recall']:.1%}",
            f"{t['recall']:.1%}", f"{t['precision']:.1%}", f"{t['cost']:,.0f}",
        ]
    everything = results["xgboost"]["metrics"]
    assert f"({everything['all']['rows']:,} transactions, {everything['all']['fraud']:,} of them" in README
    assert f"Without those cards PR-AUC is {everything['without_new_cards']['pr_auc']:.3f}" in README


def test_speed_results():
    summary = json.loads(Path("benchmarks/results/summary.json").read_text())
    table = rows("### Speed")
    assert f"{summary['max_sustained_per_second']:,}" == "2,000"
    for title, cells in table.items():
        runs = [r for r in summary["runs"] if r["rate"] == int(title.replace(",", ""))]
        expected = [f"{median(r[p] for r in runs):,.0f} ms" for p in ("p50_ms", "p95_ms", "p99_ms")]
        assert cells == [*expected, f"{sum(r['sustained'] for r in runs)} of {len(runs)}"]
    copy, original = Path("docs/images/latency.png"), Path("benchmarks/results/latency.png")
    assert copy.read_bytes() == original.read_bytes()


def test_drift_results():
    totals = json.loads(Path("reports/drift_evaluation.json").read_text())["totals"]
    normal, faults = totals["normal_weeks"], totals["injected"].values()
    expected = [
        (str(normal["drift_alarms"]), str(normal["weeks"])),
        (str(sum(f["caught"] for f in faults)), str(sum(f["weeks"] for f in faults))),
    ]
    assert re.findall(r"\*\*(\d+) of (\d+)\*\* (?:raised|did)", README) == expected
    december = totals["december_weeks"]
    assert december["drift_alarms"] == december["weeks"]  # "raised one every week"


def test_key_results_repeat_the_detailed_ones():
    results = json.loads(Path("reports/phase3_test.json").read_text())["results"]
    best, simple = (results[n]["metrics"]["all"] for n in ("xgboost", "baseline"))
    t, table = best["at_threshold"], rows("## Key results")
    assert f"{t['recall']:.1%} of fraud" in table["Fraud caught"][0]
    assert f"with {t['precision']:.1%} of alerts" in table["Fraud caught"][0]
    comparison = table["Compared with a simple model"][0]
    assert comparison == f"PR-AUC of {best['pr_auc']:.3f}, against {simple['pr_auc']:.3f}"
    assert f"Guessing scores about {best['fraud'] / best['rows']:.3f} here" in README

    summary = json.loads(Path("benchmarks/results/summary.json").read_text())
    top = summary["max_sustained_per_second"]
    p99 = median(r["p99_ms"] for r in summary["runs"] if r["rate"] == top)
    assert table["Speed"] == [
        f"{top:,} transactions per second, 99% of them saved within {p99 / 1000:.1f} seconds"
    ]

    totals = json.loads(Path("reports/drift_evaluation.json").read_text())["totals"]
    weeks = sum(f["weeks"] for f in totals["injected"].values())
    assert f"{totals['normal_weeks']['weeks']} normal weeks" in table["Drift alarms"][0]
    assert f"all {weeks} weeks" in table["Drift alarms"][0]


def test_links_to_files_exist():
    targets = re.findall(r"\]\((?!http|#)([^)]+)\)", README)
    assert targets
    for target in targets:
        assert Path(target).exists(), target
