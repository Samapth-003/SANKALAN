"""The command line. Results are JSON on standard output; messages go to standard error."""

import argparse
import json
import os
import sqlite3
import sys
import urllib.request
from collections.abc import Sequence
from datetime import date, datetime
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ValidationError

from . import __version__, adapters, tokens
from .engine import Smriti, Space
from .errors import SmritiError
from .models import Category, NewMemory, SearchResult, Source

_LOCAL = ("127.0.0.1", "localhost", "::1")


def _show(value: Any) -> None:
    def plain(v: Any) -> Any:
        return v.model_dump(mode="json") if isinstance(v, BaseModel) else v

    print(json.dumps([plain(v) for v in value] if isinstance(value, list) else plain(value), indent=1, ensure_ascii=False))


def _moment(text: str) -> datetime:
    when = datetime.fromisoformat(text)
    return when if when.tzinfo else when.astimezone()  # typed by a person: the time zone of this computer


def _load(place: str) -> Any:
    if place.startswith("https://"):
        with urllib.request.urlopen(place, timeout=60) as answer:  # noqa: S310 - https only, checked above
            return json.loads(answer.read(100_000_000))
    return json.loads(Path(place).read_text("utf-8"))


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="smriti", description="Memory for AI agents, in one file.")
    parser.add_argument("--version", action="version", version=__version__)
    parser.add_argument("--db", default=os.environ.get("SMRITI_DB", "data/smriti.db"), help="the memory file (%(default)s)")
    parser.add_argument("--namespace", default=os.environ.get("SMRITI_NAMESPACE", "default"))
    parser.add_argument("--agent", default=os.environ.get("SMRITI_AGENT", "default"))
    commands = parser.add_subparsers(dest="command", required=True)

    add = commands.add_parser("add", help="store a text")
    add.add_argument("text")
    add.add_argument("--category", choices=list(Category))
    add.add_argument("--key")
    add.add_argument("--source", default="")
    add.add_argument("--url", default="")
    add.add_argument("--published", type=_moment, help="for example 2026-12-26T09:15+05:30")

    for name, text in (("search", "find memories"), ("context", "find memories and pack them for a prompt")):
        find = commands.add_parser(name, help=text)
        find.add_argument("query")
        find.add_argument("--limit", type=int, default=5)
        find.add_argument("--as-of", type=date.fromisoformat, help="the day that the question is about")
        if name == "search":
            find.add_argument("--plain", action="store_true", help="short text instead of JSON")
        find.add_argument("--known-at", type=_moment, help="use only what was known at this moment")

    timeline = commands.add_parser("timeline", help="what was claimed about a subject, over time")
    timeline.add_argument("subject")
    timeline.add_argument("--relation")
    for name, text in (
        ("conflicts", "disagreements that nothing has settled"),
        ("consolidate", "sum up what independent sources agree on, and erase what expired"),
        ("reindex", "make missing vectors with the present model"),
        ("stats", "counts"),
        ("audit", "who did what"),
    ):
        commands.add_parser(name, help=text)
    forget = commands.add_parser("forget", help="erase a memory for good")
    forget.add_argument("id")
    load = commands.add_parser("import", help="load stories: a file, or an https address")
    load.add_argument("kind", choices=["sankalan", "drishti"])
    load.add_argument("place")

    collect = commands.add_parser("collect", help="read full articles with DRISHTI and store them")
    collect.add_argument("--stories", type=int, default=10, help="from each website")
    token = commands.add_parser("token", help="access to the web service")
    token.add_argument("action", choices=["create", "revoke", "list"])
    token.add_argument("--role", choices=list(tokens.Role), default="writer")
    serve = commands.add_parser("serve", help="start the web service")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8200)
    serve.add_argument("--allow-host", action="append", default=[], help="a name under which other computers reach it")
    serve.add_argument("--tls-cert")
    serve.add_argument("--tls-key")
    return parser


def _find(space: Space, args: argparse.Namespace) -> Any:
    return getattr(space, args.command)(args.query, limit=args.limit, as_of=args.as_of, known_at=args.known_at)


