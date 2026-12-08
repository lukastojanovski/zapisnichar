"""Проверка збор-по-збор: оригинал (Whisper) против поправка (LLM).

Секоја разлика се прифаќа само ако помине проверките. Одбиените остануваат оригинал.
"""
import difflib
import re

FILLERS = {"а", "аа", "ааа", "ам", "мм", "ммм", "е", "ее", "овај", "значи"}
MAX_SPAN = 6          # една промена смее да зафати најмногу толку зборови
LINE_BUDGET = 0.25    # ако LLM смени повеќе од 25% од зборовите во ред -> ред одбиен


def norm(w: str) -> str:
    return re.sub(r"[.,!?;:„“\"'()]+", "", w.lower())


def digits(s: str) -> list[str]:
    return re.findall(r"\d+", s)


def check_change(old: list[str], new: list[str], gblob: str) -> str | None:
    o, n = " ".join(old), " ".join(new)
    if not new:
        return None if all(norm(w) in FILLERS for w in old) else "брише содржина"
    if not old:
        return "додава зборови"
    in_glossary = norm(n) in norm(gblob) if len(norm(n)) > 3 else False
    if digits(o) != digits(n) and not in_glossary:
        return "менува бројка"
    if len(old) > MAX_SPAN or len(new) > MAX_SPAN:
        return "препишува цел дел"
    sim = difflib.SequenceMatcher(None, o.lower(), n.lower()).ratio()
    if sim < (0.3 if in_glossary else 0.5):
        return f"премногу различно ({sim:.2f})"
    return None


def merge(original: str, corrected: str, gblob: str) -> tuple[str, list[dict], list[dict]]:
    """Враќа (конечен текст, прифатени промени, одбиени промени)."""
    a, b = original.split(), corrected.split()
    sm = difflib.SequenceMatcher(None, [norm(w) for w in a], [norm(w) for w in b], autojunk=False)
    out, accepted, rejected = [], [], []
    for op, i1, i2, j1, j2 in sm.get_opcodes():
        old, new = a[i1:i2], b[j1:j2]
        if op == "equal":
            out.extend(new)  # исти зборови, можеби поправена интерпункција
            continue
        reason = check_change(old, new, gblob)
        ch = {"old": " ".join(old), "new": " ".join(new)}
        if reason is None:
            out.extend(new)
            accepted.append(ch)
        else:
            out.extend(old)
            ch["reason"] = reason
            rejected.append(ch)

    # буџет: премногу промени во еден ред = препишување, не поправка
    changed = sum(len(c["old"].split()) or 1 for c in accepted)
    if a and changed / len(a) > LINE_BUDGET:
        for c in accepted:
            c["reason"] = "редот е препишан (премногу промени)"
        return original, [], rejected + accepted

    return " ".join(out), accepted, rejected
