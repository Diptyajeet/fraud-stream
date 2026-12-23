from types import SimpleNamespace

import yaml
from prometheus_client import REGISTRY

from monitoring.metrics import publish_drift
from streaming import metrics
from streaming.messages import encode
from streaming.scorer import Scorer, Summary, handle_batch
from tests.helpers import FakeExplainer, FakeModel, MemoryStore
from tests.test_scorer import TXS


def value(name, **labels):
    return REGISTRY.get_sample_value(name, labels) or 0


def batch(scorer, raw):
    return handle_batch(raw, scorer, lambda *r: None, lambda *r: None)


def test_summary_counts_repeats_and_rejections_separately():
    scorer = Scorer(FakeModel(), "test/1", MemoryStore(), FakeExplainer())
    raw = [encode(tx) for tx in TXS[:50]]
    late = encode(TXS[0]._replace(trans_num="late", unix_time=1))
    first = batch(scorer, [*raw, raw[0], b"bad", late])
    assert (first.new, first.repeated, first.rejected) == (50, 1, 2)
    assert first.flagged == sum('"flagged": true' in r for r in scorer.store.done.values()) > 0
    # Everything again, as after a crash: nothing is new, and no flag is counted twice.
    assert batch(scorer, raw) == Summary(new=0, repeated=50, rejected=0, flagged=0)


def test_recording_a_batch():
    before = value("fraud_transactions_total", outcome="new"), value("fraud_flagged_total", service="scorer")
    message = SimpleNamespace(timestamp=lambda: (1, 0))
    metrics.record_scored(Summary(5, 2, 1, 3), [message])
    assert value("fraud_transactions_total", outcome="new") == before[0] + 5
    assert value("fraud_flagged_total", service="scorer") == before[1] + 3


def test_lag_counts_uncommitted_messages():
    class Consumer:
        def assignment(self):
            return ["any"]

        def committed(self, _partitions, timeout):
            return [SimpleNamespace(offset=70), SimpleNamespace(offset=metrics.OFFSET_INVALID)]

        def get_watermark_offsets(self, partition, timeout):
            return (10, 100)

    metrics.LagWatcher("test", Consumer()).update()
    assert value("fraud_kafka_lag", service="test") == 30 + 90


def test_drift_values_do_not_linger():
    rate = {"value": 0.01, "unusual": True}
    drifted = {"psi": 0.3, "limit": 0.1}
    publish_drift(
        {"status": "drift", "rows": 5000, "features": {"hour": drifted}, "alert_rate": rate}
    )
    assert value("fraud_drift_psi", feature="hour") == 0.3
    assert value("fraud_alert_rate_unusual") == 1
    publish_drift({"status": "not enough data", "rows": 3, "features": {}, "alert_rate": None})
    assert REGISTRY.get_sample_value("fraud_drift_psi", {"feature": "hour"}) is None
    assert value("fraud_drift_ready") == 0 and value("fraud_alert_rate_unusual") == 0


def test_alert_rules_and_dashboard_use_metrics_that_exist():
    """A misspelt metric name would silently never fire."""
    import re
    from pathlib import Path

    import api.main  # noqa: F401  registers the API metrics

    known = {f.name for f in REGISTRY.collect()}
    rules = yaml.safe_load(Path("monitoring/prometheus/alerts.yml").read_text())
    text = " ".join(r["expr"] for g in rules["groups"] for r in g["rules"])
    text += Path("monitoring/grafana/dashboards/fraud-stream.json").read_text()
    used = {re.sub("_(total|bucket)$", "", name) for name in re.findall(r"\bfraud_\w+", text)}
    assert used and used <= known
