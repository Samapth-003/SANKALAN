"""The pipeline: understand the task, fetch, extract, check every value, mark duplicates, report."""

import hashlib
import logging
import re
import time
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from types import TracebackType
from typing import Any, Literal, Self

from . import article, browser, data, feed, listing, urls
from .candidates import Candidate, choose, verify
from .config import Settings
from .document import DATA_KINDS, Document, visible_text
from .errors import BLOCKED, DrishtiError, FailureCategory
from .fetch import Budget, Fetcher, Page
from .models import (
    Duplicate,
    ExtractionResult,
    Failure,
    FieldValue,
    Method,
    MissingField,
    Published,
    Record,
    Status,
    Step,
    Validation,
)
from .task import KNOWN, TaskSpec, interpret

log = logging.getLogger("drishti.engine")

_CHALLENGE = re.compile(
    r"^(?:just a moment|attention required|access denied|unauthori[sz]ed access|verify you are human|"
    r"are you a robot|robot check|pardon our interruption|security check|request rejected)\b",
    re.IGNORECASE,
)


class _Run:
    """The state of one task."""

    def __init__(self, spec: TaskSpec, instruction: str, url: str, budget: Budget) -> None:
        self.spec, self.budget = spec, budget
        self.documents: dict[str, Document] = {}  # parsed a second time, for checking only
        self.result = ExtractionResult(
            task_id=str(uuid.uuid4()), status=Status.FAILED, instruction=instruction, requested_url=url
        )
        self.result.warnings += spec.notes
        self.found: list[tuple[str, dict[str, FieldValue], dict[str, str]]] = []

    @contextmanager
    def step(self, name: str) -> Iterator[Step]:
        step = Step(name=name, outcome="done", duration_ms=0)
        self.result.steps.append(step)
        started = time.perf_counter()
        try:
            yield step
        except DrishtiError as err:
            step.outcome, step.detail = "failed", err.message
            raise
        finally:
            step.duration_ms = round((time.perf_counter() - started) * 1000, 2)
            log.info(
                "step",
                extra={
                    "task_id": self.result.task_id,
                    "step": name,
                    "outcome": step.outcome,
                    "detail": step.detail,
                    "ms": step.duration_ms,
                },
            )

    def fail(self, err: DrishtiError, url: str) -> None:
        self.result.errors.append(
            Failure(category=err.category, message=err.message, url=urls.redact(url), http_status=err.status)
        )


