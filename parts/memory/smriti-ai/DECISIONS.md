# Decisions

1. **SQLite instead of PostgreSQL.** See docs/ARCHITECTURE.md. Look at it again when BENCHMARKS.md shows searches that are too slow.
2. **Claims are stored, timelines are worked out.** Late reports and corrections need no repair, and nothing is overwritten.
3. **First seen is a separate time.** Without it, any test of TARKA on old news would know the future.
4. **Facts by rules, not by a language model.** Free, repeatable, and silent when unsure. Applications can send their own facts.
5. **A hedged sentence gives no fact.** "May appoint" and "sources said" are news, but not a value.
6. **A rate change starts on the day it was published**, when no other day is stated. All other missing starts stay marked as not stated.
7. **SMRITI never decides that something is true.** Only a check by PRAMAAN or a person changes a status. Agreement of sources is reported as a count.
8. **Notices that differ only in a name or number are not near copies.** Found on real BSE disclosures, where the first version folded five people into one.
9. **Vector search looks at every vector.** Exact, and fast enough for the sizes measured.
10. **The weight for evidence is chosen, not calibrated.** The development data has no checked claims.
11. **A reading model on the best 30, not a bigger vector model.** On the development half it raised Recall@5 from 62% to 69%. Two
    other vector models gave 62% and 65% without it, and no clear gain with it, and would need all vectors made again.
12. **DRISHTI comes along as a package**, so that Sam installs one thing. Its code was not changed.
13. **Dates of RBI and SEBI without a time zone are read as Indian time.** The metadata says so.
14. **Files only, no Git history.** Sam asked for no commits without approval.
