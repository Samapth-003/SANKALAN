# Models, datasets and training

## Models

| Model | Job | Made by |
|---|---|---|
| nli, 273 MB | Reads a claim beside a sentence | Open model, not trained here |
| encoder, 23 MB | Turns text into vectors | Open model, not trained here |
| stance, 4 KB | Joins the nli scores with the exact checks | Trained here on 4,000 pairs |
| claim_type, 44 KB | Scores how much a statement needs checking | Trained here on ClaimBuster |

The nli model was chosen on VitaminC's dev part. Accuracy when used alone:

| Open model | Accuracy | Pairs |
|---|---|---|
| tasksource/deberta-small-long-nli (chosen) | 73.8% | 400 |
| MoritzLaurer/DeBERTa-v3-base-mnli-fever-anli, full size | 65.8% | 240 |
| The same, compressed | 60.0% | 240 |
| cross-encoder/nli-deberta-v3-base, compressed | 57.1% | 240 |
| cross-encoder/nli-deberta-v3-small, compressed | 53.8% | 240 |

These figures come from the first conversion of each model. The version in use since 0.1.1 is right on 77.4% of the 2,000 test pairs when used alone.

The chosen model had seen the train part of VitaminC, which the others had not. So PRAMAAN does not train on that part. It uses dev, divided by Wikipedia page, and measures on test.

## Train again

    pip install -r requirements-dev.txt
    python -c "from training.data import download; download()"
    python -m training.train stance
    python -m training.train claim_type
    python -m evaluation.evaluate

The last command also needs `evaluation/data/market_documents.json`, the stories used on 26 December. They are not in the repository, because they are the websites' own text.

`datasets/DATASETS.json` records the source, version, licence, split and SHA-256 of every file. A new model goes to `models/candidate`. Compare its results, then add `--approve` to use it. The old one moves to `models/previous`.

The nli and encoder files are too large for GitHub. `pip install -r requirements-models.txt` and `python -m training.get_models` download and convert them. This needs PyTorch, about 1 GB or more.
