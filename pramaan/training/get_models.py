"""Puts the two open models in the models folder, for a copy of PRAMAAN that came without them.

    pip install -r requirements-models.txt
    python -m training.get_models

The encoder is downloaded as it is. The nli model is converted to a smaller format, which needs PyTorch.
Only its word table is made smaller. Whole-number calculations can differ between processors.
"""
import hashlib
import os
import shutil
import tempfile
import urllib.request
from pathlib import Path

MODELS = Path(__file__).resolve().parent.parent / "models"
NLI, NLI_VERSION = "tasksource/deberta-small-long-nli", "9a77395d4d3751be9e2a69c4ae318491d9b3fffb"
ENCODER = "https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2/resolve/1110a243fdf4706b3f48f1d95db1a4f5529b4d41/"
ENCODER_FILES = {
    "model.onnx": ("onnx/model_quint8_avx2.onnx", "b941bf19f1f1283680f449fa6a7336bb5600bdcd5f84d10ddc5cd72218a0fd21"),
    "tokenizer.json": ("tokenizer.json", "be50c3628f2bf5bb5e3a7f17b1f74611b2561a3a27eeab05e5aa30f411572037")}


def get_encoder():
    folder = MODELS / "encoder"
    folder.mkdir(parents=True, exist_ok=True)
    for name, (path, code) in ENCODER_FILES.items():
        with urllib.request.urlopen(ENCODER + path, timeout=60) as reply:
            body = reply.read()
        if hashlib.sha256(body).hexdigest() != code:
            raise SystemExit(f"{name} is not the expected file")
        (folder / name).write_bytes(body)


def get_nli():
    import torch
    from onnxruntime.quantization import QuantType, quantize_dynamic
    from transformers import AutoModelForSequenceClassification, AutoTokenizer
    tokenizer = AutoTokenizer.from_pretrained(NLI, revision=NLI_VERSION)
    model = AutoModelForSequenceClassification.from_pretrained(NLI, revision=NLI_VERSION, dtype=torch.float32).eval()
    x = tokenizer(["Sales rose 5%.", "The bank cut rates."], ["Sales rose.", "The bank raised its rates in June."], return_tensors="pt", padding=True)
    axes = {"input_ids": {0: "batch", 1: "length"}, "attention_mask": {0: "batch", 1: "length"}, "logits": {0: "batch"}}
    with tempfile.TemporaryDirectory() as folder:
        torch.onnx.export(model, (x["input_ids"], x["attention_mask"]), f"{folder}/full.onnx", input_names=["input_ids", "attention_mask"],
                          output_names=["logits"], dynamic_axes=axes, opset_version=17, dynamo=False)
        quantize_dynamic(f"{folder}/full.onnx", f"{folder}/model.onnx", weight_type=QuantType.QInt8, op_types_to_quantize=["Gather"])
        tokenizer.save_pretrained(folder)
        (MODELS / "nli").mkdir(parents=True, exist_ok=True)
        for file in ("tokenizer.json", "model.onnx"):
            shutil.copy(f"{folder}/{file}", MODELS / "nli" / file)


if __name__ == "__main__":
    os.environ.setdefault("HF_HUB_DISABLE_XET", "1")
    get_encoder()
    get_nli()
    print("The models are in", MODELS)
