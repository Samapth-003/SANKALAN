from drishti import Drishti
from drishti.sankalan import beginning, collect, has_summary, same_address, summaries

RATES = "The Committee decided to raise the target range for the federal funds rate by 1/4 percentage point."


def notice(*paragraphs):
    text = "".join(f"<p>{p}</p>" for p in paragraphs)
    return f"<html><body><article><h1>Central bank issues a statement</h1>{text}</article></body></html>"


def feed(site, *paths):
    items = "".join(f"<item><title>Central bank notice {p}</title><link>{site.url}{p}</link></item>" for p in paths)
    site.add("/feed", f'<rss version="2.0"><channel>{items}</channel></rss>', "application/rss+xml")


def test_only_notices_without_a_summary_are_opened(site, engine):
    feed(site, "//new", "/known", "/slides.pdf")
    site.add("/new", notice("Frankfurt, 9 December 2026", RATES, "For media inquiries, please call the office today."))
    found = summaries(f"{site.url}/feed", {f"{site.url}/known"}, engine)
    assert found == {f"{site.url}/new": RATES}
    assert "/known" not in site.asked and "/slides.pdf" not in site.asked


def test_the_number_of_pages_is_limited(site, engine):
    feed(site, "/a", "/b", "/c")
    for path in ("/a", "/b", "/c"):
        site.add(path, notice(RATES))
    assert len(summaries(f"{site.url}/feed", set(), engine, pages=2)) == 2


def test_a_website_that_fails_gives_nothing_and_stops_nothing(site, settings):
    feed(site, "/a")
    site.add("/a", notice(RATES))
    items = [{"url": f"{site.url}/a", "title": "Same words", "summary": "Same words"}]
    assert collect([f"{site.url}/missing", f"{site.url}/feed"], items, settings) == {f"{site.url}/a": RATES}


def test_a_page_that_robots_txt_closes_is_not_opened(site, settings):
    feed(site, "/a")
    site.add("/robots.txt", "User-agent: *\nDisallow: /a", "text/plain")
    site.add("/a", notice(RATES))
    with Drishti(settings) as engine:
        assert summaries(f"{site.url}/feed", set(), engine) == {}
    assert "/a" not in site.asked


def test_the_beginning_is_cut_at_a_word_and_keeps_the_words():
    text = "\n".join([RATES] * 9)
    short = beginning(text)
    assert len(short) <= 321 and short.endswith("…") and text.replace("\n", " ").startswith(short[:-1])
    assert beginning("9 December 2026\nShort line") == ""


def test_helpers():
    assert same_address("https://a.eu//press//x") == "https://a.eu/press/x"
    assert not has_summary({"title": "T", "summary": "T"}) and has_summary({"title": "T", "summary": "S"})
