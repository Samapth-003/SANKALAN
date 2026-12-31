import sqlite3
import threading
from datetime import UTC, date, datetime, timedelta

import pytest
from conftest import WordVectors, story, when

from smriti import Category, NewerDatabase, NewMemory, NotFound, SensitiveContent, Smriti, Source, Step, Verification
from smriti import engine as engine_module


def test_survives_a_restart(tmp_path):
    path = tmp_path / "new folder" / "m.db"
    with Smriti(path, embedder=WordVectors()) as s:
        stored = s.space("a").remember("Kaveri Steel opened a plant in Hosur.", source=Source(name="x", url="https://x.in/1")).memory
    with Smriti(path, embedder=WordVectors()) as s:
        again = s.space("a").get(stored.id, touch=False)
        assert again == stored
        assert s.space("a").search("Hosur plant").hits[0].memory.id == stored.id


def test_same_key_is_retry_safe_and_changed_content_is_a_version(space):
    first = space.remember(story("Profit was 10.", "2026-01-01", key="u1"))
    assert space.remember(story("Profit was 10.", "2026-01-01", key="u1")).outcome == "unchanged"
    second = space.remember(story("Profit was 12, corrected.", "2026-01-02", key="u1"))
    assert (first.outcome, second.outcome) == ("created", "new_version")
    assert second.memory.id == first.memory.id
    assert [(v.version, v.superseded_by_version) for v in space.versions(first.memory.id)] == [(1, 2), (2, None)]
    assert len(space.recent()) == 1


def test_a_change_with_the_first_seen_time_is_dated_now(space):
    space.remember(story("Old headline here.", "2026-01-01", key="u1"))
    changed = space.remember(story("New headline here.", "2026-01-01", key="u1")).memory
    assert changed.observed_at > when("2026-01-02")
    seen = space.search("headline", known_at=when("2026-02-01")).hits
    assert [h.memory.content for h in seen] == ["Old headline here."]


def test_versions_do_not_go_back_in_time(space):
    space.remember(story("Later.", "2026-03-01", key="k"))
    with pytest.raises(ValueError, match="before"):
        space.remember(story("Earlier.", "2026-01-01", key="k"))


def test_same_text_without_key_is_kept_once_for_each_source(space):
    a = space.remember("Tapti Cement opened a plant.", source=Source(name="a"))
    assert space.remember("Tapti  cement opened a plant", source=Source(name="a")).memory.id == a.memory.id
    b = space.remember("Tapti Cement opened a plant.", source=Source(name="b"))
    assert b.outcome == "created"
    assert b.near_duplicates == [a.memory.id]
    hits = space.search("Tapti plant").hits
    assert len(hits) == 1 and len(hits[0].also_reported_by) == 1


def test_numbers_that_differ_are_never_near_copies(space):
    space.remember("Tapti Cement net profit rose to 40 in the quarter", source=Source(name="a"))
    assert space.remember("Tapti Cement net profit rose to 41 in the quarter", source=Source(name="a")).near_duplicates == []


def test_notices_about_different_people_are_not_near_copies(space):
    text = "The Exchange has received the disclosure under Regulation 29 of SEBI Takeover Regulations for {}"
    space.remember(text.format("Savita Kabra"), source=Source(name="a"))
    assert space.remember(text.format("Sanjay Kabra"), source=Source(name="a")).near_duplicates == []
    assert len(space.remember(text.format("Sanjay Kabra") + " today", source=Source(name="b")).near_duplicates) == 1


def test_update_keeps_history_and_drops_what_no_longer_fits(space):
    m = space.remember(story("Kaveri Steel appoints Arjun Rao as CEO.", "2026-01-01", verification="verified", keep_days=9999)).memory
    changed = space.update(m.id, importance=0.9).memory
    assert (changed.version, changed.importance, changed.verification) == (2, 0.9, "verified")
    assert changed.facts == m.facts and changed.expires_at
    rewritten = space.update(m.id, content="Kaveri Steel appoints Meera Nair as CEO.").memory
    assert rewritten.facts[0].value == "Meera Nair"
    assert rewritten.verification is Verification.UNVERIFIED
    with pytest.raises(ValueError):
        space.update(m.id, key="other")
    with pytest.raises(ValueError):
        space.update(m.id, contents="typo")


