"""Dated market reference observations from official publishers, not live quotes."""
from __future__ import annotations

import logging
import math
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, datetime
from threading import Lock, Thread
from time import monotonic
from typing import Callable, NamedTuple
from urllib.request import HTTPRedirectHandler, Request, build_opener
from zoneinfo import ZoneInfo

from lxml import etree, html

TRADINGVIEW_BRENT = "https://www.tradingview.com/symbols/ICEEUR-BRN1%21/"
ICE_BRENT = "https://www.ice.com/products/219/Brent-Crude-Futures/data"
TREASURY_XML = (
    "https://home.treasury.gov/resource-center/data-chart-center/interest-rates/"
    "current-month/par-yield-curve/xml/current-month.xml"
)
ATOM = "http://www.w3.org/2005/Atom"
ODATA = "http://schemas.microsoft.com/ado/2007/08/dataservices"
ODATA_META = "http://schemas.microsoft.com/ado/2007/08/dataservices/metadata"
FED = "https://www.federalreserve.gov/releases/h10/hist/dat00_in.htm"
H15 = "https://www.federalreserve.gov/releases/h15/"
YIELDS = {f"{n}-year": f"treasury{n}y" for n in (1, 2, 3, 5, 10)}
# Cadence is in calendar days and tolerates the relevant publication schedules
# and typical weekends/holidays; it is not a claimed market-session timestamp.
METRICS = {
    "brent": ("USD/barrel", TRADINGVIEW_BRENT, 0),
    "usdInr": ("INR/USD", FED, 10),
    **{key: ("%", TREASURY_XML, 5) for key in YIELDS.values()},
}
MACHINE_KEYS = METRICS.keys() - {"brent"}
SOURCE_LABEL = {
    FED: "Federal Reserve H.10",
    H15: "Federal Reserve H.15 (fallback)",
    TREASURY_XML: "U.S. Department of the Treasury",
    TRADINGVIEW_BRENT: "TradingView · ICE Futures Europe",
}
MONTHS = {m.lower(): idx for idx, m in enumerate(
    "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(), 1
)}
VALUE = re.compile(r"[-+]?\d+(?:\.\d+)?")
FED_DATE = re.compile(r"(\d{1,2})-([A-Za-z]{3})-(\d{2}|\d{4})")
MAX_BYTES = 2 * 1024 * 1024
NY = ZoneInfo("America/New_York")
LOG = logging.getLogger(__name__)

Observation = tuple[date, float]


class Published(NamedTuple):
    asof: date
    value: float
    url: str


def number(raw: str | None) -> float | None:
    raw = raw.strip() if raw else ""
    if not VALUE.fullmatch(raw):
        return None
    value = float(raw)
    return value if math.isfinite(value) else None


def _record(out: dict[str, Observation], key: str, asof: date, raw: str | None, today: date) -> None:
    value = number(raw)
    if value is None or asof > today or (key == "usdInr" and value <= 0):
        return
    if key not in out or out[key][0] <= asof:
        out[key] = (asof, value)


def _cells(row):
    return [" ".join(cell.text_content().split()) for cell in row.xpath("./th|./td")]


def _rows(table):
    return table.xpath("./tr|./thead/tr|./tbody/tr")


def parse_yields(data: bytes, today: date) -> dict[str, Observation]:
    doc = html.fromstring(data)
    result: dict[str, Observation] = {}
    found = False
    for table in doc.xpath("//table"):
        rows = _rows(table)
        headers = _cells(rows[0]) if rows else []
        if not headers or headers[0] != "Instruments":
            continue
        dates = []
        for header in headers[1:]:
            match = re.fullmatch(r"(\d{4})\s*([A-Za-z]{3})\s*(\d{1,2})\*?", header)
            if match:
                y, m, d = match.groups()
                try:
                    dates.append(date(int(y), MONTHS[m.lower()], int(d)))
                    continue
                except (ValueError, KeyError):
                    pass
            raise ValueError("Unexpected H.15 observation date")
        in_treasury = in_nominal = False
        for row in rows[1:]:
            cells = _cells(row)
            if not cells:
                continue
            label = cells[0].lower()
            if label == "treasury constant maturities":
                in_treasury = True
            elif in_treasury and (label == "nominal" or label.startswith("nominal ")):
                in_nominal = found = True
            elif in_nominal and label.startswith("inflation indexed"):
                break
            elif in_nominal and label in YIELDS and len(cells) == len(headers):
                for asof, raw in zip(dates, cells[1:]):
                    _record(result, YIELDS[label], asof, raw, today)
    if not found:
        raise ValueError("H.15 nominal Treasury constant maturities missing")
    return result


def parse_treasury(data: bytes, today: date) -> dict[str, Observation]:
    """Read nominal par constant-maturity rates from Treasury's official Atom feed."""
    parser = etree.XMLParser(resolve_entities=False, load_dtd=False, no_network=True)
    root = etree.fromstring(data, parser=parser)
    ns = {"atom": ATOM, "d": ODATA, "m": ODATA_META}
    if (root.tag != f"{{{ATOM}}}feed"
            or root.findtext("atom:title", namespaces=ns) != "DailyTreasuryYieldCurveRateData"):
        raise ValueError("Unexpected Treasury par yield curve feed")
    result: dict[str, Observation] = {}
    for record in root.findall("atom:entry/atom:content/m:properties", namespaces=ns):
        text = record.findtext("d:NEW_DATE", namespaces=ns) or ""
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}(?:T00:00:00(?:\.0+)?Z?)?", text):
            continue
        try:
            asof = date.fromisoformat(text[:10])
        except ValueError:
            continue
        for term, key in YIELDS.items():
            node = record.find(f"d:BC_{term.split('-')[0]}YEAR", namespaces=ns)
            if node is not None and node.get(f"{{{ODATA_META}}}null") != "true":
                _record(result, key, asof, node.text, today)
    return result


