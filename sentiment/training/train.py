"""Trains the model on SEntFiN: Indian business headlines that people labelled (MIT licence). About 17 minutes on two processor cores.

    pip install torch==2.16.0 transformers==5.27.1 onnx==1.24.0 onnxscript==0.7.2 onnxruntime==1.32.0 pandas pyarrow
    python -m training.train OUTPUT_FOLDER
    python -m training.adapt OUTPUT_FOLDER LABELS.json ADAPTED_FOLDER
    python -m training.export ADAPTED_FOLDER
"""
import math
import random
import sys

import pandas
import torch
from transformers import AutoModelForSequenceClassification, AutoTokenizer

BASE, VERSION = "distilbert/distilroberta-base", "fb53ab8802853c8e4fbdbcd0529f21fc6f459b2b"      # Apache 2.0
DATA = "https://huggingface.co/datasets/tasksource/sentfin/resolve/main/data/{}-00000-of-00001.parquet"
LABELS = ["negative", "neutral", "positive"]
EPOCHS, BATCH, RATE = 3, 32, 3e-5


def headlines(part):
    """Headlines whose companies all have the same label. In the others, one company wins and another loses."""
    groups = pandas.read_parquet(DATA.format(part)).groupby("sentence1").labels.agg(lambda v: sorted(set(v)))
    return [(title, LABELS.index(v[0])) for title, v in groups.items() if len(v) == 1]


def main(out):
    torch.manual_seed(7); random.seed(7)
    rows = headlines("train") + headlines("validation")
    random.Random(1).shuffle(rows)
    check, rows = rows[:600], rows[600:]
    tokenizer = AutoTokenizer.from_pretrained(BASE, revision=VERSION)
    model = AutoModelForSequenceClassification.from_pretrained(BASE, revision=VERSION, num_labels=3, dtype=torch.float32)
    model.config.id2label, model.config.label2id = dict(enumerate(LABELS)), {name: i for i, name in enumerate(LABELS)}
    plain = ("bias", "LayerNorm.weight")
    groups = [{"params": [p for n, p in model.named_parameters() if n.endswith(plain) == no], "weight_decay": 0 if no else 0.01} for no in (False, True)]
    optimizer = torch.optim.AdamW(groups, lr=RATE)
    steps = EPOCHS * math.ceil(len(rows) / BATCH)
    schedule = torch.optim.lr_scheduler.LambdaLR(optimizer, lambda s: min((s + 1) / (.1 * steps), max(0, (steps - s) / (.9 * steps))))
    run = lambda texts: model(**tokenizer(texts, return_tensors="pt", padding=True, truncation=True, max_length=96)).logits
    for epoch in range(EPOCHS):
        model.train(); random.shuffle(rows)
        # headlines of similar length together, so that little time goes into padding
        chunks = [sorted(rows[i:i + BATCH * 20], key=lambda r: len(r[0])) for i in range(0, len(rows), BATCH * 20)]
        batches = [c[i:i + BATCH] for c in chunks for i in range(0, len(c), BATCH)]
        random.shuffle(batches)
        for batch in batches:
            loss = torch.nn.functional.cross_entropy(run([t for t, _ in batch]), torch.tensor([y for _, y in batch]), label_smoothing=.05)
            loss.backward(); torch.nn.utils.clip_grad_norm_(model.parameters(), 1)
            optimizer.step(); optimizer.zero_grad(); schedule.step()
        model.eval()
        with torch.no_grad(): right = sum(int(run([t]).argmax()) == y for t, y in check)
        print(f"round {epoch + 1}: {right} of {len(check)} right", flush=True)
    model.save_pretrained(out); tokenizer.save_pretrained(out)


if __name__ == "__main__":
    main(sys.argv[1])