def test_a_batch_is_all_or_nothing(space):
    space.remember(story("Later.", "2026-03-01", key="k"))
    with pytest.raises(ValueError):
        space.remember_many([story("Fine and new.", "2026-01-01"), story("Too early.", "2026-01-01", key="k")])
    assert space.stats().memories == 1
    assert space.search("fine new").hits == []


def test_a_key_twice_in_one_batch(space):
    out = space.remember_many([story("One.", "2026-01-01", key="k"), story("One.", "2026-01-01", key="k")])
    assert [s.outcome for s in out] == ["created", "unchanged"]


def test_input_is_checked(space, smriti):
    for bad in ({"content": " "}, {"content": "x", "importance": 2}, {"content": "x", "observed_at": datetime(2026, 1, 1)}):
        with pytest.raises(ValueError):
            NewMemory(**bad)
    with pytest.raises(ValueError):
        NewMemory(content="x", valid_from=date(2026, 2, 1), valid_to=date(2026, 1, 1))
    with pytest.raises(ValueError, match="future"):
        space.remember("x", observed_at=datetime.now(UTC) + timedelta(days=1))
    for name in ("", "a b", "a/b", "x" * 101):
        with pytest.raises(ValueError):
            smriti.space(name)


def test_working_memory_is_private_apart_and_ends(space, smriti):
    note = space.remember("Check the Tapti plant story next", session="task-1").memory
    assert note.category is Category.WORKING and note.private and note.expires_at
    assert space.search("Tapti plant").hits == []
    assert space.search("Tapti plant", category="working").hits[0].memory.id == note.id
    assert smriti.space("sankalan", "other").recent() == []
    assert smriti.space("sankalan", "other").end_session("task-1") == 0
    assert space.end_session("task-1") == 1
    with pytest.raises(NotFound):
        space.get(note.id)


def test_expired_memory_is_hidden_at_once_and_then_erased(space, smriti, monkeypatch):
    m = space.remember("Short lived note about Hosur.", keep_days=1).memory
    smriti.store.db.execute("UPDATE memories SET expires_at='2020-01-01'")
    with pytest.raises(NotFound):
        space.get(m.id)
    assert space.search("Hosur").hits == []
    assert smriti.store.rows("SELECT COUNT(*) FROM memories")[0][0] == 1
    assert smriti.expire() == 1
    assert smriti.store.rows("SELECT COUNT(*) FROM memories")[0][0] == 0


def test_procedures_rank_by_what_has_been_shown(space):
    ids = {}
    for name in ("feed", "browser", "untried"):
        ids[name] = space.remember(
            NewMemory(content=f"Read the RBI press releases by {name}", steps=[Step(action=name, detail={"n": 1})])
        ).memory.id
    space.record_attempt(ids["feed"], True, attempt_id="a")
    space.record_attempt(ids["feed"], True, attempt_id="a")  # sent again
    for n in range(9):
        space.record_attempt(ids["browser"], n > 0, failure=None if n else "timeout")
    found = space.procedures("read RBI press releases")
    assert [(r.memory.id, r.tried) for r in found] == [(ids["browser"], 9), (ids["feed"], 1), (ids["untried"], 0)]
    assert found[0].last_failure == "timeout"
    assert found[0].memory.steps[0].detail == {"n": 1}
    fact = space.remember("The sky is blue.").memory
    with pytest.raises(ValueError):
        space.record_attempt(fact.id, True)


def test_classification():
    from smriti.facts import classify

    def c(text, **k):
        return classify(text, **({"session": False, "steps": False, "sourced": False} | k))

    assert c("NIFTY is an index of 50 companies.") is Category.SEMANTIC
    assert c("RBI announced a new rate.") is Category.EPISODIC
    assert c("How to read the RBI feed: open it.") is Category.PROCEDURAL
    assert c("anything", session=True) is Category.WORKING


def test_sensitive_text_is_cut_everywhere(space, smriti, tmp_path):
    m = space.remember(
        "Order against ABCPK1234F. password: hunter22 and card 4111 1111 1111 1111.",
        metadata={"note": "key AKIAABCDEFGHIJKLMNOP"},
    ).memory
    assert m.removed == ["PAN", "access key", "card number", "password"]
    # the id, the hash and the times are left out: they can hold 4111 by chance
    chance = {k for k in type(m).model_fields if k in ("id", "content_sha256") or k.endswith("_at")}
    assert not any(s in m.model_dump_json(exclude=chance) for s in ("ABCPK1234F", "hunter22", "4111", "AKIAABC"))
    with Smriti(tmp_path / "strict.db", embedder=None, on_sensitive="refuse") as strict, pytest.raises(SensitiveContent):
        strict.space("a").remember("password: hunter22")
    with Smriti(tmp_path / "keep.db", embedder=None, on_sensitive="keep") as keep:
        assert "ABCPK1234F" in keep.space("a").remember("PAN ABCPK1234F").memory.content


