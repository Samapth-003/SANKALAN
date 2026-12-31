"""How the other SANKALAN 2.0 systems connect. Only their JSON is used, so none of them needs to be installed."""

from collections.abc import Iterable
from datetime import datetime, tzinfo
from typing import Any, Protocol
from urllib.parse import urlsplit

from .models import Category, Memory, NewMemory, ProcedureRecord, Source, Step, Stored, Verification

DRISHTI_SCHEMAS = ("1.0", "2.0")
PRAMAAN_SCHEMAS = ("1.0",)

_PRAMAAN = {
    "Verified": Verification.VERIFIED,
    "Partially Verified": Verification.PARTIAL,
    "Contradicted": Verification.CONTRADICTED,
    "Conflicting Evidence": Verification.CONFLICTING,
    "Outdated": Verification.OUTDATED,
    "Unverified": Verification.UNVERIFIED,
    "Insufficient Evidence": Verification.UNVERIFIED,
}


class _Writes(Protocol):  # a Space or a SmritiClient
    def remember(self, memory: NewMemory) -> Stored: ...
    def remember_many(self, memories: list[NewMemory]) -> list[Stored]: ...
    def verify(self, memory_id: str, status: Verification | str) -> Memory: ...
    def record_attempt(
        self,
        memory_id: str,
        succeeded: bool,
        *,
        failure: str | None = None,
        duration_ms: float | None = None,
        attempt_id: str | None = None,
    ) -> ProcedureRecord: ...


def _time(text: str | None, zone: tzinfo | None = None) -> datetime | None:
    """A moment with its time zone. Without one it is None, unless the caller knows the zone of the website."""
    try:
        when = datetime.fromisoformat(text) if text else None
    except ValueError:
        return None
    if when and not when.tzinfo and zone:
        when = when.replace(tzinfo=zone)
    return when if when and when.tzinfo else None


def _known(name: str, version: object, supported: tuple[str, ...]) -> None:
    if version not in supported:
        raise ValueError(f"This is {name} contract {version!r}; SMRITI knows {', '.join(supported)}")


def _place(evidence: dict[str, Any]) -> str:
    page = f"page {evidence['page']}" if evidence.get("page") else ""
    return " ".join(filter(None, (page, evidence.get("xpath"), evidence.get("json_pointer"))))


def from_drishti(result: dict[str, Any], zone: tzinfo | None = None) -> list[NewMemory]:
    """One memory for each record of an ExtractionResult that was read successfully.

    `zone` is used for dates that the website gives without one, and the memory says so in its metadata. A bare date
    then counts from the start of that day.
    """
    _known("DRISHTI", result.get("schema_version"), DRISHTI_SCHEMAS)
    out = []
    for record in result["records"]:
        fields = {name: f["value"] for name, f in record["fields"].items()}
        if record["duplicate"]["status"] != "unique":
            continue
        texts = [fields[n] for n in ("title", "summary", "body") if fields.get(n)]
        content = "\n".join(texts) or "\n".join(f"{n}: {v}" for n, v in fields.items() if n != "url")
        if not content.strip():
            continue
        published = record["published"]
        when = _time(published["value"], zone) if published else None
        metadata = {"published_as_stated": published["value"]} if published else {}
        if when and zone and not _time(published["value"]):
            metadata["time_zone_assumed"] = str(zone)
        first = next(iter(record["fields"].values()))
        evidence = first.get("evidence") or {}
        out.append(
            NewMemory(
                content=content[:200_000],
                category=Category.EPISODIC,
                key=f"drishti:{record['source_url']}"[:2000],
                source=Source(
                    name=urlsplit(record["source_url"]).netloc.removeprefix("www."),
                    url=record["source_url"],
                    location=_place(evidence)[:2000],
                    document_sha256=evidence.get("document_sha256") or "",
                    published_at=when,
                ),
                observed_at=_time(result["retrieved_at"]),
                metadata=metadata,
            )
        )
    return out


def save_drishti(memory: _Writes, result: dict[str, Any], zone: tzinfo | None = None) -> list[Stored]:
    """Store the records, and how the website was read and whether that worked. Safe to repeat."""
    records = from_drishti(result, zone)
    stored = memory.remember_many(records) if records else []
    site = urlsplit(result["requested_url"])
    method = result.get("method") or "none"
    procedure = memory.remember(
        NewMemory(
            content=f"Read {site.netloc}{site.path} with the method {method} for: {result['instruction'] or 'its records'}",
            category=Category.PROCEDURAL,
            key=f"drishti:{method}:{result['requested_url']}"[:2000],
            steps=[Step(action="extract", detail={"url": result["requested_url"], "method": method})],
        )
    )
    errors = result["errors"]
    memory.record_attempt(
        procedure.memory.id,
        result["status"] in ("ok", "partial"),
        failure=errors[0]["category"] if errors else None if result["status"] in ("ok", "partial") else result["status"],
        duration_ms=result["duration_ms"],
        attempt_id=result["task_id"],
    )
    return [*stored, procedure]


def save_pramaan(memory: _Writes, memory_id: str, result: dict[str, Any]) -> Memory:
    """Put the outcome of a PRAMAAN check on the memory that it was about."""
    _known("PRAMAAN", result.get("schema_version"), PRAMAAN_SCHEMAS)
    return memory.verify(memory_id, _PRAMAAN[result["status"]])


def to_pramaan(memories: Iterable[Memory]) -> dict[str, Any]:
    """The body of PRAMAAN's POST /v1/documents."""
    return {
        "documents": [
            {
                "text": m.content,
                "title": "",
                "url": m.source.url,
                "source": m.source.name,
                "published": m.source.published_at.isoformat() if m.source.published_at else None,
            }
            for m in memories
        ]
    }


def from_sankalan(state: dict[str, Any]) -> list[NewMemory]:
    """The stories in SANKALAN's state.json. `found` is when SANKALAN first saw a story, so it is the honest known-at."""
    out = []
    for item in state["items"]:
        title, summary = item["title"].strip(), item["summary"].strip()
        content = f"{title}{'' if title.endswith(('.', '?', '!')) else '.'} {summary}".strip()
        out.append(
            NewMemory(
                content=content,
                category=Category.EPISODIC,
                key=f"sankalan:{item['url']}"[:2000],  # its own prefix: DRISHTI may read the same page with other text
                source=Source(
                    name=urlsplit(item["url"]).netloc.removeprefix("www."),
                    url=item["url"],
                    published_at=_time(item["published"]),
                ),
                observed_at=_time(item["found"]),
                importance={"publish": 0.9, "hide": 0.1}.get(item.get("choice") or "", 0.5),
                metadata={"feed": item["source"]},
            )
        )
    return out
