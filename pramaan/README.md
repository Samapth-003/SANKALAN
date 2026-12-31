# PRAMAAN AI 0.1

PRAMAAN checks a claim against evidence. It shows what supports the claim, what contradicts it, where each piece comes from, and what is still unknown. It runs on your own computer, on the processor, with no paid service.

It cannot know whether something is true when no evidence reaches it. It then says "Insufficient Evidence" or "Unverified", never "false".

## Start it on Windows

You need Python 3.12 or newer from https://www.python.org/downloads/. A copy from GitHub comes without the two large model files: get them as [TRAINING.md](documentation/TRAINING.md) describes, or use the zip that has them.

1. Unzip the whole package.
2. Run `setup.bat`. It downloads about 60 MB of Python packages. The models are already in the zip.
3. Run `load_news.bat` to use the stories that SANKALAN has collected as evidence.
4. Run `start_pramaan.bat`. The API page opens in your browser. Use **POST /v1/check**, then **Try it out**.

Windows Defender SmartScreen may ask before it runs a downloaded `.bat` file.

Or use the command line in this folder:

    .venv\Scripts\python -m pramaan check "The US and China agreed to extend their trade truce by six months"
    .venv\Scripts\python -m pramaan add notice.txt --url https://www.rbi.org.in/... --published 2026-12-24
    .venv\Scripts\python -m pramaan check-text article.txt
    .venv\Scripts\python -m pramaan history

On Mac or Linux: `python3 -m venv .venv`, `.venv/bin/pip install -r requirements.txt`, then the same commands with `.venv/bin/python`.

After the setup, only `load_news.bat` needs the internet.

## What the answers mean

| Status | Meaning |
|---|---|
| Verified | An official source or fact-checker confirms the claim, or two independent sources do |
| Partially Verified | One source confirms it, and it is not official, or part of the claim does not hold |
| Contradicted | An official source or fact-checker says otherwise, or two independent sources do |
| Conflicting Evidence | Sources disagree. Both sides are shown |
| Outdated | Older evidence supports the claim, and newer evidence says something else |
| Unverified | Related evidence exists, but it does not settle the claim |
| Insufficient Evidence | Nothing related was found |

**Model confidence** says how often the model is right about one passage at that score, measured on Wikipedia claims. It is not the chance that the claim is true.

## Use it in another project

    pip install "git+https://github.com/Samapth-003/SANKALAN#subdirectory=pramaan"

```python
from pramaan.memory import Memory
from pramaan.verify import Pramaan

engine = Pramaan(Memory("evidence.db"))
engine.memory.add([{"text": "The Reserve Bank of India cut the repo rate to 5.25% on Friday.", "source": "RBI", "url": "https://www.rbi.org.in/x"}])
result = engine.check("RBI cut the repo rate to 5.25%")
print(result.status.value, result.explanation)
```

It needs the two large models: unzip [pramaan-models.zip](https://github.com/Samapth-003/SANKALAN/releases/download/parts/pramaan-models.zip) and set the environment variable `PRAMAAN_MODELS` to that folder. `pramaan.numbers` compares amounts and dates without them.

## More

- [Architecture, database and API](documentation/ARCHITECTURE.md)
- [Models, datasets and training](documentation/TRAINING.md)
- [Progress, results and known problems](documentation/PROGRESS.md)

Run the tests with `pip install -r requirements-dev.txt` and `python -m pytest`.

## Parts made by others

- `models/nli`: [tasksource/deberta-small-long-nli](https://huggingface.co/tasksource/deberta-small-long-nli), Apache 2.0, converted to a smaller format
- `models/encoder`: [all-MiniLM-L6-v2](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2), Apache 2.0
- Training data: VitaminC (CC BY-SA 3.0) and ClaimBuster (CC BY-SA 4.0). The data itself is not in the package.