def test_ordinary_numbers_are_not_cut(space):
    text = "BSE 544942 filed on 26122026131123; value 1234 5678 9012 3456 and Rs 4,11,111 crore."
    assert space.remember(text).memory.content == text


def test_a_newer_database_is_refused(tmp_path):
    path = tmp_path / "m.db"
    Smriti(path, embedder=None).close()
    db = sqlite3.connect(path)
    db.execute("PRAGMA user_version=99")
    db.close()
    with pytest.raises(NewerDatabase):
        Smriti(path, embedder=None)


def test_a_failed_migration_leaves_nothing_behind(tmp_path, monkeypatch):
    from smriti import migrations

    path = tmp_path / "m.db"
    with Smriti(path, embedder=None) as s:
        s.space("a").remember("Something to keep.")
    monkeypatch.setattr(migrations, "STEPS", [*migrations.STEPS, "CREATE TABLE extra(x); CREATE TABLE broken(;"])
    with pytest.raises(sqlite3.OperationalError):
        Smriti(path, embedder=None)
    monkeypatch.undo()
    with Smriti(path, embedder=None) as s:
        assert s.space("a").stats().memories == 1
        assert not s.store.rows("SELECT * FROM sqlite_master WHERE name='extra'")


def test_many_threads_and_two_programs(tmp_path):
    path = tmp_path / "m.db"
    with Smriti(path, embedder=WordVectors()) as one, Smriti(path, embedder=WordVectors()) as two:
        errors = []

        def work(smriti, n):
            try:
                for i in range(10):
                    smriti.space("a").remember(f"Story number {i} about topic {i}", key=f"k{i}")
                    smriti.space("a").search("story topic")
            except Exception as error:
                errors.append(error)

        threads = [threading.Thread(target=work, args=(s, n)) for n, s in enumerate((one, two, one, two))]
        [t.start() for t in threads]
        [t.join() for t in threads]
        assert errors == []
        assert one.space("a").stats().versions == 10
        two.space("a").remember("Fresh words from the other program")
        assert one.space("a").search("fresh other program", method="semantic").hits[0].memory.content.startswith("Fresh")


def test_reindex_after_a_model_change(tmp_path):
    path = tmp_path / "m.db"
    with Smriti(path, embedder=None) as s:
        s.space("a").remember("Tapti Cement opened a plant.")
        result = s.space("a").search("Tapti")
        assert result.method == "keyword" and result.warnings and result.hits
    with Smriti(path, embedder=WordVectors()) as s:
        space = s.space("a")
        assert space.stats().vectors == 0
        assert space.reindex() == 1 and space.reindex() == 0
        assert space.search("Tapti", method="semantic").hits


def test_time_of_last_access_and_audit(space):
    m = space.remember("Tapti Cement opened a plant.").memory
    assert m.last_accessed_at is None
    space.search("Tapti secretquestion")
    assert space.get(m.id, touch=False).last_accessed_at
    log = space.audit()
    assert [e.action for e in log] == ["search", "remember"]
    assert "secretquestion" not in str(log)


def test_now_is_patchable_for_benchmarks():
    assert callable(engine_module._now)


def test_lookups_do_not_walk_through_the_namespace(space, smriti):
    seen = []
    smriti.store.db.set_trace_callback(seen.append)
    m = space.remember("Tapti Cement opened a plant.", key="k").memory
    space.search("Who is the CEO of Tapti Cement?")
    space.get(m.id), space.by_key("k"), space.verify(m.id, "verified"), space.versions(m.id), space.timeline("Tapti Cement")
    smriti.store.db.set_trace_callback(None)
    plans = {r[3] for sql in set(seen) if sql.startswith("SELECT") for r in smriti.store.rows(f"EXPLAIN QUERY PLAN {sql}")}
    slow = [p for p in plans if p.startswith("SCAN m") or p.endswith("(namespace=?)") and "SEARCH m " in p]
    assert slow == []
