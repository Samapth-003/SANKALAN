import gzip
import random

import pytest
from conftest import Site

from drishti import DrishtiError, FailureCategory, Settings
from drishti.fetch import Budget, Fetcher, backoff


def fails(fetcher: Fetcher, url: str, budget: Budget | None = None) -> DrishtiError:
    with pytest.raises(DrishtiError) as err:
        fetcher.get(url, budget or Budget(fetcher.settings))
    return err.value


def test_downloads_and_identifies_itself(site: Site, settings: Settings) -> None:
    site.add("/", gzip.compress(b"<p>hi</p>"), Content_Encoding="gzip", Set_Cookie="id=1")
    fetcher = Fetcher(settings)
    for _ in range(2):
        assert fetcher.get(site.url, Budget(settings)).body == b"<p>hi</p>"
    assert site.asked == ["/robots.txt", "/", "/"]  # robots.txt is kept
    assert "DrishtiBot" in site.headers[-1]["user-agent"]
    assert site.headers[-1]["host"] == f"127.0.0.1:{site.port}"
    assert "cookie" not in site.headers[-1]


def test_private_network_is_refused_by_default(site: Site) -> None:
    fetcher = Fetcher(Settings(allowed_ports=frozenset({site.port})))
    assert fails(fetcher, site.url).category is FailureCategory.UNSAFE_ADDRESS
    assert site.asked == []


def test_name_that_changes_its_address_cannot_reach_inside(site: Site) -> None:
    """DNS rebinding: the first lookup is public, the next one is this computer."""
    answers = iter(["93.184.215.14", "127.0.0.1", "127.0.0.1"])
    settings = Settings(allowed_ports=frozenset({site.port}), max_retries=0, request_timeout=0.3, respect_robots=False)
    fetcher = Fetcher(settings, resolver=lambda host, port: [next(answers)])
    url = f"http://rebind.example.com:{site.port}/"
    fails(fetcher, url)
    assert fails(fetcher, url).category is FailureCategory.UNSAFE_ADDRESS
    assert site.asked == []


def test_connects_to_the_checked_address_with_the_right_name(site: Site, settings: Settings, monkeypatch) -> None:
    monkeypatch.setattr("urllib.request.getproxies", dict)
    site.add("/", "ok")
    fetcher = Fetcher(settings, resolver=lambda host, port: ["127.0.0.1"])
    assert fetcher.get(f"http://news.example:{site.port}/", Budget(settings)).body == b"ok"
    assert site.headers[-1]["host"] == f"news.example:{site.port}"


def test_redirects(site: Site, settings: Settings) -> None:
    site.add("/a", "", status=302, Location="/b")
    site.add("/b", "end")
    page = Fetcher(settings).get(site.url + "/a", Budget(settings))
    assert (page.url, page.body) == (site.url + "/b", b"end")


@pytest.mark.parametrize("target", ["file:///etc/passwd", "http://127.0.0.1:22/", "/loop", "http://u:p@127.0.0.1/"])
def test_unsafe_redirects(site: Site, settings: Settings, target: str) -> None:
    site.add("/loop", "", status=302, Location=target)
    assert fails(Fetcher(settings), site.url + "/loop").category is FailureCategory.UNSAFE_REDIRECT


def test_redirect_into_the_private_network(site: Site, settings: Settings, monkeypatch) -> None:
    """The first host counts as public here, and what it points to does not."""
    monkeypatch.setattr("urllib.request.getproxies", dict)
    monkeypatch.setattr("drishti.urls.is_public", lambda address: address == "127.0.0.1")
    site.add("/", "", status=302, Location=f"http://metadata.example:{site.port}/latest")
    strict = settings.model_copy(update={"allow_private_network": False, "respect_robots": False})
    names = {"127.0.0.1": ["127.0.0.1"], "metadata.example": ["169.254.169.254"]}
    error = fails(Fetcher(strict, resolver=lambda host, port: names[host]), site.url)
    assert error.category is FailureCategory.UNSAFE_ADDRESS


@pytest.mark.parametrize(
    ("rules", "status", "allowed"),
    [
        ("User-agent: *\nDisallow: /private", 200, False),
        ("User-agent: DrishtiBot\nDisallow: /", 200, False),
        ("User-agent: Other\nDisallow: /", 200, True),
        ("", 404, True),
        ("", 403, True),
        ("", 500, False),
        ("", 429, False),
        ("<html>not rules</html>", 200, True),
    ],
)
def test_robots(site: Site, settings: Settings, rules: str, status: int, allowed: bool) -> None:
    site.add("/robots.txt", rules, "text/plain", status)
    site.add("/private/x", "ok")
    fetcher = Fetcher(settings)
    if allowed:
        assert fetcher.get(site.url + "/private/x", Budget(settings)).body == b"ok"
    else:
        assert fails(fetcher, site.url + "/private/x").category is FailureCategory.ROBOTS_DISALLOWED
        assert "/private/x" not in site.asked


