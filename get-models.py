"""Downloads the translation models from Mozilla for both apps. Run once, while online:  python get-models.py"""
import json
import shutil
import urllib.request
from pathlib import Path

BASE = "https://storage.googleapis.com/moz-fx-translations-data--303e-prod-translations-data/"
here = Path(__file__).parent
laptop, phone = here / "laptop" / "translate", here / "phone" / "public" / "translate"
phone.mkdir(parents=True, exist_ok=True)
for f in ("bergamot.js", "glue.js"):
    shutil.copy(laptop / f, phone / f)
shutil.copy(laptop / "engine.wasm.gz", phone / "engine.wasm.bin")
models = json.load(urllib.request.urlopen(BASE + "db/models.json"))["models"]
for pair in ("en-hi", "hi-en", "en-gu", "gu-en"):
    files = next(m for m in models[pair] if m["releaseStatus"].startswith("Release"))["files"]
    for ours, theirs in (("model", "model"), ("lex", "lexicalShortlist"), ("vocab", "vocab")):
        data = urllib.request.urlopen(BASE + files[theirs]["path"]).read()
        (laptop / f"{pair}.{ours}.gz").write_bytes(data)
        (phone / f"{pair}.{ours}.bin").write_bytes(data)
    print(pair, "ready")
