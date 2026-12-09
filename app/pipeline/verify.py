"""Проверка збор-по-збор: оригинал (Whisper) против поправка (LLM).

Секоја разлика се прифаќа само ако помине проверките. Одбиените остануваат оригинал.
"""
import difflib
import re

FILLERS = {"а", "аа", "ааа", "ам", "мм", "ммм", "е", "ее", "овај", "значи"}
DASHES = {"–", "—", "-"}
MAX_SPAN = 6          # една промена смее да зафати најмногу толку зборови
MAX_ADDED = 1         # замена смее да додаде најмногу толку зборови (освен ако е од речникот)
MAX_GAP = 1           # промени со најмногу толку непроменети зборови меѓу нив се проверуваат заедно
LINE_BUDGET = 0.25    # ако LLM смени повеќе од 25% од зборовите во ред -> ред одбиен


def norm(w: str) -> str:
    return re.sub(r"[.,!?;:„“\"'()]+", "", w.lower())


def words(ws: list[str]) -> list[str]:
    """Само вистинските зборови: тире „–“ и сама интерпункција не се бројат."""
    return [w for w in ws if norm(w) and norm(w) not in DASHES]


def digits(s: str) -> list[str]:
    return re.findall(r"\d+", s)


def check_change(old: list[str], new: list[str], gblob: str) -> str | None:
    o, n = " ".join(old), " ".join(new)
    ow, nw = words(old), words(new)
    if not nw:  # брише (или остава само тире/интерпункција)
        return None if all(norm(w) in FILLERS for w in ow) else "брише содржина"
    if not ow:
        return "додава зборови"
    nj = " ".join(norm(w) for w in nw)
    in_glossary = nj in norm(gblob) if len(nj) > 3 else False
    if digits(o) != digits(n) and not in_glossary:
        return "менува бројка"
    if len(nw) - len(ow) > MAX_ADDED and not in_glossary:
        return "додава зборови"
    if len(ow) > MAX_SPAN or len(nw) > MAX_SPAN:
        return "препишува цел дел"
    sim = difflib.SequenceMatcher(None, o.lower(), n.lower()).ratio()
    if sim < (0.3 if in_glossary else 0.5):
        return f"премногу различно ({sim:.2f})"
    return None


def protected_words(a: list[str], zasteteni: dict | None) -> list[bool]:
    """За секој збор од оригиналот: дали е име од речникот што LLM не смее да го смени.

    - во пар со соседен збор од истото име („маја тушевска“): секогаш
    - ред со големи букви: само ако е со голема буква („Васе“ да, „15ти маја“ не)
    - ред целосно со мали букви (Whisper без интерпункција): буквата не кажува ништо,
      па секогаш се штити. Ако тоа одбие исправна поправка, таа останува знаме
      „Предлог: …“ и записничарот ја прифаќа рачно.
    """
    if not zasteteni:
        return [False] * len(a)
    zb, parovi = zasteteni["zborovi"], zasteteni["parovi"]
    has_caps = any(ch.isupper() for w in a for ch in w)
    n = [norm(w) for w in a]
    out = []
    for i, w in enumerate(a):
        if n[i] not in zb:
            out.append(False)
            continue
        in_pair = (i > 0 and (n[i - 1], n[i]) in parovi) or \
                  (i + 1 < len(a) and (n[i], n[i + 1]) in parovi)
        out.append(in_pair or not has_caps or w[:1].isupper())
    return out


def group_opcodes(opcodes: list[tuple]) -> list[tuple]:
    """Соседни промени со најмногу MAX_GAP непроменети зборови меѓу нив -> една промена.

    Така не може половина да се прифати, а половина да се одбие:
    „избори менувања“ -> „избори и именувања“ е една одлука, не две.
    """
    out = []
    for op in opcodes:
        if op[0] != "equal" and len(out) >= 2 and out[-1][0] == "equal" \
                and out[-1][2] - out[-1][1] <= MAX_GAP and out[-2][0] != "equal":
            out.pop()
            prev = out.pop()
            op = ("replace", prev[1], op[2], prev[3], op[4])
        out.append(op)
    return out


def merge(original: str, corrected: str, gblob: str,
          zasteteni: dict | None = None) -> tuple[str, list[dict], list[dict]]:
    """Враќа (конечен текст, прифатени промени, одбиени промени)."""
    a, b = original.split(), corrected.split()
    prot = protected_words(a, zasteteni)
    sm = difflib.SequenceMatcher(None, [norm(w) for w in a], [norm(w) for w in b], autojunk=False)
    out, accepted, rejected = [], [], []
    for op, i1, i2, j1, j2 in group_opcodes(sm.get_opcodes()):
        old, new = a[i1:i2], b[j1:j2]
        if op == "equal":
            out.extend(new)  # исти зборови, можеби поправена интерпункција
            continue
        reason = check_change(old, new, gblob)
        # име од речникот во оригиналот не смее да исчезне („Васе“ -> „Веќе“)
        new_norm = {norm(w) for w in new}
        if reason is None and any(prot[i] and norm(a[i]) not in new_norm for i in range(i1, i2)):
            reason = "менува име од речникот"
        ch = {"old": " ".join(old), "new": " ".join(new)}
        if reason is None:
            out.extend(new)
            accepted.append(ch)
        else:
            out.extend(old)
            ch["reason"] = reason
            rejected.append(ch)

    # буџет: премногу промени во еден ред = препишување, не поправка
    changed = sum(len(words(c["old"].split())) or 1 for c in accepted)
    if a and changed / len(a) > LINE_BUDGET:
        for c in accepted:
            c["reason"] = "редот е препишан (премногу промени)"
        return original, [], rejected + accepted

    return " ".join(out), accepted, rejected
