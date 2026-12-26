"""Turns the trained model into the two small files of the folder model.

    python -m training.export FOLDER_OF_THE_TRAINED_MODEL
"""
import shutil
import sys
import tempfile
from pathlib import Path

import torch
from onnxruntime.quantization import QuantType, quantize_dynamic
from transformers import AutoModelForSequenceClassification, AutoTokenizer

OUT = Path(__file__).resolve().parent.parent / "model"


def main(folder):
    tokenizer = AutoTokenizer.from_pretrained(folder)
    model = AutoModelForSequenceClassification.from_pretrained(folder, dtype=torch.float32).eval()
    x = tokenizer(["Profit rises 5%", "The bank was fined"], return_tensors="pt", padding=True)
    axes = {name: {0: "batch", 1: "length"} for name in ("input_ids", "attention_mask", "token_type_ids")}
    with tempfile.TemporaryDirectory() as temporary:
        full = f"{temporary}/full.onnx"
        torch.onnx.export(model, (x["input_ids"], x["attention_mask"], x["token_type_ids"]), full, input_names=list(axes), output_names=["logits"],
                          dynamic_axes=axes | {"logits": {0: "batch"}}, opset_version=17, dynamo=False)
        OUT.mkdir(exist_ok=True)
        # reduce_range: older processors without the newest instructions give the same answers
        quantize_dynamic(full, str(OUT / "model.onnx"), weight_type=QuantType.QInt8, per_channel=True, reduce_range=True)
        tokenizer.save_pretrained(temporary)
        shutil.copy(f"{temporary}/tokenizer.json", OUT / "tokenizer.json")


if __name__ == "__main__":
    main(sys.argv[1])
