import json
import subprocess
import sys

import numpy as np
import pandas as pd
import pytest

from benchmarks.analyse import analyse_run, max_sustained, percentiles, waiting
from tests.helpers import listening
from training.dataset import TABLE


def test_percentiles_by_hand():
    # Of 100 values 1 to 100, the 95th smallest is 95.
    assert percentiles(range(1, 101)) == {"p50_ms": 50, "p95_ms": 95, "p99_ms": 99}
    assert percentiles([10, 20, 30, 1000]) == {"p50_ms": 20, "p95_ms": 1000, "p99_ms": 1000}


def test_waiting_by_hand():
    times = pd.DataFrame({"sent_ms": [0, 100, 600], "done_ms": [400, 1100, 1200]})
    # At 0 s one is sent. At 0.5 s two are sent and one done. At 1 s three and one.
    assert list(waiting(times, 1)["waiting"]) == [1, 1, 2]


def simulate(rate, capacity, seconds=30):
    """A single queue that finishes at most `capacity` per second."""
    sent = np.arange(rate * seconds) / rate
    done = np.maximum.accumulate(sent - np.arange(len(sent)) / capacity)
    done = done + (np.arange(len(sent)) + 1) / capacity
    return pd.DataFrame({"sent_ms": sent * 1000, "done_ms": done * 1000})


def test_keeping_up_and_falling_behind():
    fine = analyse_run(simulate(500, 1000), 500, 30)
    assert fine["sustained"] and fine["saved_per_second"] == pytest.approx(500, rel=0.01)
    behind = analyse_run(simulate(500, 400), 500, 30)
    assert not behind["sustained"]
    assert behind["waiting_growth_per_second"] == pytest.approx(100, rel=0.02)
    assert behind["saved_per_second"] == pytest.approx(400, rel=0.01)


def test_a_slow_sender_does_not_count_as_keeping_up():
    assert not analyse_run(simulate(400, 1000), 500, 30)["sustained"]


def test_max_sustained_needs_every_repeat_and_every_lower_rate():
    def runs(**results):
        return [{"rate": int(r[1:]), "sustained": ok} for r, oks in results.items() for ok in oks]

    assert max_sustained(runs(r100=[1, 1], r500=[1, 1], r900=[1, 0])) == 500
    assert max_sustained(runs(r100=[1, 1], r500=[0, 1], r900=[1, 1])) == 100
    assert max_sustained(runs(r100=[0])) is None


@pytest.mark.skipif(
    not (TABLE.exists() and listening(9092, 6379, 5432)),
    reason="services are not running, or no feature table",
)
def test_one_command_makes_every_result(tmp_path):
    done = subprocess.run(
        [sys.executable, "-m", "benchmarks.run", "--rates", "200", "--seconds", "4",
         "--repeats", "2", "--results", str(tmp_path)],
        capture_output=True, text=True, timeout=240,
    )
    assert done.returncode == 0, done.stdout + done.stderr
    names = {p.name for p in tmp_path.iterdir()}
    assert names == {"timings.csv.gz", "summary.json", "latency.png", "waiting.png"}
    timings = pd.read_csv(tmp_path / "timings.csv.gz")
    assert timings.groupby("run").size().to_dict() == {"200-1": 800, "200-2": 800}
    assert (timings.done_ms >= timings.sent_ms).all()
    summary = json.loads((tmp_path / "summary.json").read_text())
    assert [r["transactions"] for r in summary["runs"]] == [800, 800]
