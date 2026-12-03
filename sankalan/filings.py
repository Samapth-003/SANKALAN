"""Conservative, facts-only extraction for the Reliance consolidated PDF layout."""
import argparse
import io
import json
import re
from datetime import date
from decimal import Decimal
from pathlib import Path
from urllib.parse import urldefrag, urlsplit

from pypdf import PdfReader
from pypdf.errors import PdfReadError

MAX_PAGES = 40
MAX_DOCUMENT_BYTES = 4_000_000
MONTHS = {name: i for i, name in enumerate(
    "jan feb mar apr may jun jul aug sep oct nov dec".split(), 1)}
HEADING = re.compile(
    r"^\s*UNAUDITED CONSOLIDATED FINANCIAL RESULTS FOR THE QUARTER\s*/\s*"
    r"HALF YEAR ENDED\s+(\d{1,2})(?:ST|ND|RD|TH)\s+([A-Z]+),?\s+(20\d{2})\s*$", re.I)
ISSUER = re.compile(r"^\s*Reliance Industries Limited\s*$", re.I)
COLUMNS = re.compile(r"^\s*Quarter Ended\s+Half Year Ended\s+Year Ended\s*$", re.I)
SHORT_DATE = re.compile(r"(?<!\S)(\d{1,2})(?:st|nd|rd|th)\s+([A-Za-z]{3})['’](\d{2})(?!\d)", re.I)
UNITS = re.compile(r"\(\s*₹\s+in crore, except per share data and ratios\s*\)", re.I)
MAGNITUDE = r"(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?"
NUMBER = rf"(?:\({MAGNITUDE}\)|{MAGNITUDE}|-)"
URL_HOSTS = ("ril.com", "nseindia.com", "nseindia.in", "bseindia.com")


def source_ok(url):
    """Accept HTTPS issuer or exchange attribution, not arbitrary supplied links."""
    try:
        s = urlsplit(url)
        host = s.hostname
        return bool(s.scheme == "https" and host and s.username is None and s.password is None
                    and s.port in (None, 443)
                    and any(host == d or host.endswith("." + d) for d in URL_HOSTS))
    except (ValueError, AttributeError, TypeError):
        return False


def date_parts(day, month, year):
    try:
        return date(int(year), MONTHS[month.lower()[:3]], int(day)).isoformat()
    except (KeyError, ValueError):
        return None


def header(lines):
    """Validate the six-column table and return its date line and positions."""
    for i, line in enumerate(lines):
        if not COLUMNS.fullmatch(line):
            continue
        for j in range(i + 1, min(i + 4, len(lines))):
            matches = list(SHORT_DATE.finditer(lines[j]))
            if len(matches) != 6:
                continue
            dates = [date_parts(m[1], m[2], "20" + m[3]) for m in matches]
            centers = tuple((m.start() + m.end()) / 2 for m in matches)
            if (all(dates) and dates[0] == dates[3] and dates[2] == dates[4]
                    and dates[0] > dates[1] > dates[2]
                    and all(y - x >= 7 for x, y in zip(centers, centers[1:]))):
                return j, dates, centers
    return None


def line_values(line, centers):
    # Labels and numeric table cells must be separated by layout whitespace.
    split = re.search(r"\s{2,}(?=" + NUMBER + r"(?:\s|$))", line)
    if not split:
        return None
    start = split.end()
    matches = list(re.finditer(r"(?<!\S)" + NUMBER + r"(?!\S)", line[start:]))
    if len(matches) != len(centers) or any(e.strip() for e in re.split(NUMBER, line[start:])):
        return None
    # Compare layout positions so a missing current-quarter value cannot silently
    # shift a comparison-period value into the current-quarter field.
    for i, match in enumerate(matches):
        pos = start + (match.start() + match.end()) / 2
        closest = min(range(len(centers)), key=lambda k: abs(centers[k] - pos))
        if closest != i or abs(centers[i] - pos) > 7:
            return None
    return [None if m[0] == "-" else Decimal(m[0].replace(",", "").replace("(", "-").replace(")", ""))
            for m in matches]


def find_row(lines, pattern, centers):
    pattern = re.compile(pattern, re.I)
    for line in lines:
        match = pattern.match(line.strip())
        if match:
            values = line_values(line, centers)
            if values and values[0] is not None:
                return values[0]
    return None


