"""Store dated news and ask about it, now and as it was known earlier: python examples/sankalan_memory.py"""

from datetime import datetime

from smriti import NewMemory, Smriti, Source

NEWS = [  # invented companies and people
    ("2025-12-20T09:00+05:30", "Kaveri Steel appoints Meera Nair as CEO from 1 January 2026."),
    ("2026-05-20T09:00+05:30", "Kaveri Steel appoints Arjun Rao as CEO from 1 June 2026."),
]

with Smriti(":memory:", timezone="Asia/Kolkata") as smriti:
    space = smriti.space("example", agent="reader")
    for moment, text in NEWS:
        when = datetime.fromisoformat(moment)
        space.remember(NewMemory(content=text, observed_at=when, source=Source(name="bseindia.com", published_at=when)))
    for question, options in [
        ("Who is the CEO of Kaveri Steel?", {}),
        ("Who was the CEO of Kaveri Steel in March 2026?", {}),
        ("Who is the CEO of Kaveri Steel?", {"known_at": datetime.fromisoformat("2026-04-01T00:00+05:30")}),
    ]:
        [answer] = space.search(question, **options).answers
        print(question, options or "", "->", [(v.value, str(v.valid_from), v.verification.value) for v in answer.values])
