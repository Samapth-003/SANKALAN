"""Trains the model further on stories like those of the page, after training.train.

    python -m training.adapt TRAINED_FOLDER LABELS.json OUTPUT_FOLDER

LABELS.json is a list of {"title", "text", "y"}, where y is positive, negative or neutral. The texts belong to the
publishers and to the companies, so the file is not in this repository.
"""
import json
import math
import random
import sys

import torch
from transformers import AutoModelForSequenceClassification, AutoTokenizer

from training.train import LABELS, headlines

EPOCHS, BATCH, RATE, OLDER = 3, 16, 2e-5, 300      # OLDER: headlines of SEntFiN in each round, so that the model keeps what it knows


def main(folder, labels, out):
    torch.manual_seed(1); random.seed(1)
    own = [(". ".join(filter(None, (x["title"], x["text"]))), LABELS.index(x["y"])) for x in json.load(open(labels, encoding="utf-8"))]
    older = headlines("train") + headlines("validation")
    tokenizer = AutoTokenizer.from_pretrained(folder)
    model = AutoModelForSequenceClassification.from_pretrained(folder, dtype=torch.float32).train()
    optimizer = torch.optim.AdamW(model.parameters(), lr=RATE, weight_decay=.01)
    steps = EPOCHS * math.ceil((len(own) + OLDER) / BATCH)
    schedule = torch.optim.lr_scheduler.LambdaLR(optimizer, lambda s: min((s + 1) / (.1 * steps), max(0, (steps - s) / (.9 * steps))))
    for _ in range(EPOCHS):
        rows = own + random.sample(older, OLDER); random.shuffle(rows)
        chunks = [sorted(rows[i:i + BATCH * 10], key=lambda r: len(r[0])) for i in range(0, len(rows), BATCH * 10)]
        batches = [c[i:i + BATCH] for c in chunks for i in range(0, len(c), BATCH)]
        random.shuffle(batches)
        for batch in batches:
            x = tokenizer([t for t, _ in batch], return_tensors="pt", padding=True, truncation=True, max_length=96)
            loss = torch.nn.functional.cross_entropy(model(**x).logits, torch.tensor([y for _, y in batch]), label_smoothing=.05)
            loss.backward(); torch.nn.utils.clip_grad_norm_(model.parameters(), 1)
            optimizer.step(); optimizer.zero_grad(); schedule.step()
    model.eval().save_pretrained(out); tokenizer.save_pretrained(out)


if __name__ == "__main__":
    main(*sys.argv[1:4])
