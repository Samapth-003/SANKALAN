"""Command line: python -m pramaan --help"""
import argparse
import json
import os
import sqlite3
import sys

from . import __version__, feed
from .models import ModelMissing


def show(result):
    print(f"\n{result.status.value.upper()}: {result.claim.text}\n  {result.explanation}")
    for name, items in (("For", result.supporting), ("Against", result.contradicting), ("Related", result.related[:2])):
        for e in items:
            sure = "" if e.stance == "neutral" else f", model confidence {e.stance_confidence:.0%}"
            print(f"  {name}: {e.source or 'unnamed source'} ({e.source_type}{sure}), {(e.published or 'no date')[:10]}\n    {e.text[:220]}\n    {e.url}")
    for note in result.unresolved[:6]:
        print("  Note:", note)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="pramaan", description="Checks claims against evidence.")
    parser.add_argument("--version", action="version", version=__version__)
    parser.add_argument("--db", default=None, help="database file (default data/pramaan.db)")
    commands = parser.add_subparsers(dest="command", required=True)
    c = commands.add_parser("check", help="check one claim")
    c.add_argument("claim")
    c.add_argument("--json", action="store_true")
    c = commands.add_parser("check-text", help="check every statement in a text file")
    c.add_argument("file")
    c.add_argument("--json", action="store_true")
    c = commands.add_parser("claims", help="list the claims in a text file without checking them")
    c.add_argument("file")
    c = commands.add_parser("add", help="add a text file as evidence")
    c.add_argument("file")
    for name in ("title", "url", "source", "published"):
        c.add_argument("--" + name, default="" if name != "published" else None)
    c = commands.add_parser("import-sankalan", help="add the stories that SANKALAN has collected")
    c.add_argument("place", nargs="?", default=feed.LIVE)
    commands.add_parser("history", help="show the last checks")
    c = commands.add_parser("serve", help="start the API")
    c.add_argument("--host", default="127.0.0.1")
    c.add_argument("--port", type=int, default=8100)
    args = parser.parse_args(argv)

    from .memory import DEFAULT, Memory
    from .verify import Pramaan
    if args.command == "serve":
        import uvicorn

        from .server import create_app
        local = args.host in ("127.0.0.1", "localhost")
        if not local and len(os.environ.get("PRAMAAN_API_KEY", "")) < 16:
            return "Set PRAMAAN_API_KEY to 16 characters or more before opening PRAMAAN to other computers."
        app = create_app(Memory(args.db or DEFAULT), hosts=("localhost", "127.0.0.1") if local else ("*",))
        print(f"PRAMAAN is running. Open http://localhost:{args.port}/docs")
        uvicorn.run(app, host=args.host, port=args.port, log_level="warning")
        return 0
    if args.command == "claims":
        from .claims import extract_claims
        with open(args.file, encoding="utf-8") as f:
            for claim in extract_claims(f.read()):
                print(f"{'CHECK' if claim.needs_check else '     '}  {claim.kind:<10}  {claim.text}")
        return 0
    engine = Pramaan(Memory(args.db or DEFAULT))
    if args.command == "check":
        results = [engine.check(args.claim)]
    elif args.command == "check-text":
        with open(args.file, encoding="utf-8") as f:
            results = engine.check_text(f.read())
    elif args.command == "add":
        with open(args.file, encoding="utf-8") as f:
            print(engine.memory.add([{"text": f.read(), "title": args.title, "url": args.url, "source": args.source, "published": args.published}]))
        return 0
    elif args.command == "import-sankalan":
        print(engine.memory.add(feed.stories(args.place)))
        return 0
    else:
        for r in engine.memory.history(20):
            print(f"{r['checked_at'][:16]}  {r['status']:<22}  {r['claim']['text']}")
        return 0
    if args.json:
        print(json.dumps([r.model_dump(mode="json") for r in results], indent=1, ensure_ascii=False))
    else:
        for r in results:
            show(r)
    return 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # the rupee sign on older Windows consoles
    try:
        sys.exit(main())
    except ModelMissing as error:
        sys.exit(str(error))
    except sqlite3.Error as error:
        sys.exit(f"The database could not be used: {error}")
    except (OSError, ValueError) as error:
        sys.exit(f"That did not work: {error}")