class Drishti:
    """The Python SDK. Keep one instance for many tasks, so that rate limits and robots.txt are shared."""

    def __init__(self, settings: Settings | None = None, *, fetcher: Fetcher | None = None) -> None:
        self.settings = settings or Settings.from_env()
        self.fetcher = fetcher or Fetcher(self.settings)

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self, kind: type[BaseException] | None, error: BaseException | None, trace: TracebackType | None
    ) -> None:
        self.close()

    def close(self) -> None:
        self.fetcher.close()

    def extract(self, url: str, instruction: str = "", *, details: int = 0, use_feeds: bool = True) -> ExtractionResult:
        """Follow an instruction in plain words. See run() for the other arguments."""
        return self.run(url, interpret(instruction), instruction=instruction, details=details, use_feeds=use_feeds)

    def run(
        self,
        url: str,
        spec: TaskSpec,
        *,
        instruction: str = "",
        details: int = 0,
        use_feeds: bool = True,
    ) -> ExtractionResult:
        """Extract the fields in spec from url. A website's problem is reported in the result, not raised.

        details: how many listed stories may be opened to fill in fields that the list leaves out.
        use_feeds: read the feed that a listing page announces, when it has one, in place of the page.
        """
        started = time.perf_counter()
        run = _Run(spec, instruction, url, Budget(self.settings))
        result = run.result
        try:
            self._extract(run, url, use_feeds)
            self._open_details(run, details)
            self._check(run)
        except DrishtiError as err:
            run.fail(err, url)
        except Exception:
            # One page must not stop a program that reads many. The defect is logged and shown in the result.
            log.exception("defect", extra={"task_id": result.task_id, "url": urls.redact(url)})
            run.found.clear()
            run.fail(DrishtiError(FailureCategory.INTERNAL, "DRISHTI failed on this page; the log has details"), url)
        self._finish(run)
        result.requests_made, result.bytes_read = run.budget.requests, run.budget.bytes
        result.duration_ms = round((time.perf_counter() - started) * 1000, 2)
        return result

    # -- steps ----------------------------------------------------------------------------------------------

    def _open(self, run: _Run, url: str, name: str) -> tuple[Page, Document]:
        with run.step(name) as step:
            page = self.fetcher.get(url, run.budget)
            document = Document.from_page(page, pdf_pages=self.settings.pdf_pages)
            step.detail = f"{urls.redact(page.url)}: {document.kind}, {len(page.body):,} bytes"
            if document.kind == "html":
                _refuse_challenge(document)
        return page, document

    def _extract(self, run: _Run, url: str, use_feeds: bool) -> None:
        with run.step("interpret_task") as step:
            step.detail = f"{run.spec.mode}: {', '.join(run.spec.fields)}"
        page, document = self._open(run, url, "fetch")
        run.result.final_url, run.result.retrieved_at = page.url, page.retrieved_at

        if document.kind == "feed":
            self._from_list(run, page, document, feed.items, Method.FEED)
            return
        if document.kind in DATA_KINDS:
            self._from_data(run, page, document)
            return
        if self.settings.browser == "always":
            page, document = self._render(run, page)
        self._from_html(run, page, document, use_feeds)
        if self.settings.browser != "auto" or not _may_gain(run, document):
            return
        # Little or nothing is there without JavaScript, so the page is built in a browser and read once more.
        first, method, where = run.found, run.result.method, run.result.final_url
        run.found = []
        try:
            page, document = self._render(run, page)
            self._from_html(run, page, document, use_feeds=False)
        except DrishtiError as err:
            if not first and _needs_browser(document):
                raise
            run.result.warnings.append(f"The page runs JavaScript, which may hold more. {err.message}")
        if first and not run.found:
            run.found, run.result.method, run.result.final_url = first, method, where
        if not run.found and _needs_browser(document):
            raise DrishtiError(FailureCategory.NEEDS_BROWSER, "The page stayed empty in the browser as well")

    def _render(self, run: _Run, page: Page) -> tuple[Page, Document]:
        with run.step("render_page") as step:
            built, report = browser.render(page, self.fetcher, run.budget)
            step.detail = report
            document = Document.from_page(built)
            _refuse_challenge(document)
        run.result.final_url = built.url
        return built, document

    def _from_html(self, run: _Run, page: Page, document: Document, use_feeds: bool) -> None:
        mode = run.spec.mode
        with run.step("classify_page") as step:
            if mode == "auto":
                labels = any(f not in KNOWN for f in run.spec.fields)
                mode = "single" if labels or article.is_article(document) else "list"
            step.detail = "one story or record" if mode == "single" else "a list of stories"
        if mode == "list":
            if use_feeds and self._from_announced_feed(run, document):
                return
            self._from_list(run, page, document, listing.stories, Method.REPEATED_LINKS)
        if mode == "single" or (not run.found and run.spec.mode == "auto" and article.has_story(document)):
            self._from_article(run, page, document)
        if not run.found and self.settings.browser == "never":
            if _needs_browser(document):
                raise DrishtiError(FailureCategory.NEEDS_BROWSER, "JavaScript builds this page, and the browser is off")
            if _runs_scripts(document):
                run.result.warnings.append(
                    "The page runs JavaScript, so this may appear only in a browser, which is off"
                )

    def _embedded(self, run: _Run, document: Document, chosen: dict[str, FieldValue], reasons: dict[str, str]) -> None:
        """Take the text from the PDF that a page shows, when the page has little of its own."""
        body = chosen.get("body")
        address = article.embedded_pdf(document) if document.kind == "html" else None
        if "body" not in run.spec.fields or not address or (body and len(body.value) > 600):
            return
        try:
            page, found = self._open(run, address, "fetch_embedded_pdf")
        except DrishtiError as err:
            run.fail(err, address)
            return
        if found.kind == "pdf":
            more = choose(found, data.pdf_candidates(found))
            if "body" in more:
                chosen["body"] = more["body"]
                run.documents[found.sha256] = self._again(page)
            elif not body:
                reasons["body"] = "The page shows a PDF that holds pictures and no text"

    def _from_data(self, run: _Run, page: Page, document: Document) -> None:
        if document.kind != "pdf":
            self._from_list(run, page, document, lambda d: data.items(d, run.spec.fields), Method.DATA)
            return
        with run.step("extract_pdf") as step:
            chosen = choose(document, data.pdf_candidates(document))
            wanted = [f for f in run.spec.fields if f in chosen]
            pages, count = document.root["pages"], document.root["page_count"]
            if wanted:
                run.found.append((document.url, chosen, {}))
                run.documents[document.sha256] = self._again(page)
                run.result.method = Method.PDF
            elif not any(p["lines"] for p in pages):
                run.result.warnings.append("The PDF holds pictures and no text. DRISHTI does not read text in pictures")
            if count > len(pages):
                run.result.warnings.append(f"Only the first {len(pages)} of {count} pages of the PDF were read")
            step.detail = f"{len(pages)} pages, found {', '.join(wanted) or 'nothing'}"

    def _again(self, page: Page) -> Document:
        """A second parse of the same bytes, for checking."""
        return Document.from_page(page, pdf_pages=self.settings.pdf_pages)

    def _from_announced_feed(self, run: _Run, document: Document) -> bool:
        """Feeds state titles, links and dates outright, so they are tried before the layout is read."""
        for address in feed.discover(document):
            try:
                page, found = self._open(run, address, "fetch_feed")
            except DrishtiError as err:
                run.fail(err, address)
                run.result.warnings.append("The page's feed could not be read, so the page itself was used")
                continue
            if found.kind == "feed":
                self._from_list(run, page, found, feed.items, Method.FEED)
                if run.found:
                    return True
        return False

    def _from_list(
        self,
        run: _Run,
        page: Page,
        document: Document,
        reader: Callable[[Document], list[list[Candidate]]],
        method: Method,
    ) -> None:
        with run.step(f"extract_{method.value}") as step:
            rows = reader(document)
            limit = min(run.spec.limit or self.settings.max_records, self.settings.max_records)
            for candidates in rows[:limit]:
                chosen = choose(document, candidates)
                source = chosen["url"].value if "url" in chosen else document.url
                run.found.append((source, chosen, {}))
            step.detail = f"{len(rows)} found, {len(run.found)} kept"
            if run.found:
                run.documents[document.sha256] = self._again(page)
                run.result.method = method

    def _from_article(self, run: _Run, page: Page, document: Document) -> None:
        with run.step("extract_article") as step:
            candidates = article.candidates(document)
            for name in run.spec.fields:
                if name not in KNOWN and (value := article.labelled(document, name)):
                    candidates.append(value)
            chosen = choose(document, candidates)
            reasons: dict[str, str] = {}
            self._embedded(run, document, chosen, reasons)
            wanted = {k: v for k, v in chosen.items() if k in run.spec.fields and k != "url"}
            if wanted:
                run.found.append((document.url, chosen, reasons))
                run.documents[document.sha256] = self._again(page)
                run.result.method = next(iter(wanted.values())).method
            if _is_paywalled(document):
                run.result.warnings.append("The website marks this story as not free, so its text may be cut short")
            step.detail = f"found {', '.join(wanted) or 'nothing'}"

    def _open_details(self, run: _Run, details: int) -> None:
        """Open listed stories, one level deep, to fill in what the list leaves out."""
        wanted = [f for f in run.spec.fields if f in KNOWN and f != "url"]
        opened = 0
        for source, chosen, reasons in run.found if run.result.method in _LISTS else []:
            lacking = [f for f in wanted if f not in chosen]
            if not lacking or "url" not in chosen or opened >= details:
                continue
            opened += 1
            try:
                page, document = self._open(run, source, "fetch_detail")
            except DrishtiError as err:
                run.fail(err, source)
                reasons.update(dict.fromkeys(lacking, f"The story's own page could not be read: {err.message}"))
                if err.category is FailureCategory.BUDGET_EXHAUSTED:
                    break
                continue
            if document.kind in ("html", "pdf"):
                found = data.pdf_candidates(document) if document.kind == "pdf" else article.candidates(document)
                more = choose(document, found)
                if "body" in lacking:
                    self._embedded(run, document, more, reasons)
                chosen.update({f: more[f] for f in lacking if f in more})
                run.documents[document.sha256] = self._again(page)

    def _check(self, run: _Run) -> None:
        """Derive every value again from its evidence, in a separately parsed copy of the page."""
        if not run.found:
            return
        with run.step("verify_evidence") as step:
            checked = rejected = 0
            for _, chosen, reasons in run.found:
                for name in [n for n in chosen if n in run.spec.fields]:
                    value = chosen[name]
                    document = run.documents.get(value.evidence.document_sha256)
                    checked += 1
                    value.verified = document is not None and verify(document, value)
                    if not value.verified:
                        rejected += 1
                        del chosen[name]
                        reasons[name] = "A value was found, but its evidence did not hold when checked again"
            status: Literal["passed", "failed"] = "failed" if rejected else "passed"
            run.result.validation = Validation(status=status, fields_checked=checked, fields_rejected=rejected)
            step.detail = f"{checked} checked, {rejected} rejected"

    def _finish(self, run: _Run) -> None:
        result, wanted = run.result, run.spec.fields
        for source, chosen, reasons in run.found:
            values = {f: chosen[f] for f in wanted if f in chosen}
            if not values:
                continue
            stands = {*values, "url"}  # source_url always says where the record is
            missing = [MissingField(field=f, reason=reasons.get(f, _absent(f))) for f in wanted if f not in stands]
            published = values.pop("published", None)
            result.records.append(
                Record(
                    source_url=source,
                    fields=values,
                    published=published if isinstance(published, Published) else None,
                    missing=missing,
                    content_sha256=_content_hash(chosen, wanted),
                )
            )
        _mark_duplicates(result.records)
        if not result.records:
            result.missing = [MissingField(field=f, reason=_nothing(result)) for f in wanted]
        result.status = _status(result)
        log.info(
            "task",
            extra={"task_id": result.task_id, "status": result.status.value, "records": len(result.records)},
        )


