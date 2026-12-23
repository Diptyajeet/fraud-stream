"""Read alerts and save reviews. The dashboard shows only what this returns."""

import psycopg
from psycopg.rows import dict_row

from features.wording import describe

VERDICTS = ("fraud", "not_fraud")
FILTERS = {
    "To review": "latest.verdict IS NULL",
    "Reviewed": "latest.verdict IS NOT NULL",
    "All": "TRUE",
}
ORDERS = {"Highest score": "t.score DESC, t.trans_num", "Newest": "t.unix_time DESC, t.trans_num"}

# Each flagged transaction with its newest review, if it has one.
ALERTS = """
    FROM scored_transactions t
    LEFT JOIN LATERAL (
        SELECT verdict, reviewed_at FROM reviews r
        WHERE r.trans_num = t.trans_num ORDER BY id DESC LIMIT 1
    ) latest ON TRUE
    WHERE t.flagged
"""


def load_alerts(
    connection: psycopg.Connection, show: str, order: str, limit: int, offset: int = 0
) -> list[dict]:
    # `show` and `order` only choose from the fixed text above, never add to it.
    query = (
        "SELECT t.trans_num, to_timestamp(t.unix_time) AT TIME ZONE 'utc' AS time, "
        "left(t.card, 8) AS card, t.category, t.amt, t.score, t.features, t.reasons, "
        f"latest.verdict {ALERTS} AND {FILTERS[show]} ORDER BY {ORDERS[order]} "
        "LIMIT %s OFFSET %s"
    )
    with connection.cursor(row_factory=dict_row) as cursor:
        alerts = cursor.execute(query, [limit, offset]).fetchall()
    for alert in alerts:
        features = alert.pop("features")
        alert["reasons"] = [
            describe(r["feature"], features[r["feature"]]) for r in alert["reasons"] or []
        ]
    return alerts


def count_alerts(connection: psycopg.Connection) -> dict[str, int]:
    row = connection.execute(
        "SELECT count(*), count(latest.verdict), "
        f"count(*) FILTER (WHERE latest.verdict = 'fraud') {ALERTS}"
    ).fetchone()
    return {"All": row[0], "Reviewed": row[1], "To review": row[0] - row[1], "fraud": row[2]}


def save_review(connection: psycopg.Connection, trans_num: str, verdict: str) -> None:
    """Add a verdict. Earlier verdicts are kept."""
    if verdict not in VERDICTS:
        raise ValueError(f"verdict must be one of {VERDICTS}")
    saved = connection.execute(
        "INSERT INTO reviews (trans_num, verdict) "
        "SELECT trans_num, %s FROM scored_transactions WHERE trans_num = %s AND flagged",
        [verdict, trans_num],
    ).rowcount
    if not saved:
        raise ValueError("only flagged transactions can be reviewed")
