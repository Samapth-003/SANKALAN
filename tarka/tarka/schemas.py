"""What TARKA takes in and gives out. The version of this contract is SCHEMA_VERSION."""

from datetime import datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field, field_validator

SCHEMA_VERSION = "1.0"


class Verdict(StrEnum):
    MATTERS = "Matters"
    WATCH = "Watch"
    NO = "Does not matter"
    CANNOT = "Cannot judge"


class Kind(StrEnum):
    FACT = "fact"  # established: from an official source, checked by PRAMAAN, or measured
    ASSUMPTION = "assumption"  # chosen by people, written in config/
    HYPOTHESIS = "hypothesis"  # may be true: a report that nobody has confirmed
    CONCLUSION = "conclusion"  # follows from the others by a rule


class Story(BaseModel):
    title: str = Field(min_length=1, max_length=1000)
    summary: str = Field(default="", max_length=20_000)
    id: str = Field(default="", max_length=2000)
    url: str = Field(default="", max_length=2000)
    source: str = Field(default="", max_length=300)
    published: datetime | None = None
    check: dict[str, Any] | None = Field(default=None, description="PRAMAAN's Result for the headline (contract 1.0)")

    @field_validator("title")
    @classmethod
    def not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("The title is empty")
        return value

    @field_validator("published")
    @classmethod
    def has_zone(cls, value: datetime | None) -> datetime | None:
        if value and value.tzinfo is None:
            raise ValueError("Give the time zone of `published`, such as 2026-12-26T09:00:00+05:30")
        return value

    @property
    def key(self) -> str:
        return self.id or self.url or self.title


class Market(BaseModel):
    """The state of the market now. Anything left out is taken from the last saved prices, and the answer says so."""

    levels: dict[str, float] = Field(default_factory=dict, description="Such as {'NIFTY': 25100}")
    vix: float | None = Field(default=None, gt=1, lt=200, description="India VIX. It gives the size of a normal session")

    @field_validator("levels")
    @classmethod
    def known(cls, value: dict[str, float]) -> dict[str, float]:
        if wrong := set(value) - {"NIFTY", "BANKNIFTY", "SENSEX"}:
            raise ValueError(f"Unknown index: {', '.join(sorted(wrong))}")
        if any(v <= 0 for v in value.values()):
            raise ValueError("A level must be above zero")
        return value


class Statement(BaseModel):
    kind: Kind
    text: str
    basis: str  # where it comes from: a rule, a file, a source


class Effect(BaseModel):
    """The typical size of a move, up or down, in the first session after such news. It is not a forecast of the direction.

    For news about a company: the move of the index through that company's own price move, whatever caused it.
    For news about the whole market: the extra move on top of a normal session.
    """

    share_of_normal: float
    points: float
    percent: float
    weight: float | None = None  # of the company in this index


class Check(BaseModel):
    name: str
    passed: bool
    detail: str = ""


class Judgement(BaseModel):
    schema_version: str = SCHEMA_VERSION
    story: str
    title: str
    verdict: Verdict
    if_true: bool  # the verdict holds only if the report is true
    reason: str
    topic: str | None
    leads: bool = True  # False when another story in the same batch is the main one on this topic
    same_topic_as: str | None = None
    form: str
    companies: list[str]
    market_events: list[str]
    company_events: list[str]
    effects: dict[str, Effect]
    acts_on: str
    direction: None = None  # never given: in the tests headlines did not tell up from down
    statements: list[Statement]
    missing: list[str]
    could_change: list[str]
    checks: list[Check]
    corrected: str | None = None
    rules: list[str]
    versions: dict[str, str]
    judged_at: datetime