def parse_usdinr(data: bytes, today: date) -> dict[str, Observation]:
    doc = html.fromstring(data)
    if not any("Historical Rates for the Indian Rupee" in node.text_content()
               for node in doc.xpath("//h1|//h2|//h3|//h4|//h5|//h6")):
        raise ValueError("Unexpected Federal Reserve exchange-rate series")
    result: dict[str, Observation] = {}
    for table in doc.xpath('//table[contains(concat(" ", normalize-space(@class), " "), " pubtables ")]'):
        for row in _rows(table):
            cells = _cells(row)
            match = FED_DATE.fullmatch(cells[0]) if len(cells) == 2 else None
            if not match:
                continue
            day, month, year = match.groups()
            try:
                y = int(year) + (2000 if len(year) == 2 else 0)
                asof = date(y, MONTHS[month.lower()], int(day))
            except (KeyError, ValueError):
                continue
            _record(result, "usdInr", asof, cells[1], today)
    return result


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _fetch(url: str) -> bytes:
    # All URLs are static publisher endpoints or built from a fixed URL and date.
    # Refuse redirects rather than fetching any unexpected destination.
    opener = build_opener(_NoRedirect)
    request = Request(url, headers={"User-Agent": "SANKALAN/2.0 (official daily reference data)"})
    with opener.open(request, timeout=10) as response:
        raw = response.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("Publisher response exceeded size limit")
    return raw


def _observe(url, parser, today: date) -> dict[str, Published]:
    try:
        return {key: Published(*entry, url) for key, entry in parser(_fetch(url), today).items()}
    except (OSError, ValueError, etree.LxmlError) as error:
        LOG.warning("Reference series unavailable from %s (%s)", url, type(error).__name__)
        return {}


def _observe_yields(today: date) -> dict[str, Published]:
    direct = _observe(TREASURY_XML, parse_treasury, today)
    needs_fallback = {
        key for key in YIELDS.values()
        if key not in direct or (today - direct[key].asof).days > METRICS[key][2]
    }
    if needs_fallback:
        fallback = _observe(H15, parse_yields, today)
        for key in needs_fallback & fallback.keys():
            if key not in direct or fallback[key].asof > direct[key].asof:
                direct[key] = fallback[key]
    return direct


def fetch_observations(today: date) -> dict[str, Published]:
    # Brent is provider-display only: no request to TradingView, ICE, or EIA.
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = (pool.submit(_observe, FED, parse_usdinr, today), pool.submit(_observe_yields, today))
        out = {}
        for future in as_completed(futures):
            out.update(future.result())
        return out


class MarketCache:
    """One bounded refresh per process; web requests never wait on publishers."""

    def __init__(self, fetcher: Callable[[date], dict[str, Published]] = fetch_observations):
        self._lock = Lock()
        self._fetcher = fetcher
        self._next_attempt = 0.0
        self._running = False
        self._observations: dict[str, Published] = {}
        self._confirmed: set[str] = set()

    def _refresh(self, today: date) -> None:
        observations: dict[str, Published] = {}
        try:
            observations = self._fetcher(today)
        except Exception:
            LOG.exception("Reference data refresh failed")
        finally:
            with self._lock:
                self._confirmed = set()
                for key, observation in observations.items():
                    previous = self._observations.get(key)
                    if key in MACHINE_KEYS and (previous is None or observation.asof >= previous.asof):
                        self._observations[key] = observation
                        self._confirmed.add(key)
                self._next_attempt = monotonic() + (900 if self._confirmed == MACHINE_KEYS else 120)
                self._running = False

    def snapshot(self, moment: datetime, *, refresh: bool = True) -> dict:
        today = moment.astimezone(NY).date()
        with self._lock:
            if refresh and not self._running and monotonic() >= self._next_attempt:
                self._running = True
                try:
                    Thread(target=self._refresh, args=(today,), name="sankalan-market-refresh", daemon=True).start()
                except RuntimeError:
                    self._running = False
                    self._next_attempt = monotonic() + 120
            result = {}
            for key, (unit, url, max_age) in METRICS.items():
                if key == "brent":
                    result[key] = dict(
                        value=None, unit=unit, observationDate=None, status="display_only",
                        sourceUrl=url, sourceLabel=SOURCE_LABEL[url], symbol="ICEEUR:BRN1!",
                        sourceLinks=[
                            {"label": "TradingView", "url": TRADINGVIEW_BRENT},
                            {"label": "ICE Futures Europe", "url": ICE_BRENT},
                        ],
                    )
                    continue
                observation = self._observations.get(key)
                if observation and observation.asof <= today:
                    asof, value, url = observation
                    status = "latest" if key in self._confirmed and (today - asof).days <= max_age else "stale"
                else:
                    asof, value, status = None, None, "unavailable"
                result[key] = dict(value=value, unit=unit, sourceUrl=url, sourceLabel=SOURCE_LABEL[url],
                                   observationDate=asof.isoformat() if asof else None, status=status)
            return result


_cache = MarketCache()


def latest_market(moment: datetime, *, refresh: bool = True) -> dict:
    """Return observations from cache and kick off a refresh when due."""
    return _cache.snapshot(moment, refresh=refresh)


if __name__ == "__main__":
    import json

    moment = datetime.now(NY)
    cache = MarketCache()
    cache._refresh(moment.date())
    rows = cache.snapshot(moment, refresh=False)
    print(json.dumps(rows, indent=2))
    raise SystemExit(0 if all(rows[key]["status"] == "latest" for key in MACHINE_KEYS) else 2)
