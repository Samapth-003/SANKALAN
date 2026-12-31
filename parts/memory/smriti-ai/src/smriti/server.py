"""The REST API, for programs that are not written in Python or that run separately. Every call needs a token."""

from collections.abc import Awaitable, Callable
from datetime import date
from typing import Annotated, Any, Literal

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request, Response
from fastapi.responses import JSONResponse
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import __version__, tokens
from .engine import Smriti, Space
from .errors import ModelMissing, NotFound, SensitiveContent
from .models import (
    SCHEMA_VERSION,
    AuditEntry,
    Category,
    Conflict,
    Consolidation,
    Context,
    Memory,
    NewMemory,
    ProcedureRecord,
    Related,
    SearchResult,
    Stats,
    Stored,
    Timeline,
    Verification,
)
from .tokens import Role

MAX_BYTES = 8_000_000


class _Body(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Batch(_Body):
    memories: list[NewMemory] = Field(min_length=1, max_length=500)


class Changes(_Body):
    changes: dict[str, Any] = Field(min_length=1, description="Fields of NewMemory")


class Check(_Body):
    status: Verification
    at: AwareDatetime | None = None


class Question(_Body):
    query: str = Field(min_length=1, max_length=2000)
    limit: int = Field(default=5, ge=1, le=100)
    category: Category | None = None
    as_of: date | None = None
    known_at: AwareDatetime | None = None
    since: date | None = None
    until: date | None = None


class Search(Question):
    method: Literal["hybrid", "weighted", "rrf", "keyword", "semantic"] = "hybrid"


class Pack(Question):
    max_characters: int = Field(default=6000, ge=100, le=200_000)


class Attempt(_Body):
    succeeded: bool
    failure: str | None = Field(default=None, max_length=500)
    duration_ms: float | None = Field(default=None, ge=0)
    attempt_id: str | None = Field(default=None, max_length=200)


class Task(_Body):
    task: str = Field(min_length=1, max_length=2000)
    limit: int = Field(default=5, ge=1, le=20)


def create_app(smriti: Smriti, hosts: tuple[str, ...] = ("localhost", "127.0.0.1")) -> FastAPI:
    app = FastAPI(title="SMRITI", version=__version__, description=f"Memory for AI agents. Contract {SCHEMA_VERSION}")

    @app.middleware("http")
    async def limit(request: Request, call: Callable[[Request], Awaitable[Response]]) -> Response:
        if request.method in ("POST", "PATCH"):
            size = request.headers.get("content-length", "")
            if not size.isdigit():
                return JSONResponse({"detail": "Content-Length is needed"}, 411)
            if int(size) > MAX_BYTES:
                return JSONResponse({"detail": f"At most {MAX_BYTES} bytes at a time"}, 413)
        return await call(request)

    app.add_middleware(TrustedHostMiddleware, allowed_hosts=list(hosts))

    for error, status in ((NotFound, 404), (SensitiveContent, 422), (ModelMissing, 503), (ValueError, 422)):

        def answer(_: Request, e: Exception, status: int = status) -> JSONResponse:
            return JSONResponse({"detail": str(e)}, status)

        app.add_exception_handler(error, answer)

    def space_for(needed: Role) -> Callable[..., Space]:
        def check(authorization: Annotated[str, Header()] = "") -> Space:
            scheme, _, token = authorization.partition(" ")
            access = tokens.check(smriti, token) if scheme.lower() == "bearer" else None
            if access is None:
                raise HTTPException(401, "Send a valid token: Authorization: Bearer ...", {"WWW-Authenticate": "Bearer"})
            if not access.allows(needed):
                raise HTTPException(403, f"This token has the role {access.role}; {needed} is needed")
            return smriti.space(access.namespace, access.agent)

        return check

    Reader = Annotated[Space, Depends(space_for(Role.READER))]
    Writer = Annotated[Space, Depends(space_for(Role.WRITER))]
    Owner = Annotated[Space, Depends(space_for(Role.OWNER))]

    @app.get("/v1/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "version": __version__, "schema_version": SCHEMA_VERSION}

    @app.post("/v1/memories", status_code=201)
    def remember(body: NewMemory, space: Writer) -> Stored:
        return space.remember(body)

    @app.post("/v1/memories/batch", status_code=201)
    def remember_many(body: Batch, space: Writer) -> list[Stored]:
        return space.remember_many(body.memories)

    @app.get("/v1/memories")
    def recent(
        space: Reader,
        key: str | None = None,
        category: Category | None = None,
        session: str | None = None,
        limit: Annotated[int, Query(ge=1, le=500)] = 50,
    ) -> list[Memory]:
        return [space.by_key(key)] if key else space.recent(category=category, session=session, limit=limit)

    @app.get("/v1/memories/{memory_id}")
    def get(memory_id: str, space: Reader) -> Memory:
        return space.get(memory_id)

    @app.get("/v1/memories/{memory_id}/versions")
    def versions(memory_id: str, space: Reader) -> list[Memory]:
        return space.versions(memory_id)

    @app.patch("/v1/memories/{memory_id}")
    def update(memory_id: str, body: Changes, space: Writer) -> Stored:
        return space.update(memory_id, **body.changes)

    @app.delete("/v1/memories/{memory_id}")
    def forget(memory_id: str, space: Writer) -> list[str]:
        return space.forget(memory_id)

    @app.post("/v1/memories/{memory_id}/verification")
    def verify(memory_id: str, body: Check, space: Writer) -> Memory:
        return space.verify(memory_id, body.status, at=body.at)

    @app.post("/v1/memories/{memory_id}/attempts", status_code=201)
    def attempt(memory_id: str, body: Attempt, space: Writer) -> ProcedureRecord:
        return space.record_attempt(memory_id, **body.model_dump())

    @app.post("/v1/procedures/search")
    def procedures(body: Task, space: Reader) -> list[ProcedureRecord]:
        return space.procedures(body.task, limit=body.limit)

    @app.post("/v1/search")
    def search(body: Search, space: Reader) -> SearchResult:
        return space.search(**body.model_dump())

    @app.post("/v1/context")
    def context(body: Pack, space: Reader) -> Context:
        return space.context(**body.model_dump())

    @app.get("/v1/timeline")
    def timeline(
        subject: str, space: Reader, relation: str | None = None, period: str | None = None, known_at: AwareDatetime | None = None
    ) -> list[Timeline]:
        return space.timeline(subject, relation, period=period, known_at=known_at)

    @app.get("/v1/conflicts")
    def conflicts(space: Reader) -> list[Conflict]:
        return space.conflicts()

    @app.get("/v1/related")
    def related(name: str, space: Reader, steps: Annotated[int, Query(ge=1, le=3)] = 1) -> list[Related]:
        return space.related(name, steps=steps)

    @app.delete("/v1/sessions/{session}")
    def end_session(session: str, space: Writer) -> dict[str, int]:
        return {"erased": space.end_session(session)}

    @app.post("/v1/consolidate")
    def consolidate(space: Writer) -> Consolidation:
        return space.consolidate()

    @app.get("/v1/stats")
    def stats(space: Reader) -> Stats:
        return space.stats()

    @app.get("/v1/audit")
    def audit(space: Owner, limit: Annotated[int, Query(ge=1, le=1000)] = 100) -> list[AuditEntry]:
        return space.audit(limit)

    @app.delete("/v1/namespace")
    def erase_namespace(space: Owner) -> dict[str, int]:
        return {"erased": space.erase_namespace()}

    return app
