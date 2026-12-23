"""Everything the website needs, under /api. It reads, scores and saves reviews.

Nothing here can change card history: only the Kafka stream may do that.
"""

from contextlib import contextmanager
from datetime import UTC, datetime
from typing import Annotated, Literal

import psycopg
from fastapi import APIRouter, HTTPException, Query, Request, Response
from pydantic import BaseModel, Field
from redis import RedisError
from starlette.concurrency import run_in_threadpool

from api import examples, files
from dashboard import data
from features.wording import CATEGORIES, describe, title
from streaming.config import postgres_dsn
from streaming.database import connect
from streaming.messages import Transaction
from streaming.scorer import Scorer

router = APIRouter(prefix="/api")
PAGE_SIZE = 20
MAX_EXPORT = 10_000
Format = Literal["csv", "json", "xlsx"]
SHOW = {"to_review": "To review", "reviewed": "Reviewed", "all": "All"}
ORDER = {"score": "Highest score", "newest": "Newest", "amount": "Largest amount"}


@contextmanager
def database(request: Request):
    """One connection per request. The first one makes sure the tables exist."""
    if not getattr(request.app.state, "tables_ready", False):
        connect().close()
        request.app.state.tables_ready = True
    with psycopg.connect(postgres_dsn(), autocommit=True, connect_timeout=5) as connection:
        yield connection


def download(content: bytes, name: str, file_format: str) -> Response:
    disposition = f'attachment; filename="{name}.{file_format}"'
    return Response(content, media_type=files.FORMATS[file_format],
                    headers={"Content-Disposition": disposition})


class Search(BaseModel):
    show: Literal["to_review", "reviewed", "all"] = "to_review"
    order: Literal["score", "newest", "amount"] = "score"
    search: str = Field("", max_length=64)
    category: str = Field("", max_length=64)
    min_amount: float = Field(0, ge=0, le=1e9)

    def filters(self) -> dict:
        return self.model_dump(include={"search", "category", "min_amount"})


class Page(Search):
    page: int = Field(1, ge=1, le=100_000)


class Export(Search):
    format: Format = "csv"


class Review(BaseModel):
    verdict: Literal["fraud", "not_fraud", "cleared"]


class Try(BaseModel):
    amount: float = Field(gt=0, le=100_000)
    category: Literal[tuple(CATEGORIES)]
    weekday: int = Field(ge=0, le=6)
    hour: int = Field(ge=0, le=23)
    usual_amount: float = Field(gt=0, le=100_000)
    per_week: int = Field(ge=0, le=100)
    recent_count: int = Field(ge=0, le=50)
    recent_amount: float = Field(gt=0, le=100_000)
    recent_hours: int = Field(ge=1, le=48)


def explain(scorer: Scorer, features: dict) -> list[dict]:
    return [
        e | {"title": title(e["feature"]), "text": describe(e["feature"], features[e["feature"]])}
        for e in scorer.effects(features)
    ]


@router.get("/overview")
def overview(request: Request) -> dict:
    scorer = request.app.state.scorer
    with database(request) as connection:
        result = data.overview(connection)
        counts = data.count_alerts(connection)
        drift = data.latest_drift(connection)
    try:
        scorer.store.client.ping()
        redis_up = True
    except RedisError:
        redis_up = False
    for item in result["categories"]:
        item["name"] = CATEGORIES.get(item["category"], item["category"])
    return result | {
        "alerts": counts["All"], "to_review": counts["To review"],
        "reviewed": counts["Reviewed"], "marked_fraud": counts["fraud"],
        "model_version": scorer.model_version, "threshold": float(scorer.model.threshold),
        "redis_up": redis_up, "drift_status": drift and drift["result"]["status"],
    }


@router.get("/categories")
def categories() -> list[dict]:
    return [{"id": key, "name": name} for key, name in CATEGORIES.items()]


@router.get("/alerts")
def alerts(request: Request, q: Annotated[Page, Query()]) -> dict:
    with database(request) as connection:
        counts = data.count_alerts(connection, **q.filters())
        items = data.load_alerts(
            connection, SHOW[q.show], ORDER[q.order], PAGE_SIZE, (q.page - 1) * PAGE_SIZE,
            **q.filters(),
        )
    return {
        "items": items, "page_size": PAGE_SIZE, "total": counts[SHOW[q.show]],
        "counts": {name: counts[label] for name, label in SHOW.items()},
    }


@router.get("/alerts/export")
def export(request: Request, q: Annotated[Export, Query()]) -> Response:
    with database(request) as connection:
        rows = data.load_alerts(
            connection, SHOW[q.show], ORDER[q.order], MAX_EXPORT, **q.filters()
        )
    columns = ["trans_num", "time", "card", "category", "amt", "score", "verdict", "reasons"]
    return download(files.write_rows(rows, columns, q.format), "alerts", q.format)


