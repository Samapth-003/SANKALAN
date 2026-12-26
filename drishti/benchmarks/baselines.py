"""What DRISHTI is compared with: a few obvious rules, and the extractor that SANKALAN 2.0 uses today."""

import importlib
import sys
from pathlib import Path
from typing import Any

from drishti import urls
from drishti.document import Document, visible_text


def simple_article(document: Document) -> dict[str, str | None]:
    """The first h1, the first time element, and the author meta element."""
    root = document.root
    heading, time = next(root.iter("h1"), None), next(root.iter("time"), None)
    author = next((m.get("content") for m in root.iter("meta") if m.get("name") == "author"), None)
    return {
        "title": visible_text(heading) if heading is not None else None,
        "published": (time.get("datetime") or visible_text(time)) if time is not None else None,
        "author": author,
    }


def simple_listing(document: Document) -> list[dict[str, str | None]]:
    """Every link on the same website whose text has at least four words."""
    rows = {}
    for link in document.root.iter("a"):
        address = urls.join(document.url, link.get("href") or "")
        if address and urls.same_site(address, document.url) and len(visible_text(link).split()) >= 4:
            rows.setdefault(address, {"url": address, "title": visible_text(link), "published": None})
    return list(rows.values())


class Sankalan:
    """SANKALAN's own code, loaded from its folder (the one that holds the package "sankalan")."""

    def __init__(self, folder: Path) -> None:
        sys.path.insert(0, str(folder))
        self.code: Any = importlib.import_module("sankalan.extract")

    def article(self, document: Document) -> dict[str, str | None]:
        page = self.code.read_page(document.body, "text/html; charset=utf-8")
        _, published = self.code.article_details(page, self.code.zone_of(document.url))
        return {"title": None, "published": published, "author": None}

    def listing(self, document: Document) -> list[dict[str, str | None]]:
        page = self.code.read_page(document.body, "text/html; charset=utf-8")
        return list(self.code.headline_links(page, document.url))
