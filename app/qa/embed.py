"""Embedding вектори преку OpenAI-компатибилен /embeddings (VEZILKA: qwen3-embedding-0.6b).

Променливи (иста шема како llm.py):
    EMBED_BASE_URL, EMBED_API_KEY, EMBED_MODEL   ако некоја ја нема -> LLM_*
    EMBED_MOCK=1   детерминистички лажни вектори (без мрежа), за тестови

Прашањето се праќа со упатство (Qwen3-Embedding), парчињата од транскриптот без.
Векторите се L2-нормализирани, па сличноста е vectors @ q.
"""
import hashlib
import os
import re
import threading
import time

import numpy as np

INSTRUKCIJA = "Instruct: Given a question about a municipal council session, retrieve the relevant passages\nQuery: "
MOCK_DIM = 256
_RED = threading.Lock()  # VEZILKA: едно барање во исто време по клуч и модел (инаку 429)


def _env(name: str) -> str | None:
    return os.environ.get(f"EMBED_{name}") or os.environ.get(f"LLM_{name}")


def is_mock() -> bool:
    return os.environ.get("EMBED_MOCK") == "1"


def dostapen() -> bool:
    """Има ли embedding: mock или поставени EMBED_MODEL и EMBED_API_KEY (клучот на LLM_* е за друг провајдер)."""
    return is_mock() or bool(os.environ.get("EMBED_MODEL") and os.environ.get("EMBED_API_KEY"))


def ime_model() -> str:
    return "mock" if is_mock() else (os.environ.get("EMBED_MODEL") or "")


def _normalizi(m: np.ndarray) -> np.ndarray:
    n = np.linalg.norm(m, axis=1, keepdims=True)
    return (m / np.where(n == 0, 1, n)).astype(np.float32)


def _mock(texts: list[str]) -> np.ndarray:
    """Вреќа од зборови (корен од 5 букви) хеширана во 256 димензии: детерминистичко и грубо „по значење“."""
    m = np.zeros((len(texts), MOCK_DIM), dtype=np.float32)
    for i, t in enumerate(texts):
        for w in re.findall(r"\w+", t.lower()):
            h = int(hashlib.md5(w[:5].encode()).hexdigest(), 16)
            m[i, h % MOCK_DIM] += 1.0
    return _normalizi(m)


def vektori(texts: list[str], timeout: float = 30) -> np.ndarray:
    if is_mock():
        return _mock(texts)
    from openai import OpenAI
    client = OpenAI(base_url=_env("BASE_URL") or None, api_key=_env("API_KEY"), timeout=timeout, max_retries=1)
    out = []
    for i in range(0, len(texts), 64):
        with _RED:
            for obid in range(3):
                try:
                    r = client.embeddings.create(model=os.environ.get("EMBED_MODEL"), input=texts[i:i + 64])
                    break
                except Exception as e:
                    if type(e).__name__ != "RateLimitError" or obid == 2:
                        raise
                    time.sleep(1)
        out.extend(d.embedding for d in sorted(r.data, key=lambda d: d.index))
    return _normalizi(np.array(out, dtype=np.float32))


def prasanje(q: str, timeout: float = 15) -> np.ndarray:
    return vektori([INSTRUKCIJA + q], timeout=timeout)[0]
