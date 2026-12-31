# SMRITI

**Main role:** a memory for programs and AI agents. It remembers who said what and when, and answers for today or for an earlier day.

- One file on your computer. No database server and no paid service.
- Keeps every version, and shows where sources disagree.
- Can say what was known on an earlier day, so that you can test ideas on the past without cheating.
- Removes passwords and personal numbers from what it stores, unless you tell it otherwise.

The live SANKALAN page does not use this package. It has a smaller part of its own, the [story history](../../../smriti).

## Get it

    pip install "smriti-ai[models] @ git+https://github.com/Samapth-003/SANKALAN#subdirectory=parts/memory/smriti-ai"

Or [download the zip](https://github.com/Samapth-003/SANKALAN/releases/download/parts/smriti-ai.zip) and run `pip install ".[models,server]"` in it.

Needs: Python 3.12 or newer. Search by meaning also needs two open models (46 MB, Apache 2.0): `python get_models.py` puts them in the folder `models` where you run your program. Without them SMRITI searches by words only.

## Use it

```python
from smriti import NewMemory, Smriti, Source

with Smriti("smriti.db", timezone="Asia/Kolkata") as smriti:
    space = smriti.space("my-project", agent="reader")
    space.remember(NewMemory(content="Kaveri Steel appoints Arjun Rao as CEO from 1 June 2026.", source=Source(name="example.com")))
    result = space.search("Who is the CEO of Kaveri Steel?")
    print(result.answers, result.hits)
```

`python examples/sankalan_memory.py` asks the same question for three different days. `smriti serve` starts a web service at http://localhost:8200/docs. `smriti --help` lists the commands.

## How good it is

It finds the right memory among the first five in 65% of the questions of the public test LoCoMo, against a target of 90%. More in [BENCHMARKS.md](BENCHMARKS.md). `get_models.py` downloads a slightly different build of the second model than the one measured there. The datasets and scripts of those tests are not included, because some texts belong to their publishers. Not tried on Windows yet.

[Architecture](docs/ARCHITECTURE.md) · [API](docs/API.md) · [Known issues](KNOWN_ISSUES.md) · [Security](SECURITY.md) · [Decisions](DECISIONS.md)

Test: `pip install pytest httpx ".[models,server]"`, then `pytest`. Licence: Apache 2.0, also for the models [all-MiniLM-L6-v2](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2) and [ms-marco-MiniLM-L6-v2](https://huggingface.co/cross-encoder/ms-marco-MiniLM-L6-v2).
