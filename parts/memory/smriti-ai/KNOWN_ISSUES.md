# Known issues

- **Few facts, also in full articles.** The rules find 6 facts in 454 headlines and summaries, and 8 in 47 full articles. The
  0.1 rules found none in those articles; the new ones were written while looking at them. How many facts are missed has not been measured.
- Full articles come from official sources and Alt News only. Newspapers' full texts are not collected.
- Some SEBI notices are scanned, so DRISHTI cannot read their text.
- Tables are kept as text. Only the currency reserves are read as a fact.
- Search with the reading model takes longer: see BENCHMARKS.md.
- **Recall@5 on LoCoMo is far below the target of 90%.** See BENCHMARKS.md. A stronger model or a reranker is the next thing to try.
- Facts and dates in English only. Word search works in Hindi; the model is English.
- The temporal and contradiction sets are small, use invented companies, and were written by the author of the rules.
- `known_at` hides later versions, claims and checks. Weights and rules were still made today.
- A person with two spellings ("Arjun Rao", "A. Rao") counts as two people, which can look like a dispute.
- A company with two names counts as two, except for a few institutions such as RBI and SEBI.
- Erasing does not stop an application from sending the same item again.
- The audit log is never shortened.
- PostgreSQL is not supported.
- Not run yet: Windows, the `.bat` files, the Docker image, and the CI workflow.
