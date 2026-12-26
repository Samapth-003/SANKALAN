"""A small website on this computer. Tests that download use it, and never the internet."""

import threading
import time
from collections.abc import Callable, Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from drishti import Drishti, Settings
from drishti.document import Document
from drishti.fetch import Page
from drishti.models import utc_now

FIXTURES = Path(__file__).parent / "fixtures"


class Site:
    """Answers with what a test puts in it, and remembers what was asked."""

    def __init__(self) -> None:
        self.pages: dict[str, Callable[[], tuple[int, dict[str, str], bytes]]] = {}
        self.asked: list[str] = []
        self.headers: list[dict[str, str]] = []
        site = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self) -> None:
                site.asked.append(self.path)
                site.headers.append({k.lower(): v for k, v in self.headers.items()})
                answer = site.pages.get(self.path)
                status, headers, body = answer() if answer else (404, {}, b"")
                self.send_response(status)
                for name, value in headers.items():
                    self.send_header(name, value)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                try:
                    if site.slow:
                        for i in range(0, len(body), 64):
                            self.wfile.write(body[i : i + 64])
                            self.wfile.flush()
                            time.sleep(0.05)
                    else:
                        self.wfile.write(body)
                except OSError:
                    pass  # the client stopped reading, which some tests are about

            def log_message(self, *args: object) -> None:
                pass

        self.slow = False
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.port = self.server.server_port
        self.url = f"http://127.0.0.1:{self.port}"
        threading.Thread(target=self.server.serve_forever, args=(0.01,), daemon=True).start()

    def add(
        self, path: str, body: str | bytes, kind: str = "text/html; charset=utf-8", status: int = 200, **headers: str
    ):
        data = body.encode() if isinstance(body, str) else body
        names = {"Content-Type": kind} | {k.replace("_", "-"): v for k, v in headers.items()}
        self.pages[path] = lambda: (status, names, data)

    def add_file(self, path: str, name: str, kind: str = "text/html; charset=utf-8") -> None:
        text = (FIXTURES / name).read_text(encoding="utf-8").replace("https://news.example", self.url)
        self.add(path, text, kind)


@pytest.fixture
def site() -> Iterator[Site]:
    site = Site()
    yield site
    site.server.shutdown()
    site.server.server_close()


@pytest.fixture
def settings(site: Site) -> Settings:
    return Settings(
        allow_private_network=True,
        allowed_ports=frozenset({site.port}),
        host_interval=0,
        backoff_base=0,
        request_timeout=5,
        browser="never",
    )


@pytest.fixture
def engine(settings: Settings) -> Iterator[Drishti]:
    with Drishti(settings) as engine:
        yield engine


def make_document(body: str | bytes, url: str = "https://news.example/story", kind: str = "text/html") -> Document:
    data = body.encode() if isinstance(body, str) else body
    return Document.from_page(Page(url, url, 200, kind, data, utc_now()))
