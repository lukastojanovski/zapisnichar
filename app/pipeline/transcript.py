"""Читање и подготовка на транскрипт од Whisper.

Формат на влезот (еден ред на најмногу 30 секунди, пресечен во пауза):
    [00:18:30] текст ...
"""
import re

LINE_RE = re.compile(r"^\[(\d\d:\d\d:\d\d)\]\s*(.*)$")


def ts_to_sec(ts: str) -> int:
    h, m, s = map(int, ts.split(":"))
    return h * 3600 + m * 60 + s


def load(path: str) -> list[dict]:
    """Враќа листа редови: [{"ts": "00:18:30", "sec": 1110, "text": "..."}]."""
    lines = []
    with open(path, encoding="utf-8") as f:
        for raw in f:
            m = LINE_RE.match(raw.strip())
            if m and m.group(2).strip():
                lines.append({"ts": m.group(1), "sec": ts_to_sec(m.group(1)), "text": m.group(2).strip()})
    return lines


def cut_before_opening(lines: list[dict]) -> tuple[list[dict], list[dict]]:
    """Сè пред „ја отворам ... седница“ (химна, тишина, тестирање микрофон) се одделува."""
    for i, l in enumerate(lines):
        if re.search(r"\b(отвор|отвар)\w*", l["text"], re.I) and re.search(r"седниц", l["text"], re.I):
            return lines[:i], lines[i:]
    return [], lines


def dedupe_sentences(text: str) -> str:
    """Брише реченица што е повторена веднаш по себе (Whisper понекогаш ја повторува)."""
    parts = re.split(r"(?<=[.!?])\s+", text)
    out = []
    for p in parts:
        if out and p.strip().lower() == out[-1].strip().lower():
            continue
        out.append(p)
    return " ".join(out)


def full_text(lines: list[dict], field: str = "text") -> tuple[str, list[tuple[int, str]]]:
    """Го спојува транскриптот во еден текст и памти каде почнува секој ред.

    Потребно за пребарувања што преминуваат од еден ред во друг
    (пр. „16 за 12 против 1 воз“ | „оздржан“).
    """
    parts, starts, pos = [], [], 0
    for l in lines:
        starts.append((pos, l["ts"]))
        parts.append(l[field])
        pos += len(l[field]) + 1
    return " ".join(parts), starts


def ts_at(starts: list[tuple[int, str]], pos: int) -> str:
    """Кој timestamp одговара на позиција во спојениот текст."""
    cur = starts[0][1] if starts else "00:00:00"
    for p, ts in starts:
        if p > pos:
            break
        cur = ts
    return cur