def parse_pages(pages, source_url):
    """Return only a supported, internally corroborated current-quarter record."""
    if not source_ok(source_url):
        return None
    source_url = urldefrag(source_url).url
    found = []
    for offset, body in enumerate(pages):
        lines = body.splitlines()
        anchor = next((m for s in lines[:18] if (m := HEADING.match(s))), None)
        if not anchor or not any(ISSUER.match(line) for line in lines[:12]) or not UNITS.search(body):
            continue
        table = header(lines)
        if not table:
            continue
        j, dates, centers = table
        quarter = date_parts(*anchor.groups())
        if not quarter or quarter != dates[0]:
            continue
        rows = lines[j + 1:]
        revenue = find_row(rows, r"Revenue from Operations(?=\s{2,})", centers)
        gross = find_row(rows, r"Value of Sales & Services \(Revenue\)(?=\s{2,})", centers)
        gst = find_row(rows, r"Less:\s*GST Recovered(?=\s{2,})", centers)
        income = find_row(rows, r"Total Income(?=\s{2,})", centers)
        other = find_row(rows, r"Other Income(?=\s{2,})", centers)
        if (any(v is None for v in (revenue, gross, gst, income, other))
                or gross - gst != revenue or revenue + other != income):
            continue

        def metric(value, unit, page):
            return {"value":format(value, "f"), "unit":unit,
                    "source_url":f"{source_url}#page={page}", "page":page}
        page = offset + 1
        metrics = {"revenue_from_operations":metric(revenue,"crore",page)}
        # The net-profit allocation numbers provide a cross-check on the total
        # profit including the share of associates and joint ventures.
        heading = next((i for i, line in enumerate(rows)
                        if re.fullmatch(r"\s*Net Profit attributable to:\s*", line, re.I)), None)
        if heading is not None:
            owners = find_row(rows[heading+1:heading+3], r"a\)\s+Owners of the Company(?=\s{2,})", centers)
            non_control = find_row(rows[heading+1:heading+4], r"b\)\s+Non-Controlling Interest(?=\s{2,})", centers)
            profit = None
            for i, line in enumerate(rows[:heading-2]):
                if not line.strip().lower().startswith("profit after tax and share of profit"):
                    continue
                continuation = next((n for n in (1, 2)
                                     if rows[i+n].strip().lower() == "associates and joint ventures"), None)
                if continuation:
                    values = line_values(rows[i+continuation-1], centers)
                    if values:
                        profit = values[0]
                    break
            if owners is not None and non_control is not None and profit == owners+non_control:
                metrics["profit_after_tax_including_share_of_associates"] = metric(profit,"crore",page)
                metrics["profit_attributable_to_owners"] = metric(owners,"crore",page)
        if page < len(pages):
            nxt = pages[page].splitlines()
            next_table = header(nxt)
            if next_table and next_table[1] == dates and not any(HEADING.match(line) for line in nxt[:12]):
                k, _, next_centers = next_table
                eps_rows = nxt[k+1:k+8]
                if any("Not Annualised for the quarter/half year" in s for s in eps_rows):
                    eps = find_row(eps_rows, r"a\)\s+Basic \(in ₹\)(?=\s{2,})", next_centers)
                    if eps is not None:
                        metrics["basic_eps"] = metric(eps,"per_share",page+1)
        found.append({"period_end":quarter, "scope":"consolidated", "currency":"INR",
                      "metrics":metrics, "source_url":source_url})
    return found[0] if len(found) == 1 else None


def parse_pdf(data, source_url):
    if not data.startswith(b"%PDF") or len(data) > MAX_DOCUMENT_BYTES or not source_ok(source_url):
        return None
    try:
        reader = PdfReader(io.BytesIO(data))
        pages = []
        for p in reader.pages[:MAX_PAGES]:
            # Keep page numbering even if individual pages are unreadable.
            try:
                pages.append(p.extract_text(extraction_mode="layout") or "")
            except (PdfReadError, KeyError, ValueError, TypeError):
                pages.append("")
        return parse_pages(pages, source_url)
    except (PdfReadError, KeyError, ValueError, TypeError, RecursionError, OSError):
        return None


if __name__ == "__main__":
    cli=argparse.ArgumentParser(description="Extract supported, facts-only consolidated PDF results from a local copy.")
    cli.add_argument("pdf", type=Path, help="Local copy of the original PDF")
    cli.add_argument("--source-url", required=True, help="Original Reliance or exchange HTTPS URL")
    args=cli.parse_args()
    with args.pdf.open("rb") as source:
        result=parse_pdf(source.read(MAX_DOCUMENT_BYTES+1),args.source_url)
    print(json.dumps(result,ensure_ascii=False,indent=2))
    raise SystemExit(0 if result else 2)
