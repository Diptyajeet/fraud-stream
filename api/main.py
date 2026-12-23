"""Score one "what if" transaction over HTTP. Never changes card history.

    python -m api.main

Then open http://127.0.0.1:8001/docs to try it. Only the Kafka stream may change
card history, because it handles order and repeats.
"""

import time
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from prometheus_client import Counter, Histogram, make_asgi_app
from pydantic import BaseModel, Field
from redis import Redis, RedisError

from features.explain import Explainer
from features.wording import describe
from streaming.config import redis_url
from streaming.messages import BadMessage, Transaction, check
from streaming.scorer import Scorer, load_champion
from streaming.state import RedisStore


REQUESTS = Counter("fraud_api_requests", "Score requests by HTTP status", ["status"])
SECONDS = Histogram("fraud_api_seconds", "Time to answer a score request")


class ScoreRequest(BaseModel):
    card: str = Field(description="Hashed card id, 32 characters. Never a real card number.")
    unix_time: int = Field(examples=[1372500000])
    category: str = Field(examples=["shopping_net"])
    amt: float = Field(examples=[950.0])


class ScoreResponse(BaseModel):
    score: float
    flagged: bool
    threshold: float
    model_version: str
    known_card: bool
    reasons: list[str]


def create_app(make_scorer) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.scorer = make_scorer()
        yield

    app = FastAPI(title="fraud-stream (simulated data)", lifespan=lifespan)

    app.mount("/metrics", make_asgi_app())

    @app.middleware("http")
    async def measure(request: Request, call_next):
        started, status = time.perf_counter(), 500
        try:
            response = await call_next(request)
            status = response.status_code
            return response
        finally:
            if request.url.path == "/score":
                REQUESTS.labels(status).inc()
                SECONDS.observe(time.perf_counter() - started)

    @app.exception_handler(RequestValidationError)
    async def hide_input(_request, error: RequestValidationError):
        # The default reply repeats the input, which could be a real card number.
        problems = [{"field": e["loc"][-1], "problem": e["msg"]} for e in error.errors()]
        return JSONResponse({"detail": problems}, status_code=422)

    @app.exception_handler(RedisError)
    async def redis_down(_request, _error):
        return JSONResponse({"detail": "Redis is not reachable"}, status_code=503)

    @app.post("/score")
    def score(body: ScoreRequest, request: Request) -> ScoreResponse:
        try:
            tx = check(Transaction("preview", body.unix_time, body.card, body.category, body.amt))
        except BadMessage as error:
            raise HTTPException(422, str(error)) from None
        try:
            result, known_card = request.app.state.scorer.preview(tx)
        except ValueError:
            raise HTTPException(409, "unix_time is before the card's latest transaction") from None
        return ScoreResponse(
            **{k: result[k] for k in ("score", "flagged", "threshold", "model_version")},
            known_card=known_card,
            reasons=[
                describe(r["feature"], result["features"][r["feature"]])
                for r in result["reasons"] or []
            ],
        )

    @app.get("/health")
    def health(request: Request) -> dict:
        scorer = request.app.state.scorer
        scorer.store.client.ping()
        return {"status": "ok", "model_version": scorer.model_version}

    return app


def real_scorer() -> Scorer:
    model, version = load_champion()
    return Scorer(model, version, RedisStore(Redis.from_url(redis_url())), Explainer(model))


app = create_app(real_scorer)

if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8001)  # no login, so this computer only
