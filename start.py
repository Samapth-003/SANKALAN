"""One-command local startup for Windows, macOS and Linux."""
import subprocess
import sys
from pathlib import Path
import argparse
import os
import time

root=Path(__file__).resolve().parent

def main():
    parser = argparse.ArgumentParser(description="Start the SANKALAN web app and collector")
    parser.add_argument("--lan", action="store_true", help="Listen on your home network for phone access")
    args = parser.parse_args()
    host = "0.0.0.0" if args.lan else "127.0.0.1"
    from sankalan.db import initialize
    from sankalan.catalog import sync
    os.chdir(root)
    initialize()
    sync()
    procs=[]
    try:
        procs.append(subprocess.Popen([sys.executable,"-m","uvicorn","sankalan.app:app","--host",host,"--port","8000"]))
        procs.append(subprocess.Popen([sys.executable,"-m","sankalan.worker"]))
        print("SANKALAN is available at http://127.0.0.1:8000",flush=True)
        while all(p.poll() is None for p in procs):
            time.sleep(.5)
        return next((p.returncode for p in procs if p.returncode is not None),0)
    except KeyboardInterrupt:
        return 0
    finally:
        for p in procs:
            if p.poll() is None: p.terminate()
        for p in procs:
            try:p.wait(timeout=8)
            except subprocess.TimeoutExpired:
                p.kill()
                p.wait()
if __name__=="__main__":
    sys.exit(main())

