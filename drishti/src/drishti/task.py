"""Turn an instruction into a list of fields. Rules only: the same words always give the same task."""

import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Mode = Literal["auto", "list", "single"]

#: Fields with a known meaning. Any other wording is looked up as a label on the page ("Face value: 10").
KNOWN: dict[str, tuple[str, ...]] = {
    "title": ("title", "headline", "heading", "news", "story", "article", "article title", "press release"),
    "url": ("url", "link", "address", "web address"),
    "published": (
        "published", "date", "publication date", "publish date", "published date", "time", "timestamp",
        "publication time", "publishing date", "date and time", "release date",
    ),
    "summary": ("summary", "description", "short description", "abstract", "excerpt"),
    "author": ("author", "writer", "byline", "reporter", "journalist"),
    "body": ("body", "text", "full text", "article text", "content", "full article", "article body"),
}  # fmt: skip
DEFAULT_FIELDS = ("title", "url", "published", "summary")

_WORDS = {word: name for name, words in KNOWN.items() for word in words}
_COMMAND = re.compile(
    r"^(?:please|can you|could you|kindly|i want|i need|get|extract|find|fetch|give|show|list|collect|read|return|tell|"
    r"me|us|all|the|every|each|any|of|a|an|its|their|for|from|this|that|page|website|site|latest|newest|recent|top|"
    r"first|new|names?\s+of|what\s+is|what\s+are|and|with|\d+|(?:news|story|article)(?=\s+\w))\b\s*",
    re.IGNORECASE,
)
_TAIL = re.compile(
    r"\s+(?:(?:for|of|from|on|in|to)\s+)?(?:(?:the|this|that|each|every|all)\s+)*"
    r"(?:page|website|site|article|story|item|news|order|notice|document|release|filing|report|circular|pdf)s?$",
    re.IGNORECASE,
)
_TOPIC = re.compile(r"\b(?:about|related to|regarding|concerning|mentioning)\s+([^,.;]+)", re.IGNORECASE)
_SINCE = re.compile(r"\b(?:since|after|before|between|today|yesterday|this week|last \w+)\b[^,.;]*", re.IGNORECASE)
_COUNT = re.compile(r"\b(?:latest|first|top|newest|last|recent)\s+(\d{1,3})\b|\b(\d{1,3})\s+(?:\w+\s+)?"
                    r"(?:headlines|stories|articles|news|items|links|titles|releases)\b", re.IGNORECASE)  # fmt: skip
_MANY = re.compile(
    r"\b(?:headlines|titles|stories|articles|links|items|press releases|list|every|latest \d+)\b",
    re.IGNORECASE,
)
_ONE = re.compile(r"\b(?:this|the) (?:article|story|press release)\b(?!s)|\bfull (?:text|article)\b", re.IGNORECASE)


class TaskSpec(BaseModel):
    """What to look for. It can also be written by hand and passed to Drishti.run."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    fields: tuple[str, ...] = Field(default=DEFAULT_FIELDS, min_length=1, max_length=20)
    mode: Mode = "auto"
    limit: int | None = Field(default=None, gt=0)
    notes: tuple[str, ...] = Field(default=(), description="Parts of the instruction that were not acted on.")


def _singular(word: str) -> str:
    if word.endswith("ies") and len(word) > 4:
        return word[:-3] + "y"
    return word[:-1] if word.endswith("s") and not word.endswith("ss") else word


def _known(phrase: str) -> str | None:
    *start, last = phrase.lower().split(" ")
    return _WORDS.get(phrase.lower()) or _WORDS.get(" ".join([*start, _singular(last)]))


def interpret(instruction: str) -> TaskSpec:
    text = re.sub(r"\s+", " ", instruction).strip()[:2000]
    if not text:
        return TaskSpec()
    notes: list[str] = []
    for pattern, kind in ((_SINCE, "period"), (_TOPIC, "topic")):
        for found in pattern.finditer(text):
            notes.append(f'DRISHTI does not filter by {kind}, so "{found.group(0).strip()}" was not applied')
        text = pattern.sub(" ", text)
    count = _COUNT.search(text)
    limit = int(count.group(1) or count.group(2)) if count else None
    mode: Mode = "list" if _MANY.search(text) else "single" if _ONE.search(text) else "auto"

    fields: list[str] = []
    for part in re.split(r"[,;:.\n]|\band\b|\bwith\b|\bas well as\b|\bplus\b|&", text, flags=re.IGNORECASE):
        phrase = part.strip(" ?!'\"")
        name = _known(phrase)
        while not name and phrase and (shorter := _COMMAND.sub("", phrase, count=1).strip()) != phrase:
            phrase = shorter
            name = _known(phrase)
        if not name and phrase:
            phrase = _TAIL.sub("", phrase).strip()
            name = _known(phrase)
        if not name and phrase:
            words = phrase.split()
            if len(words) > 6:
                notes.append(f'"{phrase}" was not understood as a field')
                continue
            name = phrase.lower()
        if name and name not in fields:
            fields.append(name)
    if not fields:
        fields = list(DEFAULT_FIELDS)
        notes.append("No field was recognised, so the usual ones were used: " + ", ".join(DEFAULT_FIELDS))
    elif mode == "list" and "url" not in fields and set(fields) <= KNOWN.keys():
        fields.append("url")
    return TaskSpec(fields=tuple(fields[:20]), mode=mode, limit=limit or None, notes=tuple(notes))
