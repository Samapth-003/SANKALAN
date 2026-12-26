"""The REST API. It listens on this computer only, unless an API key is set."""
import hmac
import os
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import __version__
from .claims import extract_claims
from .duplicates import content_hash, overlap
from .memory import Memory
from .models import ModelMissing
from .schemas import SCHEMA_VERSION, Claim, Document, Result, Status
from .verify import Pramaan


class Text(BaseModel):
    text: str = Field(min_length=1, max_length=20_000)


class Check(BaseModel):
    claim: str = Field(min_length=1, max_length=1000)
    evidence: list[Document] | None = Field(default=None, max_length=50, description="Use these documents instead of the memory")
    own_url: str = Field(default="", max_length=2000, description="Where the claim comes from. That source cannot confirm itself")
    own_source: str = Field(default="", max_length=300)
    claim_date: str | None = None


class Documents(BaseModel):
    documents: list[Document] = Field(min_length=1, max_length=500)


class Pair(BaseModel):
    first: str = Field(min_length=1, max_length=50_000)
    second: str = Field(min_length=1, max_length=50_000)


class Correction(BaseModel):
    claim: str = Field(min_length=1, max_length=1000)
    status: Status
    note: str = Field(default="", max_length=1000)


def create_app(memory=None, key=None, hosts=("localhost", "127.0.0.1", "testserver")):
    key = key if key is not None else os.environ.get("PRAMAAN_API_KEY", "")

    @asynccontextmanager
    async def life(app):
        app.state.engine = Pramaan(memory or Memory())
        yield
        if memory is None:
            app.state.engine.memory.close()

    def allowed(x_api_key: str = Header(default="")):
        if key and not hmac.compare_digest(x_api_key.encode(), key.encode()):
            raise HTTPException(401, "Send the API key in the X-API-Key header")

    app = FastAPI(title="PRAMAAN", version=__version__, lifespan=life, dependencies=[Depends(allowed)],
                  description="Checks a claim against evidence. Contract version " + SCHEMA_VERSION)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=list(hosts))

    @app.exception_handler(ModelMissing)
    async def missing(request: Request, error: ModelMissing):
        return JSONResponse({"detail": str(error)}, 503)

    @app.exception_handler(ValueError)
    async def bad(request: Request, error: ValueError):
        return JSONResponse({"detail": str(error)}, 422)

    engine = lambda request: request.app.state.engine

    @app.get("/v1/health")
    def health(request: Request):
        rows, _ = engine(request).memory.passages()
        return {"version": __version__, "schema_version": SCHEMA_VERSION, "documents": len({r["document"] for r in rows})}

    @app.post("/v1/claims")
    def claims(body: Text) -> list[Claim]:
        return extract_claims(body.text)

    @app.post("/v1/check")
    def check(body: Check, request: Request) -> Result:
        return engine(request).check(**body.model_dump())

    @app.post("/v1/check-text")
    def check_text(body: Text, request: Request) -> list[Result]:
        return engine(request).check_text(body.text)

    @app.post("/v1/documents")
    def add(body: Documents, request: Request) -> dict[str, int]:
        return engine(request).memory.add(body.documents)

    @app.post("/v1/compare")
    def compare(body: Pair):
        share = overlap(body.first, body.second)
        return {"identical": content_hash(body.first) == content_hash(body.second), "wording_shared": round(share, 3), "near_duplicate": share >= 0.6}

    @app.get("/v1/history")
    def history(request: Request, limit: int = Query(50, ge=1, le=500)):
        return engine(request).memory.history(limit)

    @app.get("/v1/sources")
    def source_history(request: Request):
        return engine(request).memory.source_history()

    @app.post("/v1/corrections", status_code=201)
    def correct(body: Correction, request: Request):
        engine(request).memory.correct(body.claim, body.status, body.note)
        return {"saved": True}

    return app
