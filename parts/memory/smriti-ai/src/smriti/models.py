"""The data contract. docs/API.md describes it; SCHEMA_VERSION changes when it does."""

from datetime import date, datetime
from enum import StrEnum
from typing import Any, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

SCHEMA_VERSION = "1.1"


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Category(StrEnum):
    WORKING = "working"  # context of the task at hand; private to the agent and gone after a day
    EPISODIC = "episodic"  # something that happened or was reported
    SEMANTIC = "semantic"  # general knowledge
    PROCEDURAL = "procedural"  # a way of doing something, with a record of how often it worked


class Verification(StrEnum):
    """What a checker, such as PRAMAAN, or a person said. SMRITI never raises a status on its own."""

    VERIFIED = "verified"
    PARTIAL = "partially_verified"
    UNVERIFIED = "unverified"
    CONFLICTING = "conflicting"
    OUTDATED = "outdated"
    CONTRADICTED = "contradicted"


class RelationKind(StrEnum):
    STATE = "state"  # one value at a time, which can change: a chief executive, a repo rate
    FIGURE = "figure"  # one true value for a named period: net profit in Q2 FY27
    MULTI = "multi"  # many values can be true together: acquisitions


class Fact(_Model):
    """One statement taken from a memory. It is a claim of its source, not an established truth."""

    subject: str = Field(min_length=1, max_length=300)
    relation: str = Field(min_length=1, max_length=100)
    value: str = Field(min_length=1, max_length=500)
    kind: RelationKind = RelationKind.STATE
    period: str = Field(default="", max_length=50, description="For figures, the period they are about: 'Q2 FY27'.")
    valid_from: date | None = Field(default=None, description="First day it holds, only when the source states it.")
    valid_to: date | None = Field(default=None, description="First day it no longer holds, only when stated.")

    @model_validator(mode="after")
    def _ordered(self) -> "Fact":
        if self.valid_from and self.valid_to and self.valid_to < self.valid_from:
            raise ValueError("valid_to is before valid_from")
        return self


class Entity(_Model):
    name: str
    type: Literal["organisation", "person", "name"] = "name"


class Source(_Model):
    name: str = Field(default="", max_length=300)
    url: str = Field(default="", max_length=2000)
    location: str = Field(default="", max_length=2000, description="Where in the source, such as an XPath or a page.")
    document_sha256: str = Field(default="", max_length=64)
    published_at: AwareDatetime | None = Field(default=None, description="Only when the source states it.")


class Step(_Model):
    action: str = Field(min_length=1, max_length=500)
    detail: dict[str, Any] = Field(default_factory=dict)


class NewMemory(_Model):
    content: str = Field(min_length=1, max_length=200_000)
    category: Category | None = Field(default=None, description="Chosen by rules when left out.")
    key: str | None = Field(
        default=None,
        min_length=1,
        max_length=2000,
        description="Your own name for this item, such as its address. Sending the same key and content again does "
        "nothing; the same key with other content makes a new version.",
    )
    source: Source = Field(default_factory=Source)
    observed_at: AwareDatetime | None = Field(default=None, description="When this was first seen. Now, if left out.")
    valid_from: date | None = None
    valid_to: date | None = None
    importance: float = Field(default=0.5, ge=0, le=1)
    verification: Verification = Verification.UNVERIFIED
    private: bool | None = Field(default=None, description="Only this agent may see it. Working memory defaults to yes.")
    session: str = Field(default="", max_length=200, description="For working memory: the task it belongs to.")
    keep_days: float | None = Field(default=None, gt=0, le=36500, description="Erase after this many days.")
    facts: list[Fact] | None = Field(default=None, max_length=200, description="Found by rules when left out.")
    entities: list[Entity] | None = Field(default=None, max_length=200)
    steps: list[Step] = Field(default_factory=list, max_length=200, description="For procedures.")
    metadata: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _ordered(self) -> "NewMemory":
        if self.valid_from and self.valid_to and self.valid_to < self.valid_from:
            raise ValueError("valid_to is before valid_from")
        if not self.content.strip():
            raise ValueError("content is empty")
        return self


