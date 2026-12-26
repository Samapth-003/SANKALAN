"""The web service. It listens on this computer only, unless an API key is set."""

import hmac
import os
from contextlib import asynccontextmanager
from datetime import UTC, datetime

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import __version__
from .journal import Journal
from .judge import Tarka
from .schemas import SCHEMA_VERSION, Judgement, Market, Story, Verdict


class Batch(BaseModel):
    stories: list[Story] = Field(min_length=1, max_length=1000)
    market: Market = Market()


class One(BaseModel):
    story: Story
    market: Market = Market()


class Feedback(BaseModel):
    judgement: int
    verdict: Verdict
    note: str = Field(default="", max_length=1000)


class Prices(BaseModel):
    closes: dict[str, dict[str, float]] = Field(description="Such as {'NIFTY': {'2026-12-24': 25100.5}}")


def create_app(journal: Journal | None = None, key: str | None = None, hosts=("localhost", "127.0.0.1", "testserver")) -> FastAPI:
    key = key if key is not None else os.environ.get("TARKA_API_KEY", "")
    tarka = Tarka()

    @asynccontextmanager
    async def life(app: FastAPI):
        app.state.journal = journal or Journal(os.environ.get("TARKA_DATA", "data/tarka.db"))
        yield
        if journal is None:
            app.state.journal.close()

    def allowed(x_api_key: str = Header(default="")) -> None:
        if key and not hmac.compare_digest(x_api_key.encode(), key.encode()):
            raise HTTPException(401, "Send the API key in the X-API-Key header")

    app = FastAPI(title="TARKA", version=__version__, lifespan=life, dependencies=[Depends(allowed)], description=f"Judges which stories matter for NIFTY, Bank Nifty and SENSEX. Contract version {SCHEMA_VERSION}")
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=list(hosts))

    @app.exception_handler(ValueError)
    async def bad(request: Request, error: ValueError):
        return JSONResponse({"detail": str(error)}, 422)

    @app.get("/v1/health")
    def health():
        return {"version": __version__, "schema_version": SCHEMA_VERSION, "prices_as_of": tarka.numbers.market["as_of"], "reaction_model": tarka.numbers.model.version}

    @app.post("/v1/judge")
    def judge(body: One, request: Request) -> Judgement:
        answer = tarka.judge(body.story, body.market)
        request.app.state.journal.record(body.story, answer)
        return answer

    @app.post("/v1/judge-batch")
    def judge_batch(body: Batch, request: Request) -> list[Judgement]:
        answers = tarka.judge_all(body.stories, body.market)
        for story, answer in zip(body.stories, answers):
            request.app.state.journal.record(story, answer)
        return answers

    @app.get("/v1/history")
    def history(request: Request, limit: int = Query(50, ge=1, le=500)):
        return request.app.state.journal.history(limit)

    @app.post("/v1/feedback", status_code=201)
    def feedback(body: Feedback, request: Request):
        try:
            request.app.state.journal.feedback(body.judgement, body.verdict, body.note, datetime.now(UTC))
        except KeyError:
            raise HTTPException(404, "There is no judgement with this number") from None
        return {"saved": True}

    @app.post("/v1/outcomes")
    def outcomes(body: Prices, request: Request):
        return {"judgements_completed": request.app.state.journal.add_outcomes(body.closes, usual_moves(tarka))}

    @app.get("/v1/score")
    def score(request: Request):
        return request.app.state.journal.score()

    return app


def usual_moves(tarka: Tarka) -> dict[str, float]:
    return {i: v["usual_move"] for i, v in tarka.numbers.market["indices"].items()}
