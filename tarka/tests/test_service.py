import json
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient

from tarka.__main__ import main
from tarka.journal import Journal, read_prices
from tarka.judge import Tarka
from tarka.links import add_to_page, checks_on_page, from_sankalan, on_page, to_smriti
from tarka.schemas import Story
from tarka.server import create_app

TITLE = "HDFC Bank Q3 results: net profit rises 11%"
NORMAL = {"NIFTY": 0.01}


def judged(journal, when, title=TITLE):
    s = Story(title=title, published=when)
    return journal.record(s, Tarka().judge(s, at=datetime(2026, 12, 24, 12, tzinfo=UTC)))


@pytest.fixture
def client():
    with TestClient(create_app(Journal(), key="")) as c:
        yield c


def test_judge_and_history(client):
    r = client.post("/v1/judge", json={"story": {"title": TITLE}, "market": {"vix": 14}})
    assert r.status_code == 200 and r.json()["schema_version"] == "1.0"
    assert client.get("/v1/history").json()[0]["title"] == TITLE


def test_bad_input(client):
    for body in ({"story": {"title": ""}}, {"story": {"title": "  "}}, {"story": {"title": "x", "published": "2026-12-24T10:00:00"}}, {"story": {"title": "x"}, "market": {"levels": {"DAX": 1}}}, {"story": {"title": "x", "check": {"schema_version": "7"}}}, {}):
        assert client.post("/v1/judge", json=body).status_code == 422


def test_feedback(client):
    client.post("/v1/judge", json={"story": {"title": TITLE}})
    number = client.get("/v1/history").json()[0]["id"]
    assert client.post("/v1/feedback", json={"judgement": number, "verdict": "Watch"}).status_code == 201
    assert client.post("/v1/feedback", json={"judgement": 999, "verdict": "Watch"}).status_code == 404
    assert client.get("/v1/score").json()["feedback"] == {"stories": 1, "agreed": 0}


def test_key_and_host():
    with TestClient(create_app(Journal(), key="secret")) as c:
        assert c.get("/v1/health").status_code == 401
        assert c.get("/v1/health", headers={"X-API-Key": "secret"}).status_code == 200
        assert c.get("/v1/health", headers={"X-API-Key": "secret", "Host": "evil.example"}).status_code == 400


def test_a_repeated_judgement_is_stored_once():
    j = Journal()
    when = datetime(2026, 12, 23, 5, tzinfo=UTC)
    assert judged(j, when) == judged(j, when) and len(j.history()) == 1


def test_the_journal_survives_a_restart(tmp_path):
    j = Journal(tmp_path / "a" / "t.db")
    judged(j, None)
    j.close()
    again = Journal(tmp_path / "a" / "t.db")
    assert len(again.history()) == 1
    again.close()


def test_outcome_is_the_first_session_that_could_react():
    closes = {"NIFTY": {"2026-12-22": 100.0, "2026-12-23": 101.0, "2026-12-24": 99.99, "2026-12-28": 100.99}}
    during, after, weekend, future = (datetime(2026, 12, d, h, tzinfo=UTC) for d, h in ((23, 5), (23, 12), (26, 5), (29, 5)))
    j = Journal()
    ids = [judged(j, w) for w in (during, after, weekend, future, None)]
    assert j.add_outcomes(closes, NORMAL) == 3
    got = {r[0]: r[1] for r in j._db.execute("SELECT judgement, session FROM outcomes")}
    assert got == {ids[0]: "2026-12-23", ids[1]: "2026-12-24", ids[2]: "2026-12-28"}
    assert j.add_outcomes(closes, NORMAL) == 0  # nothing twice
    assert j.score()["after"]["Matters"]["sessions"] == 3


def test_a_hole_in_the_prices_gives_no_outcome():
    j = Journal()
    judged(j, datetime(2026, 12, 23, 5, tzinfo=UTC))
    assert j.add_outcomes({"NIFTY": {"2026-11-13": 100.0, "2026-12-24": 90.0}}, NORMAL) == 0
    assert j.add_outcomes({"NIFTY": {"2026-12-23": 100.0}}, NORMAL) == 0  # no session before it


def test_price_file(tmp_path):
    f = tmp_path / "p.csv"
    f.write_text("date,index,close\n2026-12-23,NIFTY,100\n", "utf-8")
    assert read_prices(f) == {"NIFTY": {"2026-12-23": 100.0}}
    for bad in ("a,b\n1,2\n", "date,index,close\n23-12-2026,NIFTY,1\n", "date,index,close\n2026-12-23,NIFTY,-1\n", "date,index,close\n2026-12-23,NIFTY,nan\n"):
        f.write_text(bad, "utf-8")
        with pytest.raises(ValueError):
            read_prices(f)


STATE = {"items": [{"id": 1, "source": "https://example.com/rss", "url": "https://example.com/a", "title": TITLE, "summary": "", "published": "2026-12-24T05:00:00+00:00"}]}


def test_page(tmp_path):
    (tmp_path / "state.json").write_text(json.dumps(STATE), "utf-8")
    (tmp_path / "view.json").write_text(json.dumps({"last_refresh": {"at": "2026-12-24T06:00:00+00:00"}, "items": [{"id": 1, "status": "published", "score": 7, "pramaan": "Contradicted. Another website may say otherwise."}, {"id": 2, "status": "hidden"}]}), "utf-8")
    assert add_to_page(tmp_path, Tarka()) == {"Cannot judge": 1}
    first, second = json.loads((tmp_path / "view.json").read_text("utf-8"))["items"]
    assert first["tarka"].startswith("Cannot judge.") and first["score"] == 7 and first["status"] == "published" and "tarka" not in second


def test_the_page_says_what_the_rating_is_about():
    tarka = Tarka()
    company, market, no = (on_page(tarka.judge(Story(title=t))) for t in (TITLE, "US and China extend trade truce", "Bakery opens in Pune"))
    assert "not its direction" in company["tarka"] and "modestly" in company["tarka"] and company["tarkaSize"].endswith("NIFTY points")
    assert "not its direction" in market["tarka"] and "not proven" in market["tarka"]
    assert no["tarkaVerdict"] == "Does not matter" and no["tarka"].startswith("No clear effect on the indices. ") and "not matter" not in no["tarka"] and not no["tarkaSize"] and "proven" not in no["tarka"]


def test_status_on_the_page_is_read_in_full():
    view = {"items": [{"id": 1, "pramaan": "Partially Verified. Supported by x."}, {"id": 2, "pramaan": "Not checked. This headline is an opinion."}]}
    assert checks_on_page(view) == {"1": {"schema_version": "1.0", "status": "Partially Verified"}}


def test_for_smriti():
    j = Tarka().judge(from_sankalan(STATE)[0])
    m = to_smriti(j)
    assert m["key"] == "tarka:1" and m["metadata"]["verdict"] == j.verdict and m["observed_at"]


def test_command_line(tmp_path, capsys):
    (tmp_path / "state.json").write_text(json.dumps(STATE), "utf-8")
    data = ["--data", str(tmp_path / "t.db")]
    assert main([*data, "news", "--state", str(tmp_path / "state.json")]) == 0 and "1 stories" in capsys.readouterr().out
    assert main([*data, "news", "--state", str(tmp_path / "none.json")]) == 1 and "could not" in capsys.readouterr().err
    assert main([*data, "judge", TITLE]) == 0 and "[hypothesis]" in capsys.readouterr().out
