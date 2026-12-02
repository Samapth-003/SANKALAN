"""Start the local SANKALAN web server and collector together."""
import argparse
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def port_number(value):
    try:
        port = int(value)
    except ValueError:
        port = 0
    if not 1 <= port <= 65535:
        raise argparse.ArgumentTypeError("choose a port between 1 and 65535")
    return port


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lan", action="store_true", help="listen on your home network for phone access")
    parser.add_argument("--port", type=port_number, default=8000, help="local HTTP port (default 8000)")
    args = parser.parse_args()
    host = "0.0.0.0" if args.lan else "127.0.0.1"

    # Interpret relative workbook and database locations consistently in both
    # children, even when the IDE starts the launcher in another directory.
    os.chdir(ROOT)
    from sankalan.db import initialize
    from sankalan.catalog import sync
    initialize()
    sync()
    processes = []
    try:
        # Uvicorn announces its URL only after it successfully binds the port.
        processes.append(subprocess.Popen([
            sys.executable, "-m", "uvicorn", "sankalan.app:app",
            "--host", host, "--port", str(args.port),
        ]))
        processes.append(subprocess.Popen([sys.executable, "-m", "sankalan.worker"]))
        while True:
            for process in processes:
                code = process.poll()
                if code is not None:
                    return code
            time.sleep(0.25)
    except KeyboardInterrupt:
        return 0
    finally:
        for process in processes:
            if process.poll() is None:
                process.terminate()
        for process in processes:
            try:
                process.wait(timeout=8)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()


if __name__ == "__main__":
    sys.exit(main())
