"""The shapes that PRAMAAN takes in and gives out. The JSON contract version is SCHEMA_VERSION."""
from enum import Enum

from pydantic import BaseModel, Field

SCHEMA_VERSION = "1.0"


class Status(str, Enum):
    VERIFIED = "Verified"
    PARTIAL = "Partially Verified"
    CONTRADICTED = "Contradicted"
    CONFLICTING = "Conflicting Evidence"
    OUTDATED = "Outdated"
    UNVERIFIED = "Unverified"          # related evidence was found, but it does not settle the claim
    INSUFFICIENT = "Insufficient Evidence"  # nothing related was found


class Document(BaseModel):
    """One piece of evidence, such as a news story or an official notice."""
    text: str = Field(min_length=1, max_length=200_000)
    title: str = Field(default="", max_length=1000)
    url: str = Field(default="", max_length=2000)
    source: str = Field(default="", max_length=300)
    published: str | None = None  # ISO date. None when the source does not state one.


class Quantity(BaseModel):
    text: str
    value: float
    unit: str        # percent, bps, times, INR, USD, count, ...
    tolerance: float  # half of the last digit that was written


class Claim(BaseModel):
    text: str
    kind: str                 # fact, opinion, prediction or assumption
    check_worthy: float | None = None  # model score from 0 to 1. None when the model is not installed.
    needs_check: bool = False
    attributed_to: str | None = None
    entities: list[str] = []
    quantities: list[Quantity] = []
    dates: list[str] = []


class Evidence(BaseModel):
    text: str
    title: str
    url: str
    source: str
    source_type: str          # official, fact_checker, news, social or unknown
    published: str | None
    stance: str               # supports, contradicts or neutral
    stance_confidence: float  # how often the model is right at this score, not the chance that the claim is true
    relevance: float
    origin: int               # evidence with the same number is not independent
    notes: list[str] = []


class Result(BaseModel):
    schema_version: str = SCHEMA_VERSION
    claim: Claim
    status: Status
    explanation: str
    supporting: list[Evidence] = []
    contradicting: list[Evidence] = []
    related: list[Evidence] = []
    same_event: list[Evidence] = []  # reports of the same event that do not confirm every detail. They do not change the status.
    independent_support: int = 0
    independent_contradiction: int = 0
    confidence: float | None = None
    unresolved: list[str] = []
    method: list[str] = []
    checked_at: str
