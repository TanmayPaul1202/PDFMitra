"""Translates text without internet, with the engine and the models Firefox uses. English, Hindi and Gujarati."""
import gzip
import json
import re

from .engines import resource

NAMES = {"en": "English", "hi": "Hindi", "gu": "Gujarati"}
_v8, _ready = None, set()


def language(text):
    """The language of a piece of text, seen from its letters. None when there is nothing to translate."""
    n = {"hi": len(re.findall("[\u0900-\u097f]", text)), "gu": len(re.findall("[\u0a80-\u0aff]", text)), "en": len(re.findall("[A-Za-z]", text)) * .5}
    best = max(n, key=n.get)
    return best if n[best] >= 1 else None


def _give(name, data):
    """Hand bytes to the engine."""
    view = _v8.eval(f"globalThis.{name} = new Uint8Array({len(data)}); {name}.buffer")
    memoryview(view).cast("B")[:] = data


def _read(name):
    return gzip.decompress(resource("translate", name + ".gz").read_bytes())


def _start(pairs):
    global _v8
    if _v8 is None:
        from py_mini_racer import MiniRacer
        _v8 = MiniRacer()
        _v8.eval(resource("translate", "bergamot.js").read_text("utf-8"))
        _give("wasm", _read("engine.wasm"))
        glue = json.dumps(resource("translate", "glue.js").read_text("utf-8"))
        _v8.eval(f"PMTranslate.start({glue}, wasm); wasm = null; 1")
    for p in pairs:
        if p not in _ready:
            for part in ("model", "lex", "vocab"):
                _give(part, _read(f"{p}.{part}"))
            _v8.eval(f"PMTranslate.load({p!r}, model, lex, vocab); model = lex = vocab = null; 1")
            _ready.add(p)


def translate(texts, source, target, step=lambda done, total: None):
    """A list of texts in, the same list translated out."""
    pairs = [f"{source}-{target}"] if "en" in (source, target) else [f"{source}-en", f"en-{target}"]
    _start(pairs)
    parts, owner = [], []
    for i, t in enumerate(texts):
        for s in re.split(r"(?<=[।?!])\s+", t) if source != "en" else [t]:
            if s.strip():
                parts.append(s.strip())
                owner.append(i)
    out = [[] for _ in texts]
    for k in range(0, len(parts), 12):
        step(k, len(parts))
        got = json.loads(_v8.eval(f"JSON.stringify(PMTranslate.run({json.dumps(pairs)}, {json.dumps(parts[k:k + 12])}))"))
        for i, s in zip(owner[k:k + 12], got):
            out[i].append(s.strip())
    return [" ".join(p) for p in out]
