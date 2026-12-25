"""Start SANKALAN 2.0:  python3 run.py"""
import argparse
import json
import logging
import os
import signal
import sys
import tempfile
import threading
from pathlib import Path

from sample import sites
from sankalan.server import App, clean_settings, make_server
from sankalan.store import Store

HERE = Path(__file__).resolve().parent
SHORTEST_PASSWORD = 12


def main():
    env = os.environ.get
    parser = argparse.ArgumentParser(description="News that affects your team, checked and in one place.")
    parser.add_argument("--port", type=int, default=int(env("PORT") or 8000))
    parser.add_argument("--host", default="127.0.0.1", help="0.0.0.0 lets other computers connect")
    parser.add_argument("--allow-host", action="append", default=[], help="name or IP that others use to open the app")
    parser.add_argument("--data", default=env("SANKALAN_DATA") or str(HERE / "data" / "sankalan.db"), help="where to keep the data")
    parser.add_argument("--sample", action="store_true", help="try the app with made-up stories, without the internet")
    args = parser.parse_args()
    logging.basicConfig(level=logging.WARNING)

    password = env("SANKALAN_PASSWORD") or ""
    if (password or args.host not in ("127.0.0.1", "localhost", "::1")) and len(password) < SHORTEST_PASSWORD:
        sys.exit(f"Set SANKALAN_PASSWORD to a password of at least {SHORTEST_PASSWORD} characters. "
                 "Without it, anyone who finds the app could open it.")
    # Render and Railway say which address they gave the app; add your own domain to SANKALAN_HOSTS.
    given = ",".join(env(n) or "" for n in ("SANKALAN_HOSTS", "RENDER_EXTERNAL_HOSTNAME", "RAILWAY_PUBLIC_DOMAIN"))
    hosts = args.allow_host + [h.strip().lower() for h in given.split(",") if h.strip()]

    defaults = clean_settings(json.loads((HERE / "defaults.json").read_text("utf-8")))
    note = None
    if args.sample:
        os.environ["SANKALAN_ALLOW_PRIVATE"] = "1"
        defaults = clean_settings(sites.settings(sites.start(), json.loads((HERE / "sample" / "topics.json").read_text("utf-8"))))
        args.data = str(Path(tempfile.mkdtemp()) / "sample.db")
        note = "These websites and stories are made up, to show how the app works."
    app = App(Store(args.data, {**defaults, "guesses": True}), note, password)
    server = make_server(app, args.host, args.port, hosts)
    threading.Thread(target=app.run_timer, daemon=True).start()
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))  # how hosting services stop an app
    print(f"SANKALAN 2.0 is running. Open http://localhost:{args.port}  (Ctrl+C stops it)", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")


if __name__ == "__main__":
    main()
