"""The command line: drishti extract, drishti plan and drishti check."""

import argparse
import json
import logging
import sys
from collections.abc import Sequence
from pathlib import Path

from pydantic import ValidationError

from . import __version__
from .config import Settings
from .engine import Drishti
from .errors import DrishtiError
from .fetch import Budget
from .models import ExtractionResult, Status
from .task import interpret

EXIT = {Status.OK: 0, Status.PARTIAL: 0, Status.MISSING: 3, Status.BLOCKED: 4, Status.FAILED: 5}
_STANDARD = set(vars(logging.makeLogRecord({}))) | {"message", "asctime", "taskName"}


class JsonLines(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        line = {"time": self.formatTime(record), "level": record.levelname, "event": record.getMessage()}
        line |= {k: v for k, v in vars(record).items() if k not in _STANDARD}
        return json.dumps(line, ensure_ascii=False, default=str)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="drishti", description="Structured results from web pages, with evidence.")
    parser.add_argument("--version", action="version", version=f"drishti {__version__}")
    commands = parser.add_subparsers(dest="command", required=True)

    run = commands.add_parser("extract", help="read a page or feed and return structured results")
    run.add_argument("url")
    run.add_argument(
        "-i", "--instruction", default="", help='what to look for, such as "latest 10 headlines with dates"'
    )
    run.add_argument("--details", type=int, default=0, metavar="N", help="open up to N listed stories to fill in gaps")
    run.add_argument("--no-feeds", action="store_true", help="read the page itself, even when it announces a feed")
    run.add_argument(
        "--browser", choices=("auto", "never", "always"), help="build the page with JavaScript (auto: only when needed)"
    )
    run.add_argument("--format", choices=("json", "text"), default="json")
    run.add_argument("-o", "--output", type=Path, help="write to this new file in place of the screen")
    run.add_argument("-v", "--verbose", action="store_true", help="log every step as JSON lines to stderr")

    plan = commands.add_parser("plan", help="show how an instruction is understood, without using the network")
    plan.add_argument("instruction")

    check = commands.add_parser("check", help="say whether a website lets programs read an address")
    check.add_argument("url")
    return parser


def as_text(result: ExtractionResult) -> str:
    lines = [f"{result.status.value}: {len(result.records)} records from {result.final_url or result.requested_url}"]
    for record in result.records:
        title = record.fields.get("title")
        date = record.published.value if record.published else "no date stated"
        lines.append(f"\n- {title.value if title else record.source_url}\n  {date} | {record.source_url}")
        lines += [f"  {k}: {v.value[:300]}" for k, v in record.fields.items() if k not in ("title", "url")]
        lines += [f"  {m.field}: missing. {m.reason}" for m in record.missing]
        if record.duplicate.of is not None:
            lines.append(f"  same as number {record.duplicate.of + 1}")
    lines += [f"\n{m.field}: missing. {m.reason}" for m in result.missing]
    lines += [f"\nError ({e.category.value}): {e.message}" for e in result.errors]
    lines += [f"\nNote: {w}" for w in result.warnings]
    return "\n".join(lines)


def main(argv: Sequence[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")  # the Windows console may default to another one
    args = _parser().parse_args(argv)
    if args.command == "plan":
        print(interpret(args.instruction).model_dump_json(indent=2))
        return 0
    try:
        settings = Settings.from_env()
    except ValidationError as err:
        print(f"A DRISHTI_ setting is not valid: {err}", file=sys.stderr)
        return 2
    if getattr(args, "browser", None):
        settings = settings.model_copy(update={"browser": args.browser})
    with Drishti(settings) as engine:
        if args.command == "check":
            try:
                allowed = engine.fetcher.allowed(args.url, Budget(settings))
            except DrishtiError as err:
                print(f"{err.category.value}: {err.message}")
                return 5
            print("allowed" if allowed else "not allowed by robots.txt")
            return 0 if allowed else 4
        if args.output and args.output.exists():
            print(f"{args.output} already exists, and is not overwritten", file=sys.stderr)
            return 2
        if args.verbose:
            handler = logging.StreamHandler()
            handler.setFormatter(JsonLines())
            logger = logging.getLogger("drishti")
            logger.addHandler(handler)
            logger.setLevel(logging.INFO)
        result = engine.extract(args.url, args.instruction, details=max(0, args.details), use_feeds=not args.no_feeds)
    text = result.model_dump_json(indent=2) if args.format == "json" else as_text(result)
    if args.output:
        args.output.write_text(text + "\n", encoding="utf-8")
    else:
        print(text)
    return EXIT[result.status]


if __name__ == "__main__":
    sys.exit(main())
