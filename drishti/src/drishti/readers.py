"""Read JSON, CSV and PDF files into plain data, so that a JSON pointer can name any place in them."""

import csv
import io
import json
import re
import statistics
import threading
from typing import Any

import pypdfium2

from .errors import DrishtiError, FailureCategory

MAX_ROWS = 50_000
MAX_LINES = 50_000
_PDFIUM = threading.Lock()  # PDFium must not be used by two threads at once

# -- JSON and CSV -------------------------------------------------------------------------------------------


def read_json(body: bytes) -> Any:
    try:
        return json.loads(body.decode("utf-8-sig", "replace"), strict=False)
    except (ValueError, RecursionError) as err:
        raise DrishtiError(FailureCategory.PARSE, "The JSON data could not be read") from err


def _dialect(sample: str) -> str:
    """The character that splits most of the first lines into the same number of columns, and into the most."""
    lines = [line for line in sample.splitlines()[:20] if line.strip()]
    best, score = ",", (0.0, 1)
    for mark in (",", ";", "\t", "|"):
        try:
            widths = [len(row) for row in csv.reader(lines, delimiter=mark)]
        except csv.Error:
            continue
        columns = widths[0] if widths else 1
        share = sum(w == columns for w in widths) / max(1, len(widths))
        if columns > 1 and share >= 0.5 and (round(share, 1), columns) > score:
            best, score = mark, (round(share, 1), columns)
    return best


def looks_like_csv(start: str) -> bool:
    lines = [line for line in start.splitlines()[:-1] if line.strip()][:20]
    mark = _dialect("\n".join(lines))
    return len(lines) >= 2 and all(line.count(mark) >= 1 for line in lines)


def read_csv(text: str) -> list[dict[str, str]]:
    """Rows by column name. A row that is longer than the heading keeps only the named columns."""
    rows = csv.reader(io.StringIO(text), delimiter=_dialect(text[:20_000]))
    found: list[dict[str, str]] = []
    names: list[str] = []
    try:
        for row in rows:
            if not any(cell.strip() for cell in row):
                continue
            if not names:
                names = [cell.strip() or f"column {i + 1}" for i, cell in enumerate(row)]
                continue
            found.append(dict(zip(names, row, strict=False)))
            if len(found) >= MAX_ROWS:
                break
    except csv.Error as err:
        raise DrishtiError(FailureCategory.PARSE, "The CSV file could not be read") from err
    if not names:
        raise DrishtiError(FailureCategory.PARSE, "The CSV file is empty")
    return found


# -- PDF ----------------------------------------------------------------------------------------------------


def read_pdf(body: bytes, max_pages: int) -> dict[str, Any]:
    """{"pages": [{"lines": [{"text": …, "size": …}], "blocks": […]}], "page_count": n}, in the file's own order."""
    with _PDFIUM:
        try:
            document = pypdfium2.PdfDocument(body)
        except pypdfium2.PdfiumError as err:
            raise DrishtiError(FailureCategory.PARSE, "The PDF file is damaged or needs a password") from err
        try:
            pages, total = [], 0
            for index in range(min(len(document), max_pages)):
                lines = _page_lines(document, index) if total < MAX_LINES else []
                total += len(lines)
                pages.append({"lines": lines, "blocks": _blocks(lines)})
            return {"pages": pages, "page_count": len(document)}
        finally:
            document.close()


def _blocks(lines: list[dict[str, Any]]) -> list[list[dict[str, Any]]]:
    """Neighbouring lines with letters of one size, such as a title that takes two lines."""
    blocks: list[list[dict[str, Any]]] = []
    for line in lines:
        if blocks and blocks[-1][0]["size"] == line["size"]:
            blocks[-1].append(line)
        else:
            blocks.append([line])
    return blocks


def _page_lines(document: Any, index: int) -> list[dict[str, Any]]:
    try:
        page = document[index]
    except pypdfium2.PdfiumError:
        return []  # one broken page does not hide the others
    text_page = None
    try:
        text_page = page.get_textpage()
        text = text_page.get_text_bounded()
        sizes = _line_sizes(text_page)
    except pypdfium2.PdfiumError:
        return []
    finally:
        if text_page is not None:
            text_page.close()
        page.close()
    lines = []
    for line in text.splitlines():
        words = re.sub(r"\s+", " ", line.replace("\ufffe", "-").replace("\x02", "-")).strip()
        if words:
            lines.append({"text": words, "size": sizes.get(_squeeze(words)[:40], 0.0)})
    return lines


def _line_sizes(text_page: Any) -> dict[str, float]:
    """The height of the letters of each line, by the start of its text."""
    raw = pypdfium2.raw
    count = min(text_page.count_chars(), 20_000)
    sizes: dict[str, float] = {}
    letters: list[str] = []
    heights: list[float] = []
    for i in range(count + 1):
        code = raw.FPDFText_GetUnicode(text_page, i) if i < count else 10
        if code in (10, 13):
            if heights:
                sizes.setdefault(_squeeze("".join(letters))[:40], round(statistics.median(heights), 1))
            letters, heights = [], []
        elif code > 32:
            letters.append(chr(code))
            heights.append(raw.FPDFText_GetFontSize(text_page, i))
    return sizes


def _squeeze(text: str) -> str:
    return "".join(c for c in text if c.isalnum())


def excerpt(raw: Any) -> str:
    """The text at a place in a PDF: one line, some lines, or whole pages."""
    if isinstance(raw, dict):
        return str(raw.get("text", "")) or excerpt(raw.get("lines") or raw.get("pages") or [])
    if isinstance(raw, list):
        return " ".join(excerpt(part) for part in raw)
    return str(raw)


def page_number(pointer: str | None) -> int | None:
    found = re.match(r"/pages/(\d+)", pointer or "")
    return int(found.group(1)) + 1 if found else None


def join_lines(raw: Any) -> str:
    """A heading that the page breaks over several lines of one size."""
    if isinstance(raw, dict):
        return str(raw.get("text", ""))
    if not isinstance(raw, list):
        return ""
    return " ".join(line["text"] for line in raw if isinstance(line, dict) and "text" in line)


def join_pages(raw: Any) -> str:
    """The running text of a PDF. Lines that repeat at the edge of most pages are left out."""
    if not isinstance(raw, list):
        return ""
    edges: dict[str, int] = {}
    for page in raw:
        for line in {re.sub(r"\d+", "#", x["text"]) for x in page["lines"][:2] + page["lines"][-2:]}:
            edges[line] = edges.get(line, 0) + 1
    repeated = {text for text, n in edges.items() if n >= 3 and n > len(raw) / 2}
    paragraphs: list[str] = []
    for page in raw:
        lines = page["lines"]
        width = max((len(x["text"]) for x in lines), default=0)
        for number, line in enumerate(lines):
            text = line["text"]
            edge = number < 2 or number >= len(lines) - 2
            if edge and (
                re.sub(r"\d+", "#", text) in repeated or re.fullmatch(r"(?:page )?\d+(?: of \d+)?", text, re.I)
            ):
                continue
            before = paragraphs[-1] if paragraphs else ""
            goes_on = (
                before and not re.search(r"[.!?:;”\"]$", before) and (len(before.rsplit("\n", 1)[-1]) > 0.6 * width)
            )
            if goes_on and (text[:1].islower() or len(before) > 0.7 * width):
                paragraphs[-1] = before[:-1] + text if re.search(r"[a-z]-$", before) else f"{before} {text}"
            else:
                paragraphs.append(text)
    return "\n".join(paragraphs)