_LISTS = (Method.FEED, Method.REPEATED_LINKS, Method.DATA)


def _absent(field: str) -> str:
    return "Not stated in the place that was read" if field in KNOWN else "No single value with this label was found"


def _nothing(result: ExtractionResult) -> str:
    return "The page could not be read" if result.errors else "The page was read, and this was not found on it"


def _status(result: ExtractionResult) -> Status:
    if result.records:
        return Status.PARTIAL if any(r.missing for r in result.records) else Status.OK
    if not result.errors or result.retrieved_at and result.errors[-1].url != urls.redact(result.requested_url):
        return Status.MISSING
    return Status.BLOCKED if result.errors[-1].category in BLOCKED else Status.FAILED


def _content_hash(chosen: dict[str, FieldValue], wanted: tuple[str, ...]) -> str:
    """Of everything but the address, so the same story at two addresses has one hash."""
    parts = [
        f"{f}={' '.join(chosen[f].value.casefold().split())}" for f in sorted(wanted) if f in chosen and f != "url"
    ]
    return hashlib.sha256("\n".join(parts).encode()).hexdigest()


def _mark_duplicates(records: list[Record]) -> None:
    by_url: dict[str, int] = {}
    by_content: dict[str, int] = {}
    for index, record in enumerate(records):
        address = urls.canonical(record.source_url)
        described = len(record.fields) + (record.published is not None) - ("url" in record.fields)
        if "url" in record.fields and address in by_url:
            record.duplicate = Duplicate(status="duplicate", of=by_url[address], matched_on="url")
        elif described >= 2 and record.content_sha256 in by_content:
            # One field alone, such as the title "Press release", does not make two records the same.
            record.duplicate = Duplicate(status="duplicate", of=by_content[record.content_sha256], matched_on="content")
        by_url.setdefault(address, index)
        by_content.setdefault(record.content_sha256, index)