@router.get("/alerts/{trans_num}")
def alert(request: Request, trans_num: str) -> dict:
    with database(request) as connection:
        found = data.load_alert(connection, trans_num)
    if found is None:
        raise HTTPException(404, "There is no alert with this id.")
    scorer, features = request.app.state.scorer, found.pop("features")
    reasons = found.pop("reasons") or []
    # Only the model that gave the score can explain it in full.
    full = found["model_version"] == scorer.model_version
    found["effects"] = explain(scorer, features) if full else [
        r | {"title": title(r["feature"]), "text": describe(r["feature"], features[r["feature"]])}
        for r in reasons
    ]
    found["all_effects"] = full
    return found


@router.post("/alerts/{trans_num}/review")
def review(request: Request, trans_num: str, body: Review) -> dict:
    with database(request) as connection:
        try:
            data.save_review(connection, trans_num, body.verdict)
        except ValueError as error:
            raise HTTPException(404, str(error)) from None
    return {"saved": body.verdict}


@router.get("/drift")
def drift(request: Request) -> dict:
    with database(request) as connection:
        latest = data.latest_drift(connection)
    if latest is None:
        return {"status": "never checked", "features": []}
    result = latest["result"]
    features = [
        {"feature": name, "title": title(name), **values}
        for name, values in result["features"].items()
    ]
    features.sort(key=lambda f: f["psi"] / f["limit"], reverse=True)
    end = result["window_end"]
    return {
        "checked_at": latest["checked_at"], "status": result["status"], "rows": result["rows"],
        "window_end": end and datetime.fromtimestamp(end, UTC),
        "alert_rate": result["alert_rate"], "features": features,
    }


@router.get("/examples")
def example_list() -> list[dict]:
    return examples.EXAMPLES


@router.post("/try")
def try_one(request: Request, body: Try) -> dict:
    scorer, when = request.app.state.scorer, examples.to_time(body.weekday, body.hour)
    tx = Transaction("try", when, "0" * 32, body.category, body.amount)
    result = scorer.score_with(tx, examples.build_history(when, body.model_dump()))
    return {
        "score": result["score"], "flagged": result["flagged"], "threshold": result["threshold"],
        "effects": explain(scorer, result["features"]),
    }


class Forget:
    """A store that remembers nothing, so a file cannot touch real card history."""

    def load(self, cards, ids):
        return {}, {}

    def save(self, histories, results):
        pass


async def read_body(request: Request) -> bytes:
    """Stop reading as soon as the file is too large."""
    body = bytearray()
    async for chunk in request.stream():
        body += chunk
        if len(body) > files.MAX_BYTES:
            raise HTTPException(413, f"The file is larger than {files.MAX_BYTES // 2**20} MB.")
    return bytes(body)


@router.post("/check")
async def check_file(request: Request, format: Format, save_as: Format | None = None):
    """Score a file sent as the request body. The file is not stored."""
    body = await read_body(request)
    return await run_in_threadpool(score_file, request.app.state.scorer, body, format, save_as)


def score_file(live: Scorer, body: bytes, file_format: str, save_as: str | None):
    try:
        transactions, problems = files.to_transactions(files.read_rows(body, file_format))
    except files.BadFile as error:
        raise HTTPException(422, str(error)) from None
    # The same code as the stream, so cards in the file build up history in time order.
    scorer = Scorer(live.model, live.model_version, Forget(), live.explainer)
    first = {}
    for tx in transactions:
        first.setdefault(tx.card, tx.trans_num)
    rows = [
        {
            "row": int(r["trans_num"]),
            "time": datetime.fromtimestamp(r["unix_time"], UTC),
            "category": r["category"], "amount": r["amt"], "score": r["score"],
            "flagged": r["flagged"], "first_on_card": first[r["card"]] == r["trans_num"],
            "reasons": [
                describe(x["feature"], r["features"][x["feature"]]) for x in r["reasons"] or []
            ],
        }
        for r in scorer.process(transactions).results
    ]
    rows.sort(key=lambda r: r["row"])
    if save_as:
        rows = [r | {"time": f"{r['time']:%Y-%m-%d %H:%M:%S}"} for r in rows]
        columns = ["row", "time", "category", "amount", "score", "flagged", "reasons"]
        return download(files.write_rows(rows, columns, save_as), "scored", save_as)
    return {"rows": rows, "problems": problems, "threshold": float(live.model.threshold)}


@router.get("/sample")
def sample(format: Format) -> Response:
    rows = examples.sample_rows()
    return download(files.write_rows(rows, list(rows[0]), format), "sample", format)
