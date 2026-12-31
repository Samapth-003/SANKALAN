"""The SDK for a SMRITI service that runs as a separate program. It needs nothing beyond Python and pydantic."""

import json
import time
import uuid
from datetime import datetime
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

from pydantic import TypeAdapter

from .errors import NotFound, SmritiError
from .models import Conflict, Context, Memory, NewMemory, ProcedureRecord, SearchResult, Stored, Timeline, Verification


class Unavailable(SmritiError):
    """The service did not answer. The application should go on without memory."""


class Refused(SmritiError):
    """The service answered with an error."""

    def __init__(self, status: int, detail: str) -> None:
        super().__init__(f"{status}: {detail}")
        self.status = status


class _StayHere(HTTPRedirectHandler):
    def redirect_request(self, *args: Any, **kwargs: Any) -> None:
        return None  # the token must not follow a redirect to another place


class SmritiClient:
    """The same names as Space. Every write can be sent again safely, so a lost answer does not make a second memory."""

    def __init__(self, url: str = "http://127.0.0.1:8200", token: str = "", *, timeout: float = 30, tries: int = 3) -> None:
        parts = urlsplit(url)
        local = parts.hostname in ("127.0.0.1", "localhost", "::1")
        if parts.scheme != "https" and not (parts.scheme == "http" and local):
            raise ValueError("Use https for a service on another computer: the token and the memories would be readable")
        self._url, self._token, self._timeout, self._tries = url.rstrip("/"), token, timeout, max(1, tries)
        self._open = build_opener(_StayHere, *([ProxyHandler({})] if local else [])).open

    def _call(self, method: str, path: str, body: Any = None, **query: Any) -> Any:
        given = {k: v for k, v in query.items() if v is not None}
        url = f"{self._url}/v1/{path}" + (f"?{urlencode(given)}" if given else "")
        data = json.dumps(body).encode() if body is not None else None
        headers = {"Authorization": f"Bearer {self._token}", "Content-Type": "application/json"}
        if method == "POST" and data is None:
            data = b""
        for attempt in range(1, self._tries + 1):
            try:
                with self._open(Request(url, data, headers, method=method), timeout=self._timeout) as answer:  # noqa: S310
                    return json.load(answer)
            except HTTPError as error:
                with error:
                    text = error.read(10_000).decode("utf-8", "replace")
                if error.code in (502, 503, 504) and attempt < self._tries:
                    time.sleep(0.2 * 2**attempt)
                    continue
                try:
                    detail = str(json.loads(text)["detail"])
                except (ValueError, KeyError, TypeError):
                    detail = text[:300]
                if error.code == 404:
                    raise NotFound(detail) from None
                raise Refused(error.code, detail) from None
            except (URLError, TimeoutError, ConnectionError) as error:
                if attempt == self._tries:
                    raise Unavailable(f"SMRITI at {self._url} does not answer: {error}") from error
                time.sleep(0.2 * 2**attempt)
        raise AssertionError("not reached")

    def remember(self, memory: str | NewMemory, **fields: Any) -> Stored:
        if isinstance(memory, str):
            memory = NewMemory(content=memory, **fields)
        return self.remember_many([memory])[0]

    def remember_many(self, memories: list[NewMemory]) -> list[Stored]:
        """In parts of 200. A memory without a key gets a random one, so that a retry finds the first attempt."""
        ready = [m if m.key else m.model_copy(update={"key": f"auto:{uuid.uuid4().hex}"}) for m in memories]
        out: list[Stored] = []
        for start in range(0, len(ready), 200):
            body = {"memories": [m.model_dump(mode="json", exclude_unset=False) for m in ready[start : start + 200]]}
            out += TypeAdapter(list[Stored]).validate_python(self._call("POST", "memories/batch", body))
        return out

    def get(self, memory_id: str) -> Memory:
        return Memory.model_validate(self._call("GET", f"memories/{quote(memory_id, safe='')}"))

    def by_key(self, key: str) -> Memory:
        return Memory.model_validate(self._call("GET", "memories", key=key)[0])

    def verify(self, memory_id: str, status: Verification | str, *, at: datetime | None = None) -> Memory:
        body = {"status": Verification(status), "at": (at or datetime.now().astimezone()).isoformat()}
        return Memory.model_validate(self._call("POST", f"memories/{quote(memory_id, safe='')}/verification", body))

    def forget(self, memory_id: str) -> list[str]:
        return list(self._call("DELETE", f"memories/{quote(memory_id, safe='')}"))

    def search(self, query: str, **options: Any) -> SearchResult:
        return SearchResult.model_validate(self._call("POST", "search", _plain(query=query, **options)))

    def context(self, query: str, **options: Any) -> Context:
        return Context.model_validate(self._call("POST", "context", _plain(query=query, **options)))

    def timeline(
        self, subject: str, relation: str | None = None, *, period: str | None = None, known_at: datetime | None = None
    ) -> list[Timeline]:
        known = known_at.isoformat() if known_at else None
        found = self._call("GET", "timeline", subject=subject, relation=relation, period=period, known_at=known)
        return TypeAdapter(list[Timeline]).validate_python(found)

    def conflicts(self) -> list[Conflict]:
        return TypeAdapter(list[Conflict]).validate_python(self._call("GET", "conflicts"))

    def procedures(self, task: str, *, limit: int = 5) -> list[ProcedureRecord]:
        found = self._call("POST", "procedures/search", {"task": task, "limit": limit})
        return TypeAdapter(list[ProcedureRecord]).validate_python(found)

    def record_attempt(
        self,
        memory_id: str,
        succeeded: bool,
        *,
        failure: str | None = None,
        duration_ms: float | None = None,
        attempt_id: str | None = None,
    ) -> ProcedureRecord:
        body = {
            "succeeded": succeeded,
            "failure": failure,
            "duration_ms": duration_ms,
            "attempt_id": attempt_id or uuid.uuid4().hex,
        }
        return ProcedureRecord.model_validate(self._call("POST", f"memories/{quote(memory_id, safe='')}/attempts", body))


def _plain(**options: Any) -> dict[str, Any]:
    return {k: v.isoformat() if hasattr(v, "isoformat") else v for k, v in options.items() if v is not None}