def test_redirect_target_is_checked_against_robots(site: Site, settings: Settings) -> None:
    site.add("/robots.txt", "User-agent: *\nDisallow: /no", "text/plain")
    site.add("/yes", "", status=301, Location="/no")
    site.add("/no", "secret")
    assert fails(Fetcher(settings), site.url + "/yes").category is FailureCategory.ROBOTS_DISALLOWED
    assert "/no" not in site.asked


@pytest.mark.parametrize(
    ("status", "category", "tries"),
    [
        (401, FailureCategory.ACCESS_DENIED, 1),
        (403, FailureCategory.ACCESS_DENIED, 1),
        (404, FailureCategory.NOT_FOUND, 1),
        (418, FailureCategory.NETWORK, 3),
        (429, FailureCategory.RATE_LIMITED, 3),
        (503, FailureCategory.SERVER_ERROR, 3),
    ],
)
def test_errors_and_retries(site: Site, settings: Settings, status: int, category: FailureCategory, tries: int) -> None:
    site.add("/x", "", status=status)
    error = fails(Fetcher(settings), site.url + "/x")
    assert (error.category, error.status, site.asked.count("/x")) == (category, status, tries)


def test_challenge_is_reported_and_not_retried(site: Site, settings: Settings) -> None:
    site.add("/x", "", status=503, cf_mitigated="challenge")
    assert fails(Fetcher(settings), site.url + "/x").category is FailureCategory.ACCESS_DENIED
    assert site.asked.count("/x") == 1


def test_recovers_and_waits_as_asked(site: Site, settings: Settings) -> None:
    answers = iter([(503, {"Retry-After": "7"}, b""), (200, {"Content-Type": "text/html"}, b"ok")])
    site.pages["/x"] = lambda: next(answers)
    waits: list[float] = []
    assert Fetcher(settings, sleep=waits.append).get(site.url + "/x", Budget(settings)).body == b"ok"
    assert 7 in waits


def test_does_not_wait_past_the_time_limit(site: Site, settings: Settings) -> None:
    site.add("/x", "", status=429, Retry_After="86400")
    waits: list[float] = []
    assert fails(Fetcher(settings, sleep=waits.append), site.url + "/x").category is FailureCategory.RATE_LIMITED
    assert waits == []


def test_size_limit_counts_unpacked_bytes(site: Site, settings: Settings) -> None:
    site.add("/bomb", gzip.compress(b"0" * 20_000_000), Content_Encoding="gzip")
    small = settings.model_copy(update={"max_bytes": 1_000_000})
    assert fails(Fetcher(small), site.url + "/bomb").category is FailureCategory.TOO_LARGE


def test_slow_answer_is_cut_off(site: Site, settings: Settings) -> None:
    site.add("/x", "0" * 10_000)
    site.slow = True
    quick = settings.model_copy(update={"request_timeout": 0.4, "max_retries": 0, "respect_robots": False})
    assert fails(Fetcher(quick), site.url + "/x").category is FailureCategory.TIMEOUT


def test_budgets(site: Site, settings: Settings) -> None:
    site.add("/x", "ok")
    few = settings.model_copy(update={"task_requests": 2})
    fetcher, budget = Fetcher(few), Budget(few)
    fetcher.get(site.url + "/x", budget)
    assert fails(fetcher, site.url + "/x", budget).category is FailureCategory.BUDGET_EXHAUSTED
    now = iter([0.0, 1e9, 1e9])
    late = Budget(settings, clock=lambda: next(now))
    assert fails(Fetcher(settings), site.url + "/x", late).category is FailureCategory.BUDGET_EXHAUSTED


def test_is_polite(site: Site, settings: Settings) -> None:
    site.add("/robots.txt", "User-agent: *\nCrawl-delay: 4", "text/plain")
    site.add("/x", "ok")
    waits: list[float] = []
    fetcher = Fetcher(settings.model_copy(update={"host_interval": 1.0}), sleep=waits.append, clock=lambda: 100.0)
    budget = Budget(settings)
    for _ in range(2):
        fetcher.get(site.url + "/x", budget)
    assert waits[0] == 1.0  # after robots.txt
    assert waits[1] >= 4.0  # after the first page, as robots.txt asks


def test_unreachable(settings: Settings, site: Site) -> None:
    site.server.shutdown()
    site.server.server_close()
    assert fails(Fetcher(settings), site.url).category is FailureCategory.NETWORK


def test_backoff_grows_to_a_cap() -> None:
    settings = Settings(backoff_base=1, backoff_cap=5)
    assert [backoff(n, settings, lambda: 1.0) for n in range(4)] == [1, 2, 4, 5]
    assert all(0 <= backoff(3, settings, random.random) <= 5 for _ in range(100))
