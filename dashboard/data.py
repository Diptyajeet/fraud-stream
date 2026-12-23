"""Read alerts and save reviews. The website and the dashboard show only what this returns."""

import psycopg
from psycopg.rows import dict_row

from features.wording import describe

VERDICTS = ("fraud", "not_fraud", "cleared")
FILTERS = {
    "To review": "latest.verdict IS NULL",
    "Reviewed": "latest.verdict IS NOT NULL",
    "All": "TRUE",
}
ORDERS = {
    "Highest score": "t.score DESC, t.trans_num",
    "Newest": "t.unix_time DESC, t.trans_num",
    "Largest amount": "t.amt DESC, t.trans_num",
}

# Each flagged transaction with its newest review, if it has one.
ALERTS = """
    FROM scored_transactions t
    LEFT JOIN LATERAL (
        SELECT NULLIF(verdict, 'cleared') AS verdict FROM reviews r
        WHERE r.trans_num = t.trans_num ORDER BY id DESC LIMIT 1
    ) latest ON TRUE
    WHERE t.flagged
"""
# Empty values mean "no filter". The search matches the start of either id.
SEARCH = """
    AND (%(search)s = '' OR starts_with(t.trans_num, %(search)s) OR starts_with(t.card, %(search)s))
    AND (%(category)s = '' OR t.category = %(category)s)
    AND t.amt >= %(min_amount)s
"""
COLUMNS = """
    t.trans_num, to_timestamp(t.unix_time) AT TIME ZONE 'utc' AS time,
    left(t.card, 8) AS card, t.category, t.amt::float8 AS amt, t.score, latest.verdict
"""


def _search(search: str = "", category: str = "", min_amount: float = 0) -> dict:
    return {"search": search, "category": category, "min_amount": min_amount}


def _with_reasons(row: dict) -> dict:
    features = row.pop("features")
    row["reasons"] = [describe(r["feature"], features[r["feature"]]) for r in row["reasons"] or []]
    return row


def load_alerts(
    connection: psycopg.Connection, show: str, order: str, limit: int, offset: int = 0, **search
) -> list[dict]:
    # `show` and `order` only choose from the fixed text above, never add to it.
    query = (
        f"SELECT {COLUMNS}, t.features, t.reasons {ALERTS} {SEARCH} "
        f"AND {FILTERS[show]} ORDER BY {ORDERS[order]} LIMIT %(limit)s OFFSET %(offset)s"
    )
    with connection.cursor(row_factory=dict_row) as cursor:
        values = _search(**search) | {"limit": limit, "offset": offset}
        return [_with_reasons(row) for row in cursor.execute(query, values).fetchall()]


def count_alerts(connection: psycopg.Connection, **search) -> dict[str, int]:
    row = connection.execute(
        "SELECT count(*), count(latest.verdict), "
        f"count(*) FILTER (WHERE latest.verdict = 'fraud') {ALERTS} {SEARCH}",
        _search(**search),
    ).fetchone()
    return {"All": row[0], "Reviewed": row[1], "To review": row[0] - row[1], "fraud": row[2]}


def load_alert(connection: psycopg.Connection, trans_num: str) -> dict | None:
    """One alert with its model input, earlier verdicts and the card's recent activity."""
    with connection.cursor(row_factory=dict_row) as cursor:
        alert = cursor.execute(
            f"SELECT {COLUMNS}, t.features, t.reasons, t.threshold, t.model_version, "
            f"t.card AS full_card, t.unix_time {ALERTS} AND t.trans_num = %s",
            [trans_num],
        ).fetchone()
        if alert is None:
            return None
        alert["reviews"] = cursor.execute(
            "SELECT verdict, reviewed_at FROM reviews WHERE trans_num = %s ORDER BY id DESC",
            [trans_num],
        ).fetchall()
        # Only the 7 days before, which is what the model could see.
        alert["activity"] = cursor.execute(
            "SELECT trans_num, to_timestamp(unix_time) AT TIME ZONE 'utc' AS time, category, amt::float8 AS amt, "
            "flagged FROM scored_transactions WHERE card = %s AND unix_time BETWEEN %s AND %s "
            "ORDER BY unix_time DESC, trans_num LIMIT 50",
            [alert.pop("full_card"), alert["unix_time"] - 7 * 86400, alert.pop("unix_time")],
        ).fetchall()
    return alert


def overview(connection: psycopg.Connection) -> dict:
    """Totals, alerts per day and alerts per purchase type."""
    total, newest, saved = connection.execute(
        "SELECT count(*), to_timestamp(max(unix_time)) AT TIME ZONE 'utc', max(scored_at) "
        "FROM scored_transactions"
    ).fetchone()
    with connection.cursor(row_factory=dict_row) as cursor:
        days = cursor.execute(
            "SELECT (to_timestamp(unix_time) AT TIME ZONE 'utc')::date AS day, "
            "count(*) AS transactions, count(*) FILTER (WHERE flagged) AS alerts "
            "FROM scored_transactions GROUP BY 1 ORDER BY 1 DESC LIMIT 30"
        ).fetchall()
        categories = cursor.execute(
            "SELECT category, count(*) AS alerts FROM scored_transactions WHERE flagged "
            "GROUP BY 1 ORDER BY 2 DESC, 1"
        ).fetchall()
    return {
        "scored": total, "newest": newest, "last_saved": saved,
        "days": days[::-1], "categories": categories,
    }


def latest_drift(connection: psycopg.Connection) -> dict | None:
    with connection.cursor(row_factory=dict_row) as cursor:
        return cursor.execute(
            "SELECT checked_at, result FROM drift_checks ORDER BY id DESC LIMIT 1"
        ).fetchone()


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
