"""Индекс на седница: секоја linii[i].text е едно парче (~30 с), со време и точка.

Векторите се пресметуваат однапред и одат во Git (demo/<id>.emb.npz), за да нема чекање на студен старт:
    .venv\\Scripts\\python.exe -m app.qa.index bitola10 berovo12 aerodrom15 aerodrom3
Ако датотеката ја нема (или е од друг модел / друг текст), се пресметува при првото прашање и се чува во меморија.
"""
import hashlib
import os
import sys

import numpy as np

from . import embed

DEMO = os.path.join(os.path.dirname(__file__), "..", "..", "demo")
_KES: dict[str, dict] = {}


def tocka_na(rez: dict, sec: float) -> int | None:
    """Која точка тече во ова време (последната што почнала), None = пред точките."""
    n = None
    for t in sorted((t for t in rez["tocki"] if t.get("ts")), key=lambda t: _sec(t["ts"])):
        if _sec(t["ts"]) <= sec:
            n = t["n"]
    return n


def _sec(ts: str) -> int:
    h, m, s = (int(x) for x in ts.split(":"))
    return h * 3600 + m * 60 + s


def parcinja(rez: dict) -> list[dict]:
    return [{"i": i, "ts": l["ts"], "sec": l["sec"], "text": l["text"], "tocka": tocka_na(rez, l["sec"])}
            for i, l in enumerate(rez["linii"])]


def _otpecatok(texts: list[str]) -> str:
    return hashlib.sha1("\n".join(texts).encode("utf-8")).hexdigest()[:16]


def _pateka(sid: str) -> str:
    return os.path.join(DEMO, f"{sid}.emb.npz")


def indeks(sid: str, rez: dict) -> dict:
    """{"parcinja": [...], "v": np.ndarray (n x d)} — од кеш, од датотека или ново пресметано."""
    model = embed.ime_model()
    if sid in _KES and _KES[sid]["model"] == model:
        return _KES[sid]
    p = parcinja(rez)
    texts = [x["text"] for x in p]
    otp = _otpecatok(texts)
    v = None
    if not embed.is_mock() and os.path.exists(_pateka(sid)):
        z = np.load(_pateka(sid), allow_pickle=False)
        if str(z["model"]) == model and str(z["otpecatok"]) == otp and z["v"].shape[0] == len(texts):
            v = z["v"].astype(np.float32)
    if v is None:
        v = embed.vektori(texts, timeout=60)
    _KES[sid] = {"model": model, "parcinja": p, "v": v}
    return _KES[sid]


def baraj(sid: str, rez: dict, q: str, k: int = 5) -> list[dict]:
    """Топ k парчиња по сличност + соседните (пред и после), по ред на време."""
    ix = indeks(sid, rez)
    s = ix["v"] @ embed.prasanje(q)
    top = [int(i) for i in np.argsort(-s)[:k]]
    izbrani = sorted({j for i in top for j in (i - 1, i, i + 1) if 0 <= j < len(ix["parcinja"])})
    return [dict(ix["parcinja"][j], skor=round(float(s[j]), 3), top=j in top) for j in izbrani]


def zapisi(sid: str) -> None:
    import json
    rez = json.load(open(os.path.join(DEMO, f"{sid}.json"), encoding="utf-8"))
    texts = [x["text"] for x in parcinja(rez)]
    v = embed.vektori(texts, timeout=120)
    np.savez_compressed(_pateka(sid), v=v.astype(np.float16), model=embed.ime_model(),
                        otpecatok=_otpecatok(texts))
    print(f"{sid}: {v.shape[0]} парчиња, димензија {v.shape[1]} -> {_pateka(sid)}")


if __name__ == "__main__":
    if embed.is_mock() or not embed.dostapen():
        sys.exit("Потребен е вистински embedding: EMBED_MODEL и EMBED_API_KEY (без EMBED_MOCK).")
    for a in sys.argv[1:]:
        zapisi(a)