def _tell(result: SearchResult) -> None:
    for a in result.answers:
        about = f"{a.subject}, {a.relation.replace('_', ' ')}{f' for {a.period}' if a.period else ''}"
        print(f"{about}: {'not known for ' + a.asked_for if a.status == 'unknown' else ''}")
        for v in a.values:
            since = f" {'from' if v.start_stated else 'reported'} {v.valid_from}" if v.valid_from else ""
            until = f" until {v.valid_to}" if v.valid_to else ""
            print(f"  {v.value}{since}{until} [{v.verification}{', DISPUTED' if v.disputed else ''}]")
    for n, h in enumerate(result.hits, 1):
        day = f"{h.memory.source.published_at:%Y-%m-%d}" if h.memory.source.published_at else "no date"
        text = " ".join(h.memory.content.split())
        print(f"{n}. {text[:300]}{' …' if len(text) > 300 else ''}\n   {h.memory.source.name}, {day}, {h.memory.verification}")
    if not result.hits:
        print("Nothing about this is stored.")


def _import(space: Space, args: argparse.Namespace) -> dict[str, int]:
    data = _load(args.place)
    stored = adapters.save_drishti(space, data) if args.kind == "drishti" else space.remember_many(adapters.from_sankalan(data))
    counts = {"created": 0, "new_version": 0, "unchanged": 0}
    for s in stored:
        counts[s.outcome] += 1
    return counts


def _token(smriti: Smriti, args: argparse.Namespace) -> None:
    if args.action == "create":
        value = tokens.create(smriti, args.namespace, args.agent, args.role)
        print(f"Token for agent {args.agent!r} in {args.namespace!r}. It is shown only now:", file=sys.stderr)
        print(value)
    elif args.action == "revoke":
        if not tokens.revoke(smriti, args.namespace, args.agent):
            raise SmritiError("There is no such token")
    else:
        _show([vars(a) for a in tokens.listing(smriti)])


def _serve(smriti: Smriti, args: argparse.Namespace) -> None:
    try:
        import uvicorn

        from .server import create_app
    except ImportError as error:
        raise SmritiError(f'{error}. Install the service with: pip install "smriti-ai[server]"') from error
    if args.host not in _LOCAL and not (args.tls_cert and args.tls_key):
        raise SmritiError("Other computers may only connect with encryption: give --tls-cert and --tls-key")
    if not tokens.listing(smriti):
        print("No token exists yet, so every call will be refused. Make one with: smriti token create", file=sys.stderr)
    app = create_app(smriti, ("localhost", "127.0.0.1", *args.allow_host))
    uvicorn.run(app, host=args.host, port=args.port, ssl_certfile=args.tls_cert, ssl_keyfile=args.tls_key)


def main(argv: Sequence[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")  # a Windows console may use a code page without ₹
    args = _parser().parse_args(argv)
    try:
        with Smriti(args.db) as smriti:
            space = smriti.space(args.namespace, args.agent)
            if args.command == "add":
                source = Source(name=args.source, url=args.url, published_at=args.published)
                _show(space.remember(NewMemory(content=args.text, category=args.category, key=args.key, source=source)))
            elif args.command in ("search", "context"):
                found = _find(space, args)
                _tell(found) if getattr(args, "plain", False) else _show(found)
            elif args.command == "timeline":
                _show(space.timeline(args.subject, args.relation))
            elif args.command == "forget":
                _show(space.forget(args.id))
            elif args.command == "import":
                _show(_import(space, args))
            elif args.command == "collect":
                from .collect import collect

                _show([vars(c) for c in collect(space, stories=args.stories)])
            elif args.command == "token":
                _token(smriti, args)
            elif args.command == "serve":
                _serve(smriti, args)
            else:
                _show(getattr(space, args.command)())
        return 0
    except (SmritiError, ValidationError, ValueError, OSError, sqlite3.Error) as error:
        print(f"smriti: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
