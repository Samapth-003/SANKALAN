"""Makes a CTranslate2 model four times smaller: each row of a large table becomes whole numbers from -127 to 127 and one scale.

    python shrink.py <folder with the model> <folder for the small one>

It is what CTranslate2 does itself when it opens a model with compute_type int8. Doing it once saves reading 4 GB in every update.
"""
import shutil, struct, sys
from pathlib import Path

import numpy as np

FLOAT32, INT8 = 0, 1

def shrink(source, target):
    source, target = Path(source), Path(target); target.mkdir(parents=True, exist_ok=True)
    for f in source.rglob('*'):
        if f.is_file() and f.name != 'model.bin': (target / f.relative_to(source)).parent.mkdir(parents=True, exist_ok=True); shutil.copy(f, target / f.relative_to(source))
    with open(source / 'model.bin', 'rb') as a, open(target / 'model.bin', 'wb') as b:
        number = lambda kind: struct.unpack('<' + kind, a.read(struct.calcsize(kind)))[0]
        text = lambda: a.read(number('H'))[:-1].decode()
        def write(name, shape, kind, data):
            n = name.encode() + b'\0'
            b.write(struct.pack('<H', len(n)) + n + struct.pack('<B', len(shape)) + struct.pack(f'<{len(shape)}I', *shape) + struct.pack('<BI', kind, len(data)) + data)
        version = number('I'); name = text(); revision, count = number('I'), number('I')
        n = name.encode() + b'\0'; b.write(struct.pack('<IH', version, len(n)) + n + struct.pack('<I', revision)); at = b.tell(); b.write(struct.pack('<I', 0)); written = 0
        for _ in range(count):
            name = text(); shape = [number('I') for _ in range(number('B'))]; kind = number('B'); data = a.read(number('I'))
            if kind == FLOAT32 and len(shape) == 2 and name.endswith('weight'):
                w = np.frombuffer(data, dtype='<f4').reshape(shape); top = np.abs(w).max(axis=1); scale = np.where(top == 0, 1, 127 / np.where(top == 0, 1, top)).astype('<f4')
                write(name, shape, INT8, np.rint(w * scale[:, None]).astype('i1').tobytes()); write(name + '_scale', [shape[0]], FLOAT32, scale.tobytes()); written += 2
            else: write(name, shape, kind, data); written += 1
        b.write(a.read()); b.seek(at); b.write(struct.pack('<I', written))                 # the rest is the list of second names

if __name__ == '__main__': shrink(*sys.argv[1:3])
