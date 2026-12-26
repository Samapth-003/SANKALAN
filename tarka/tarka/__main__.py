"""The command line: python -m tarka --help"""

import argparse
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

from .estimate import ModelsMissing
from .journal import Journal, read_prices
from .judge import NAMES, Tarka
from .links import add_to_page, from_sankalan
from .schemas import Judgement, Market, Story, Verdict

LIVE = "https://samapth-003.github.io/SANKALAN/state.json"


def show(j: Judgement) -> None:
    print(f"\n{j.verdict}: {j.title}\n  {j.reason}")
    if any(e.points for e in j.effects.values()):
        print("  Typical size, up or down: " + ", ".join(f"{NAMES[i]} {e.points:.0f} points" for i, e in j.effects.items()))
    print(f"  Acts on: {j.acts_on}")
    for s in j.statements:
        print(f"  [{s.kind}] {s.text}  ({s.basis})")
    for title, lines in (("Missing", j.missing), ("What could change this", j.could_change)):
        for line in lines:
            print(f"  {title}: {line}")


def main(arguments: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # the Windows console may use another alphabet
    p = argparse.ArgumentParser(prog="tarka", description="Judges which stories matter for NIFTY, Bank Nifty and SENSEX.")
    p.add_argument("--data", default=os.environ.get("TARKA_DATA", "data/tarka.db"), help="the journal file")
    sub = p.add_subparsers(dest="do", required=True)
    one = sub.add_parser("judge", help="judge one headline and show the whole reasoning")
    one.add_argument("title")
    one.add_argument("--vix", type=float)
    news = sub.add_parser("news", help="judge the stories that SANKALAN has now")
    news.add_argument("--state", default=LIVE, help="a state.json file or its address")
    news.add_argument("--json", action="store_true")
    page = sub.add_parser("page", help="add TARKA's text to view.json in a folder that SANKALAN wrote")
    page.add_argument("folder")
    prices = sub.add_parser("outcomes", help="add what the indices did, from a CSV file with date, index and close")
    prices.add_argument("file")
    sub.add_parser("score", help="show how the indices moved after each verdict")
    serve = sub.add_parser("serve", help="start the web service")
    serve.add_argument("--port", type=int, default=8300)
    a = p.parse_args(arguments)
    try:
        if a.do == "serve":
            import uvicorn

            from .server import create_app

            uvicorn.run(create_app(), host="127.0.0.1", port=a.port)
            return 0
        tarka = Tarka()
        if a.do == "judge":
            show(tarka.judge(Story(title=a.title), Market(vix=a.vix)))
        elif a.do == "page":
            print(add_to_page(a.folder, tarka))
        else:
            journal = Journal(a.data)
            if a.do == "news":
                if a.state.startswith("https://"):
                    with urllib.request.urlopen(a.state, timeout=30) as f:  # noqa: S310
                        state = json.load(f)
                else:
                    state = json.loads(Path(a.state).read_text("utf-8"))
                stories = from_sankalan(state)
                answers = tarka.judge_all(stories)
                for s, j in zip(stories, answers):
                    journal.record(s, j)
                if a.json:
                    print(json.dumps([j.model_dump(mode="json") for j in answers], ensure_ascii=False))
                else:
                    lead = [j for j in answers if j.verdict is Verdict.MATTERS]
                    watch = [j for j in answers if j.verdict is Verdict.WATCH]
                    print(f"{len(answers)} stories: {len(lead)} matter, {len(watch)} to watch, {len(answers) - len(lead) - len(watch)} left out.")
                    for j in sorted(lead, key=lambda j: -max(e.share_of_normal for e in j.effects.values())):
                        show(j)
            elif a.do == "outcomes":
                usual = {i: v["usual_move"] for i, v in tarka.numbers.market["indices"].items()}
                print(f"Outcomes added for {journal.add_outcomes(read_prices(a.file), usual)} judgements.")
            else:
                print(json.dumps(journal.score(), indent=1))
            journal.close()
    except (ModelsMissing, ValueError, OSError, KeyError) as error:
        what = "SANKALAN's news could not be read. Check the internet connection." if isinstance(error, urllib.error.URLError) else str(error)
        print(f"TARKA could not do this: {what}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
