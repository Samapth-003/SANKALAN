"""Downloads the two open models (46 MB, Apache 2.0) into the folder models: python get_models.py [FOLDER]

SMRITI works without them, and then searches by words only.
"""
import hashlib
import sys
import urllib.request
from pathlib import Path

HOME = "https://huggingface.co/"
FILES = {
    "all-MiniLM-L6-v2/model.onnx": ("sentence-transformers/all-MiniLM-L6-v2/resolve/1110a243fdf4706b3f48f1d95db1a4f5529b4d41/onnx/model_quint8_avx2.onnx", "b941bf19f1f1283680f449fa6a7336bb5600bdcd5f84d10ddc5cd72218a0fd21"),
    "all-MiniLM-L6-v2/tokenizer.json": ("sentence-transformers/all-MiniLM-L6-v2/resolve/1110a243fdf4706b3f48f1d95db1a4f5529b4d41/tokenizer.json", "be50c3628f2bf5bb5e3a7f17b1f74611b2561a3a27eeab05e5aa30f411572037"),
    "ms-marco-MiniLM-L-6-v2/model.onnx": ("cross-encoder/ms-marco-MiniLM-L6-v2/resolve/233902d25c440f23af6f7d6e94d2946bac0bee0a/onnx/model_quint8_avx2.onnx", "c80a8b34256ea453093d612e3ac48d3d965a0c0a48c7906709af8b8e28461bf9"),
    "ms-marco-MiniLM-L-6-v2/tokenizer.json": ("cross-encoder/ms-marco-MiniLM-L6-v2/resolve/233902d25c440f23af6f7d6e94d2946bac0bee0a/tokenizer.json", "d241a60d5e8f04cc1b2b3e9ef7a4921b27bf526d9f6050ab90f9267a1f9e5c66"),
}

if __name__ == "__main__":
    folder = Path(sys.argv[1] if len(sys.argv) > 1 else "models")
    for name, (address, code) in FILES.items():
        with urllib.request.urlopen(HOME + address, timeout=120) as reply:
            body = reply.read()
        if hashlib.sha256(body).hexdigest() != code:
            raise SystemExit(f"{name} is not the expected file")
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_bytes(body)
        print("Saved", folder / name)
