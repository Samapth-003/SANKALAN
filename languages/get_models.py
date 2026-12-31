"""Downloads the two open translation models into the models folder and makes them small (4.2 GB becomes 1.1 GB).

Both are IndicTrans2 of AI4Bharat, IIT Madras (MIT licence), in the version with rotary positions by Gumma, Chitale and Bali (NAACL 2025),
as converted by Adalat AI (MIT licence). Each file is fixed to one version and checked, so that a changed one cannot get in.
"""
import hashlib, shutil, tempfile, urllib.request
from pathlib import Path

from shrink import shrink

MODELS = Path(__file__).resolve().parent / 'models'
NAME = 'https://huggingface.co/adalat-ai/ct2-rotary-indictrans2-{}/resolve/{}/{}/ctranslate2_model/'
ENGLISH, INDIAN = '3cedc5cbcc740369b76201942a0f096fec7287fee039b55bdb956f301235b914', 'ac9257c8e76b8b607705b959cc3d075656ea33032f7a974e467b8941df6e98d4'
FILES = {
    'there': (NAME.format('en-indic-1B', '8c37885dce1ce268a1f098916b4306368af3e8aa', 'en-indic-1b-ct2'), {
        'model.bin': 'd50db5590d439f918e2ba1985280d140d965dff200c9cd963aea7893fbf1ec9f', 'config.json': 'b15de249013e6081d8e313e302073130648fe45d86d90aa849b3931bd0dbcbd2',
        'source_vocabulary.json': '111bb38f747c38b98b86ef234b4711a84362170720e28a512ec9dca452adc0dc', 'target_vocabulary.json': '0615a0c614f6d4d7ee79edf9ed4f75bfbf828f287063a6bd204e99faa6af2f9e',
        'vocab/model.SRC': ENGLISH, 'vocab/model.TGT': INDIAN}),
    'back': (NAME.format('indic-en-dist-200M', '524aade4f724dccbc6cd5ffb5e3c5c832a2baee4', 'indic-en-200m-ct2'), {
        'model.bin': 'a88c1c56918d267c4003279b2b3d4ed47f7e18a859d38ebb8491da6c422e4de8', 'config.json': '10874b31f398169314575b99a04560b6d8944fba1c7a0d96eb89f7676bf08979',
        'source_vocabulary.json': '26d1ba4b6e918bef2bdccf1e0370130a3d641d30f7a945898a00f56043a9d8ad', 'target_vocabulary.json': 'debadde275c3afb460bf97913d02959537a4e24350376b93f1cba878e3661453',
        'vocab/model.SRC': INDIAN, 'vocab/model.TGT': ENGLISH})}

def download(address, file, code):
    file.parent.mkdir(parents=True, exist_ok=True); seen = hashlib.sha256()
    with urllib.request.urlopen(address, timeout=60) as reply, open(file, 'wb') as out:
        while part := reply.read(1 << 20): seen.update(part); out.write(part)
    if seen.hexdigest() != code: raise SystemExit(f'{address} is not the expected file')

if __name__ == '__main__':
    for name, (address, files) in FILES.items():
        with tempfile.TemporaryDirectory() as folder:
            for f, code in files.items(): download(address + f, Path(folder) / f, code)
            shutil.rmtree(MODELS / name, ignore_errors=True); shrink(folder, MODELS / name)
    print('The models are in', MODELS)
