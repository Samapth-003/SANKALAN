# How TARKA works

```
story (+ PRAMAAN's result)
  -> story.py      what kind of event, about whom, already in the price, only talk?
  -> rules.py      rules add conclusions and set the highest and lowest possible verdict
  -> estimate.py   the typical size of the move, calculated from measured numbers
  -> judge.py      verdict = size, held within the limits; explanation; own check
  -> journal.py    the record, later the outcome and your feedback
```

**Understanding (`story.py`).** Word patterns recognise 20 kinds of market-wide news and 10 kinds of company news, and the members
of the three indices. They also tell an event from a price report, a tip, a routine filing or a new listing.

**Rules (`rules.py`).** A forward-chaining engine with 17 rules. A rule sets a ceiling or a floor for the verdict, never the
verdict itself, so the order of the rules changes nothing. When they disagree, the ceiling wins.

**Size of a company story.** Weight in the index x the share's usual own move x a factor from the reaction model.
- Weights are not published in full for free. TARKA calculates them: between two reviews an index is a fixed number of each
  share, so its daily changes give those numbers (non-negative least squares). Against the ten weights that NSE published for
  30 September 2026, the largest difference is 0.3 percentage points.
- The reaction model is a logistic regression on words, kinds of event and the number of stories, trained on 12,404 company days
  of 2020-2023. It gives the chance of an unusually large move in the next session, and the words that raised or lowered it.

**Size of market-wide news.** How much larger NIFTY's and Bank Nifty's moves were in sessions around such news, 2020-2024. The
samples are small, so each measurement is combined with a written assumption by Bayes' rule: the less certain the measurement,
the more the assumption counts. The assumptions are in `config/market_events.json` and can be changed.

The two sizes differ in kind. For a company it is the move of the index through that company's own price move, whatever caused
it. For market-wide news it is the extra on top of a normal session.

**Verdict.** "Matters" from 15% of a normal session's move, "Watch" from 5%. These two numbers are choices, in
`config/settings.json`.

**Unconfirmed news.** Only an official source or PRAMAAN's "Verified" makes a report a fact. Anything else stays a hypothesis, and
its verdict says "if true". A contradicted report gives no verdict.

**The journal** is one SQLite file with three tables: judgements, outcomes, feedback. Nothing in it changes a model by itself.
