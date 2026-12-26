# Contributing

1. Install as in README.md, then run `ruff check .`, `ruff format .`, `mypy` and `pytest --cov`. All must pass.
2. A new rule needs a labelled page that fails without it. Do not write rules for a single website.
3. Never make a value outside `Document.derive`.
4. Do not tune on held-out pages. Once you have looked at the mistakes on a page, it is a development page.
5. Report what you measured, also when it got worse.
