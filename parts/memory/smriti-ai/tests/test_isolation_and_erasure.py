"""One tenant never sees another's memory, and what is erased is gone from the disk."""

import pytest
from conftest import story, when

from smriti import NewMemory, NotFound, Step

TEXT = "Kaveri Steel appoints Arjun Rao as CEO from 1 June 2026."


@pytest.fixture(params=["another tenant", "another agent"])
def pair(request, smriti):
    """The owner of a memory, and someone who must not see it."""
    if request.param == "another tenant":
        return smriti.space("alpha", "same"), smriti.space("beta", "same"), None
    return smriti.space("alpha", "one"), smriti.space("alpha", "two"), True


def test_nothing_shows_through(pair):
    owner, stranger, private = pair
    m = owner.remember(story(TEXT, "2026-05-01", key="k", private=private)).memory
    p = owner.remember(NewMemory(content="Read the RBI feed", steps=[Step(action="x")], private=private)).memory
    assert owner.search("CEO of Kaveri Steel").answers[0].values

    for method in ("hybrid", "rrf", "keyword", "semantic"):
        result = stranger.search("Who is the CEO of Kaveri Steel?", method=method)
        assert result.hits == [] and result.answers == []
    assert stranger.search("Kaveri", known_at=when("2026-12-01")).hits == []
    assert stranger.context("Kaveri Steel CEO").text == ""
    assert stranger.timeline("Kaveri Steel") == [] and stranger.related("Arjun Rao") == [] and stranger.conflicts() == []
    assert stranger.recent() == [] and stranger.procedures("read RBI feed") == []
    assert stranger.stats().versions == 0 and stranger.stats().vectors == 0
    for call in (
        lambda: stranger.get(m.id),
        lambda: stranger.versions(m.id),
        lambda: stranger.by_key("k"),
        lambda: stranger.update(m.id, importance=1),
        lambda: stranger.verify(m.id, "verified"),
        lambda: stranger.forget(m.id),
        lambda: stranger.record_attempt(p.id, True),
    ):
        with pytest.raises(NotFound, match="No"):
            call()
    copy = stranger.remember(story(TEXT, "2026-05-01", key="k"))
    assert copy.outcome == "created" and copy.near_duplicates == [] and copy.conflicts == []
    stranger.forget(copy.memory.id)
    stranger.consolidate()
    assert owner.get(m.id).version == 1


def test_erasing_a_namespace_leaves_the_others(smriti):
    a, b = smriti.space("alpha"), smriti.space("beta")
    a.remember(TEXT)
    smriti.space("alpha", "two").remember("A private thought.", private=True)
    b.remember(TEXT)
    assert a.erase_namespace() == 2
    assert smriti.space("alpha", "two").recent() == [] and len(b.recent()) == 1
    assert "beta" not in str(a.audit())


def test_private_reports_do_not_reach_a_shared_summary(smriti):
    one, two = smriti.space("alpha", "one"), smriti.space("alpha", "two")
    one.remember(story(TEXT, "2026-05-01", "a.in", private=True))
    one.remember(story("Kaveri Steel names Arjun Rao as CEO from June 1, 2026.", "2026-05-02", "b.in", private=True))
    assert two.consolidate().created == [] and one.consolidate().created == []


def test_only_the_owner_changes_who_may_see(smriti):
    one, two = smriti.space("alpha", "one"), smriti.space("alpha", "two")
    m = one.remember("Shared note about plants.").memory
    with pytest.raises(ValueError):
        two.update(m.id, private=True)
    assert two.update(m.id, importance=1).memory.agent == "one"


@pytest.mark.parametrize("index_support", [True, False])
def test_erased_text_is_gone_from_the_disk(smriti, tmp_path, index_support):
    if not index_support:  # as with SQLite before 3.42
        smriti.store.db.execute("INSERT INTO words(words, rank) VALUES('secure-delete', 0)")
        smriti.store._words_erase_themselves = False
    space = smriti.space("alpha")
    for n in range(50):
        space.remember(f"Ordinary filler story number {n} about the market")
    m = space.remember(story("Zyxwvut Qponmlk resigned as chairman of Hgfedcb Steel from 1 May 2026.", "2026-04-01", key="zq-key")).memory
    space.update(m.id, content="Zyxwvut Qponmlk was replaced at Hgfedcb Steel.")
    space.verify(m.id, "verified")
    needles = [b"yxwvut", b"ponmlk", b"gfedcb", b"zq-key", m.content_sha256.encode()]
    vector = smriti.store.rows("SELECT v.vector FROM vectors v JOIN memories m ON m.row=v.memory WHERE m.id=?", (m.id,))[0][0]

    def on_disk() -> bytes:
        return b"".join(p.read_bytes() for p in tmp_path.glob("memory.db*")).lower()

    assert all(n in on_disk() for n in needles[:1])
    assert space.forget(m.id) == [m.id]
    left = on_disk()
    assert [n for n in needles if n in left] == []
    assert vector.lower() not in left
    for table in ("facts", "entities", "vectors", "verifications"):
        assert not smriti.store.rows(f"SELECT 1 FROM {table} WHERE memory NOT IN (SELECT row FROM memories)")
    assert space.search("Zyxwvut chairman").hits == [] or "zyx" not in str(space.search("Zyxwvut").hits).lower()
    assert space.stats().memories == 50
    entry = space.audit(5)
    assert any(e.action == "forget" and e.memory_id == m.id for e in entry)


def test_what_was_derived_is_erased_too(space):
    a = space.remember(story(TEXT, "2026-05-01", "a.in")).memory
    space.remember(story("Kaveri Steel names Arjun Rao as its new CEO from June 1, 2026.", "2026-05-02", "b.in"))
    created = space.consolidate().created
    assert len(created) == 1
    assert "2026-06-01" in space.get(created[0]).content
    assert sorted(space.forget(a.id)) == sorted([a.id, created[0]])
    assert space.consolidate().created == []