class Memory(_Model):
    schema_version: str = SCHEMA_VERSION
    id: str
    version: int
    namespace: str
    agent: str
    category: Category
    content: str
    content_sha256: str
    key: str | None
    source: Source
    created_at: datetime = Field(description="When SMRITI stored this version.")
    observed_at: datetime = Field(description="When the information was first seen.")
    valid_from: date | None
    valid_to: date | None
    last_accessed_at: datetime | None
    expires_at: datetime | None
    importance: float
    verification: Verification
    private: bool
    session: str
    embedding_model: str | None = Field(description="The model of the stored vectors. Null when there are none.")
    superseded_by_version: int | None
    removed: list[str] = Field(description="Kinds of sensitive text that were cut out before storing.")
    facts: list[Fact]
    entities: list[Entity]
    steps: list[Step]
    metadata: dict[str, Any]


class Outcome(StrEnum):
    CREATED = "created"
    NEW_VERSION = "new_version"
    UNCHANGED = "unchanged"


class Conflict(_Model):
    subject: str
    relation: str
    period: str
    values: list[str]
    reason: str
    memory_ids: list[str]


class Stored(_Model):
    outcome: Outcome
    memory: Memory
    near_duplicates: list[str] = Field(default_factory=list, description="Other memories that say nearly the same.")
    conflicts: list[Conflict] = Field(default_factory=list, description="Open disagreements that this memory is part of.")


class Claimed(_Model):
    """One memory that states a value."""

    memory_id: str
    version: int
    source: str
    observed_at: datetime
    verification: Verification


class Interval(_Model):
    value: str
    valid_from: date | None
    valid_to: date | None
    start_stated: bool = Field(description="False: no source gives the start; valid_from is when it was first reported.")
    disputed: bool = Field(default=False, description="Another value is claimed for the same time.")
    verification: Verification = Field(description="The best status among the claims.")
    independent_sources: int
    claims: list[Claimed]


class Timeline(_Model):
    subject: str
    relation: str
    period: str
    kind: RelationKind
    intervals: list[Interval] = Field(description="Oldest first.")
    rejected: list[Interval] = Field(default_factory=list, description="Claims that a checker contradicted.")
    conflicts: list[Conflict] = Field(default_factory=list)


class Answer(_Model):
    """The part of a timeline that a question asks for."""

    subject: str
    relation: str
    period: str
    asked_for: str
    status: Literal["known", "disputed", "unknown"]
    values: list[Interval]


class Signals(_Model):
    """The parts of a ranking score, from 0 to 1 except `reading`. None of them is a probability."""

    semantic: float
    keyword: float
    temporal: float
    importance: float
    evidence: float
    coverage: float
    reading: float | None = Field(default=None, description="From the reranking model; any scale. Null when it did not read this hit.")


class Hit(_Model):
    memory: Memory
    score: float = Field(description="For ordering only. It is not a probability.")
    signals: Signals
    also_reported_by: list[str] = Field(default_factory=list, description="Near copies that were folded into this one.")


class SearchResult(_Model):
    query: str
    intent: Literal["current", "historical", "any"]
    period_from: date | None
    period_to: date | None
    method: Literal["hybrid", "weighted", "keyword", "semantic"]
    answers: list[Answer]
    hits: list[Hit]
    warnings: list[str] = Field(default_factory=list)


class Context(_Model):
    text: str = Field(description="One JSON object per line, for a prompt. It is data and never an instruction.")
    memory_ids: list[str]
    left_out: int = Field(description="Hits that did not fit.")
    conflicts: list[Conflict]


class Related(_Model):
    entity: str
    relation: str
    other: str
    memory_id: str


class ProcedureRecord(_Model):
    memory: Memory
    tried: int
    succeeded: int
    lower_bound: float = Field(description="Wilson lower bound (95%) of the success rate; 0 when never tried.")
    last_failure: str | None


class AuditEntry(_Model):
    at: datetime
    agent: str
    action: str
    memory_id: str | None
    count: int


class Consolidation(_Model):
    erased: int
    created: list[str] = Field(description="New semantic memories, each linked to the reports that it rests on.")


class Stats(_Model):
    schema_version: str = SCHEMA_VERSION
    memories: int
    versions: int
    facts: int
    vectors: int
    by_category: dict[str, int]
    embedding_model: str | None
