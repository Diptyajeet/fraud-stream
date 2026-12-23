"""Numbers the drift monitor publishes for Prometheus."""

from prometheus_client import Gauge

DRIFT_PSI = Gauge("fraud_drift_psi", "PSI of the latest 7 days against training", ["feature"])
DRIFT_LIMIT = Gauge("fraud_drift_limit", "PSI above this raises an alarm", ["feature"])
DRIFT_ROWS = Gauge("fraud_drift_window_rows", "Transactions in the latest 7 days")
DRIFT_READY = Gauge("fraud_drift_ready", "1 if there was enough data to check for drift")
ALERT_RATE = Gauge("fraud_alert_rate", "Share of the latest 7 days that was flagged")
ALERT_RATE_UNUSUAL = Gauge("fraud_alert_rate_unusual", "1 if that share is outside its normal range")


def publish_drift(result: dict) -> None:
    ready = result["status"] != "not enough data"
    DRIFT_READY.set(ready)
    DRIFT_ROWS.set(result["rows"])
    # Old values must not linger once they no longer describe the latest window.
    DRIFT_PSI.clear()
    DRIFT_LIMIT.clear()
    for name, entry in result["features"].items():
        DRIFT_PSI.labels(name).set(entry["psi"])
        DRIFT_LIMIT.labels(name).set(entry["limit"])
    if ready:
        ALERT_RATE.set(result["alert_rate"]["value"])
    ALERT_RATE_UNUSUAL.set(ready and result["alert_rate"]["unusual"])
