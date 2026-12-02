"""Check the actual local launcher, including an occupied port and a fresh database."""
import json
import os
import signal
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]


def launch(port, env, log):
    if os.name == "nt":
        command = [os.environ["COMSPEC"], "/d", "/c", "run.cmd"]
    else:
        command = [sys.executable, str(ROOT / "start.py")]
    return subprocess.Popen(command + ["--port", str(port)], cwd=ROOT, env=env,
                            stdout=log, stderr=subprocess.STDOUT, start_new_session=os.name != "nt")


def stop(process):
    if process.poll() is not None:
        return
    if os.name == "nt":
        # cmd.exe is the outermost of the launcher, web and worker processes.
        subprocess.run(["taskkill", "/pid", str(process.pid), "/t", "/f"], check=False)
    else:
        process.send_signal(signal.SIGINT)
    try:
        process.wait(timeout=15)
    except subprocess.TimeoutExpired:
        if os.name != "nt":
            os.killpg(process.pid, signal.SIGKILL)
        else:
            process.kill()
        process.wait(timeout=10)


def check(folder):
    log_path = folder / "launcher.log"
    env = dict(os.environ, SQLITE_PATH=str(folder / "news.sqlite3"), DATABASE_URL="", RENDER="",
               APP_PASSWORD="", APP_EMAIL="", HTTP_PROXY="http://127.0.0.1:1",
               HTTPS_PROXY="http://127.0.0.1:1", NO_PROXY="localhost,127.0.0.1")
    with socket.socket() as occupied, log_path.open("wb") as log:
        occupied.bind(("127.0.0.1", 0))
        occupied.listen()
        port = occupied.getsockname()[1]
        process = launch(port, env, log)
        try:
            assert process.wait(timeout=90) != 0, "The occupied port should prevent launch"
        finally:
            stop(process)
    output = log_path.read_text(errors="replace")
    assert "SANKALAN is available" not in output and "Uvicorn running on" not in output
    assert "bind" in output.lower() or "address already" in output.lower(), output

    with log_path.open("wb") as log:
        process = launch(port, env, log)
        try:
            base = f"http://127.0.0.1:{port}"
            deadline = time.monotonic() + 90
            while time.monotonic() < deadline:
                if process.poll() is not None:
                    raise RuntimeError(log_path.read_text(errors="replace"))
                try:
                    with urlopen(base + "/api/status", timeout=2) as response:
                        status = json.load(response)
                    if status["worker"] == "running" and status["books"] == 7:
                        break
                except (URLError, TimeoutError):
                    pass
                time.sleep(0.25)
            else:
                raise TimeoutError(log_path.read_text(errors="replace"))
            with urlopen(base + "/healthz", timeout=3) as response:
                assert json.load(response)["ok"]
            with urlopen(base + "/Sankalan.html", timeout=3) as response:
                assert response.read() == (ROOT / "web" / "Sankalan.html").read_bytes()
            assert (folder / "news.sqlite3").is_file()
        finally:
            stop(process)
    print("Verified occupied-port error, web startup, worker heartbeat, 7 workbooks, SQLite database and original HTML.")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder:
        check(Path(folder))