def _title(document: Document) -> str:
    return next((visible_text(t) for t in document.root.iter("title")), "")


def _refuse_challenge(document: Document) -> None:
    if _CHALLENGE.match(_title(document)) and len(visible_text(document.root)) < 2_000:
        raise DrishtiError(
            FailureCategory.ACCESS_DENIED,
            "The website answered with a page that refuses programs or asks for a check",
        )


def _may_gain(run: _Run, document: Document) -> bool:
    """Whether a browser is worth its second or two: nothing was found, or an almost empty page left gaps."""
    if not _runs_scripts(document):
        return False
    if not run.found:
        return True
    _, chosen, _ = run.found[0]
    gaps = any(f not in chosen and f != "url" for f in run.spec.fields)
    return _needs_browser(document) and (gaps or any(v.method is Method.PAGE_TITLE for v in chosen.values()))


def _runs_scripts(document: Document) -> bool:
    return any(
        s.get("src") or (s.text and not (s.get("type") or "").endswith("json")) for s in document.root.iter("script")
    )


def _needs_browser(document: Document) -> bool:
    scripts = sum(1 for _ in document.root.iter("script"))
    return scripts > 0 and len(visible_text(document.root)) < 250


def _is_paywalled(document: Document) -> bool:
    def says_no(value: Any) -> bool:
        return isinstance(value, dict) and str(value.get("isAccessibleForFree")).lower() == "false"

    blocks = [b for _, block in document.json_ld for b in (block if isinstance(block, list) else [block])]
    return any(says_no(b) or (isinstance(b, dict) and any(map(says_no, _graph(b)))) for b in blocks)


def _graph(block: dict[str, Any]) -> list[Any]:
    graph = block.get("@graph")
    return graph if isinstance(graph, list) else []


def extract(url: str, instruction: str = "", *, details: int = 0, settings: Settings | None = None) -> ExtractionResult:
    """Run one task. For several, keep a Drishti instance."""
    with Drishti(settings) as engine:
        return engine.extract(url, instruction, details=details)
