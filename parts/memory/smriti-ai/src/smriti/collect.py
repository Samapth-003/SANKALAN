"""Read full articles with DRISHTI and keep them. DRISHTI is optional: only this file imports it."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

from .adapters import save_drishti
from .engine import Space
from .errors import NotFound, SmritiError
from .models import Outcome

INDIA = "Asia/Kolkata"


@dataclass(frozen=True)
class Site:
    name: str
    url: str
    zone: str | None = None  # for dates that the website gives without a time zone


SITES = (  # official sources and a fact checker that allow DRISHTI
    Site("RBI", "https://rbi.org.in/pressreleases_rss.xml", INDIA),
    Site("SEBI", "https://www.sebi.gov.in/sebirss.xml", INDIA),
    Site("Alt News", "https://www.altnews.in/feed/"),
    Site("Federal Reserve", "https://www.federalreserve.gov/feeds/press_all.xml"),
    Site("ECB", "https://www.ecb.europa.eu/rss/press.html"),
)


@dataclass(frozen=True)
class Collected:
    site: str
    status: str
    stories: int
    with_text: int
    new: int
    facts: int
    note: str = ""


def _read(site: Site, stories: int) -> dict[str, Any]:
    from drishti import Drishti, TaskSpec

    task = TaskSpec(fields=("title", "url", "published", "body"), mode="list", limit=stories)
    with Drishti() as engine:
        result: dict[str, Any] = engine.run(site.url, task, instruction="latest stories with full text", details=stories).model_dump(
            mode="json"
        )
        return result


def skip_reason(space: Space, site: Site) -> str:
    """Experience from earlier runs: a website that has never answered in three tries is left alone."""
    try:
        failed = space.by_key(f"drishti:none:{site.url}"[:2000])
    except NotFound:
        return ""
    host = urlsplit(site.url).netloc
    records = [r for r in space.procedures(f"read {host} latest stories with full text", limit=20) if site.url in str(r.memory.steps)]
    tried, worked = sum(r.tried for r in records), sum(r.succeeded for r in records)
    return f"skipped: it failed {tried} times and never worked ({failed.id})" if tried >= 3 and not worked else ""


def collect(space: Space, sites: tuple[Site, ...] = SITES, stories: int = 10) -> list[Collected]:
    try:
        import drishti  # noqa: F401
    except ImportError as error:
        raise SmritiError(
            "DRISHTI is not installed. Install the folder drishti of the SANKALAN repository: pip install ./drishti"
        ) from error
    out = [Collected(s.name, "skipped", 0, 0, 0, 0, reason) for s in sites if (reason := skip_reason(space, s))]
    skipped = {c.site for c in out}
    wanted = [s for s in sites if s.name not in skipped]
    with ThreadPoolExecutor(max(1, len(wanted))) as pool:  # each website is read slowly, but not one after another
        for site, result in zip(wanted, pool.map(lambda s: _read(s, stories), wanted), strict=True):
            stored = save_drishti(space, result, zone=ZoneInfo(site.zone) if site.zone else None)
            news = stored[:-1]  # the last one is the way of reading
            out.append(
                Collected(
                    site=site.name,
                    status=result["status"],
                    stories=len(news),
                    with_text=sum("body" in r["fields"] for r in result["records"]),
                    new=sum(s.outcome is not Outcome.UNCHANGED for s in news),
                    facts=sum(len(s.memory.facts) for s in news),
                    note=result["errors"][0]["message"] if result["errors"] else "",
                )
            )
    return out
