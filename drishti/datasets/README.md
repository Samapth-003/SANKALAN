# Labelled pages

Two sets of short pages, written for this project, with the expected values in `gold.json`. They contain no content
from real websites. Both have been looked at, so neither is held out any more: they now guard against regressions.

- `dev`: 14 pages (10 articles, 4 lists).
- `round2`: 10 pages (6 articles, 4 lists). Its first run, before any rule was changed for it, is in
  `benchmarks/results/labelled-heldout-first-run.json`.

`published` holds the day. `null` means that the page does not state the value, so finding one is a mistake.
