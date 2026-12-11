"""Наоѓање гласања, присутни и точки во транскриптот — само со правила, без LLM.

Сè што се враќа има timestamp и цитат од транскриптот, за да може да се провери.
"""
import re

from .transcript import full_text, ts_at

NUM_WORDS = {
    "еден": 1, "една": 1, "едно": 1, "два": 2, "две": 2, "двајца": 2, "три": 3, "тројца": 3,
    "четири": 4, "четворица": 4, "пет": 5, "шест": 6, "седум": 7, "осум": 8, "девет": 9,
    "десет": 10, "единаесет": 11, "дванаесет": 12, "тринаесет": 13, "четиринаесет": 14,
    "петнаесет": 15, "шеснаесет": 16, "седумнаесет": 17, "осумнаесет": 18, "деветнаесет": 19,
    "дваесет": 20,
}
NUM = r"(\d+|" + "|".join(sorted(NUM_WORDS, key=len, reverse=True)) + r")"

# „констатирам ... усвоен/донесен/вметната“ = резултат од гласање
# „\w*статир“ ги фаќа и „констатирам“ и „Коста | статирам“ (збор пресечен меѓу два реда)
RESULT_RE = re.compile(
    r"\w*статир\w*(?:(?!статир)[^?!]){0,250}?\b(усвоен\w*|усвен\w*|усвој(?:ен|н)\w*|освоен\w*|освен|донесен\w*|вметн\w*|метн\w*|дополнет\w*)"
    r"|\bедногласно\b", re.I)
# каде почнува гласањето
START_RE = re.compile(r"(на гласање|гласање|крен\w*\s+рака|ко[јие]+\s+е\s+за|кој е за)", re.I)
# гол број од 1–2 цифри; редни броеви („15тата“, „15-тата“, „12-ти“) не се гласови
BARE_NUM = r"(?<![\w.])(\d{1,2})(?![\w])(?!-\w)"
PRESENT_RE =re.compile(r"(присутни се|присуствуваат|присутни)\s+" + NUM + r"\s+(советници|членови)", re.I)
# други начини да се каже бројот на присутни (по старото правило, кое има предност)
PRESENT_MORE = [
    re.compile(r"присутни\s+(?:се\s+)?(?:вкупно\s+)?" + NUM + r"\s+(?:од\s+(?:вкупно\s+)?\d+\s+)?(?:советници|членови|советника)", re.I),
    re.compile(NUM + r"\s+(?:од\s+(?:вкупно\s+)?\d+\s+)?(?:советници|членови)\s+(?:се\s+|сме\s+)?присутни", re.I),
    re.compile(r"присуствуваат\s+(?:вкупно\s+)?" + NUM + r"\b(?!\s*(?:години|минути|часот|%))", re.I),
    re.compile(r"(?:кворум|присуство)\w*\W+(?:\w+\W+){0,6}?" + NUM + r"\s+(?:од\s+\d+\s+)?(?:советници|членови)", re.I),
]


# ---------- приближно препознавање на клучни зборови ----------
# Наместо да се набројуваат грешките на Whisper („освен“, „усвен“, „невен ред“…), клучните зборови
# се бараат со дозволена мала разлика во буквите. Работи и за грешки што не сме ги виделе.
WORD_RE = re.compile(r"\w+")
CONFIRM = ["констатир", "утврдувам"]                      # „констатирам / констатира / констатираме“
ADOPT = ["усвоен", "усвоена", "усвоено", "усвоени", "донесен", "донесена", "донесено", "донесени",
         "прифатен", "прифатена", "прифатено", "изгласан", "изгласана", "изгласано",
         "вметнат", "вметната", "дополнет", "дополнета"]
NOT_ADOPT = ("усвојув", "донесув", "прифаќ", "вметнув", "дополнув", "освет")  # именки/други глаголи
SUBJECT = ("предлог", "одлук", "точк", "тучк", "ред", "записник", "решени", "програм", "дополнув", "заклуч")


def lev(a: str, b: str) -> int:
    """Растојание на Левенштајн (колку букви треба да се сменат)."""
    if a == b:
        return 0
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def is_confirm(w: str) -> bool:
    w = w.lower()
    return len(w) >= 7 and any(lev(w[:len(s)], s) <= 2 for s in CONFIRM)


def is_adopt(w: str) -> bool:
    w = w.lower()
    if len(w) < 5 or w.startswith(NOT_ADOPT):
        return False
    # најмногу 1 буква разлика: „освоен/усвен/усвојна“ да, „дневен“ (≠ „донесен“) не
    return any(lev(w, s) <= 1 or (len(w) > len(s) and lev(w[:len(s)], s) <= 1) for s in ADOPT)


class Span:
    """Ист облик како re.Match (start/end) за резултатите од приближното барање."""
    def __init__(self, a: int, b: int):
        self.a, self.b = a, b

    def start(self) -> int:
        return self.a

    def end(self) -> int:
        return self.b


def fuzzy_results(text: str) -> list[Span]:
    """Резултати од гласање со приближно препознавање:
    A) „констатирам … усвоен/донесен/прифатен/изгласан…“ (до 250 знаци, без „?“ или „!“ меѓу нив)
    B) без „констатирам“: „<предлог/одлука/точка/ред…> е усвоен(а) со N гласа / едногласно“."""
    toks = [(m.start(), m.end(), m.group(0)) for m in WORD_RE.finditer(text)]
    out = []
    for k, (a, b, w) in enumerate(toks):
        if is_confirm(w):
            for a2, b2, w2 in toks[k + 1:k + 60]:
                if a2 - b > 250 or re.search(r"[?!]", text[b:a2]) or is_confirm(w2):
                    break
                if is_adopt(w2):
                    out.append(Span(a, b2))
                    break
        elif is_adopt(w):
            before = toks[max(0, k - 6):k]
            after = text[b:b + 60].lower()
            subj = next((t for t in before if t[2].lower().startswith(SUBJECT)), None)
            if subj and re.search(r"\b(е|се)\s*$", text[max(0, a - 6):a].lower()) and \
                    re.search(r"(со\s+" + NUM + r"\s+глас|едногласно)", after, re.I):
                out.append(Span(subj[0], b))
    return out


def all_results(text: str) -> list:
    """Сите резултати: старите правила (RESULT_RE) + приближните, без двојни."""
    found = list(RESULT_RE.finditer(text))
    for s in fuzzy_results(text):
        if not any(m.start() - 300 <= s.start() <= m.end() + 50 for m in found):
            found.append(s)
    return sorted(found, key=lambda m: m.start())


def to_int(s: str) -> int | None:
    if s is None:
        return None
    s = s.lower()
    return int(s) if s.isdigit() else NUM_WORDS.get(s)


def _first(pattern: str, text: str) -> int | None:
    m = re.search(pattern, text, re.I)
    return to_int(m.group(1)) if m else None


def parse_counts(window: str) -> dict:
    """Ги вади ЗА / ПРОТИВ / ВОЗДРЖАНИ од делот на гласањето. None = не е кажано."""
    za = _first(r"со\s+" + NUM + r"\s+глас", window)                 # „со 13 гласа за“
    if za is None:
        za = _first(r"\b" + NUM + r"\s+(?:гласа\s+|гласови\s+)?за\b", window)  # „28 за“, „13 гласа за“
    if za is None:
        nums = re.findall(BARE_NUM, window)                              # „14. ... Васе, да, 15.“
        za = int(nums[-1]) if nums else None

    protiv = _first(NUM + r"\s+против", window)
    vozd = _first(NUM + r"\s+воз", window)
    if re.search(r"против и воздрж\w* нема", window, re.I):
        protiv, vozd = protiv or 0, vozd or 0
    if protiv is None and re.search(r"против\??\s*(не\b|нема)", window, re.I):
        protiv = 0
    if vozd is None and re.search(r"воздрж\w*\??\s*(не\b|нема)", window, re.I):
        vozd = 0
    return {"za": za, "protiv": protiv, "vozdrzani": vozd}


def find_votes(lines: list[dict]) -> list[dict]:
    # гласањата се вадат од оригиналниот текст, не од поправениот од LLM
    text, starts = full_text(lines, "original")
    votes, last_end = [], 0
    for m in all_results(text):
        if isinstance(m, Span) and m.start() < last_end:  # приближно најдено, а веќе е во претходното гласање
            continue
        # почеток на гласањето: последниот „ставам на гласање / крене рака“ пред резултатот
        begin = max(last_end, m.start() - 400)
        s = None
        for sm in START_RE.finditer(text, begin, m.start()):
            s = sm.start()
        begin = s if s is not None else max(last_end, m.start() - 150)
        # крај: до крајот на реченицата со резултатот
        end_m = re.search(r"[.?!]", text[m.end():m.end() + 200])
        end = m.end() + (end_m.end() if end_m else 120)
        window = text[begin:end]
        counts = parse_counts(window)
        votes.append({
            "ts": ts_at(starts, m.start()),
            "pos": m.start(),
            **counts,
            "citat": window.strip(),
            "broj_izgovoren": counts["za"] is not None and bool(re.search(r"\d|" + NUM, window)),
        })
        last_end = end
    # „broj_izgovoren“ = дали во самото гласање има бројка
    for v in votes:
        v["broj_izgovoren"] = bool(re.search(BARE_NUM, v["citat"])) or \
            bool(re.search(r"\b(" + "|".join(NUM_WORDS) + r")\s+(гласа|за\b)", v["citat"], re.I))
        if not v["broj_izgovoren"]:
            v["za"] = None
    return votes


# повик за гласање: ако по него не е најден резултат, гласањето можеби е пропуштено
CALL_RE = re.compile(r"(ставам на гласање|ставаме на гласање|став\w*\s+(?:\w+\s+){0,4}на\s+гласање|кој\s+е\s+за\b"
                     r"|крен\w*\s+рака|пристапуваме\s+кон\s+гласање|гласаме)", re.I)


def find_unresolved(lines: list[dict], votes: list[dict]) -> list[dict]:
    """Повици за гласање по кои во следните ~700 знаци нема препознат резултат (без двојни)."""
    text, starts = full_text(lines, "original")
    out, last = [], -10_000
    for m in CALL_RE.finditer(text):
        p = m.start()
        if p - last < 700:
            continue
        last = p
        if not any(p - 50 <= v["pos"] <= p + 700 for v in votes):
            out.append({"ts": ts_at(starts, p), "pos": p, "citat": text[max(0, p - 60):p + 240].strip()})
    return out


def find_present(lines: list[dict]) -> dict:
    text, starts = full_text(lines)
    m = PRESENT_RE.search(text)
    if m:
        return {"broj": to_int(m.group(2)), "ts": ts_at(starts, m.start()), "citat": m.group(0)}
    found = [x for x in (p.search(text) for p in PRESENT_MORE) if x]
    if found:
        m = min(found, key=lambda x: x.start())  # најраното спомнување
        broj = to_int(m.group(1))
        if broj and 3 <= broj <= 99:
            return {"broj": broj, "ts": ts_at(starts, m.start()), "citat": m.group(0)}
    return {"broj": None, "ts": None, "citat": None}


# ---------- точки ----------
ORD = ["прв", "втор", "трет", "четврт", "петт", "шест", "седм", "осм", "деветт", "десетт",
       "единаесетт", "дванаесетт", "тринаесетт", "четиринаесетт", "петнаесетт",
       "шеснаесетт", "седумнаесетт", "осумнаесетт", "деветнаесетт", "дваесетт"]
CARD = ["еден|една|1", "два|2", "три|3", "четири|4", "пет|5", "шест|6", "седум|седу|7", "осум|8",
        "девет|9", "десет|10", "единаесет|11", "дванаесет|12", "тринаесет|13", "четиринаесет|14", "петнаесет|15",
        "шеснаесет|16", "седумнаесет|17", "осумнаесет|18", "деветнаесет|19", "дваесет|20"]
# „дневниот ред е усвоен“ / „е усвоен дневниот ред“ (машки род; „точката е усвоена“ не се брои)
AGENDA_VOTE_RE = re.compile(
    r"(дневн|невен|нивн|денен)\w*\s+ред\w*\s+(за\s+\S+\s+(\S+\s+)?)?(е\s+)?(усвоен|освен|освоен)\b"
    r"|(усвоен|освен|освоен)\s+(е\s+)?(дневн|невен|нивн|денен)\w*\s+ред", re.I)
TRANSITION_RE = re.compile(r"(минуваме|преминуваме|приминуваме|менуваме|сме на"
                           r"|продолжуваме|преминувам|минувам|следна(?:та)?\s+точка|под\s+точка)", re.I)


def is_agenda_vote(citat: str) -> bool:
    """„дневниот ред е усвоен“ и со грешки на Whisper („невен ред“, „нивниот ред … освен“)."""
    if AGENDA_VOTE_RE.search(citat):
        return True
    toks = [w.lower() for w in WORD_RE.findall(citat)]
    masc = lambda w: is_adopt(w) and w.endswith(("н", "т"))  # „дневниот ред е усвоен“ (машки род)
    for k, (t1, t2) in enumerate(zip(toks, toks[1:])):
        if not (t2.startswith("ред") and lev(t1[:5], "дневн") <= 2):
            continue
        if any(t.startswith(("точк", "тучк")) for t in toks[max(0, k - 4):k]):
            continue  # „точката од дневниот ред е усвоена“ = гласање за точка
        if any(masc(w) for w in toks[k + 2:k + 8]):
            return True
    return False


def _item_re(n: int) -> re.Pattern:
    card, ordn = CARD[n - 1], ORD[n - 1]
    return re.compile(rf"(т[оу]чк\w*\s+(број\s+)?({card})\b|\b{ordn}\w*\s+т[оу]чк)", re.I)


def find_items(lines: list[dict], agenda: list[str], votes: list[dict]) -> list[dict]:
    """За секоја точка од дневниот ред: каде е најавена и дали има гласање."""
    text, starts = full_text(lines, "original")  # истиот текст како во find_votes (позициите се совпаѓаат)
    result_positions = [v["pos"] for v in votes]
    # точките се бараат дури по гласањето за дневниот ред (пред тоа само се читаат)
    agenda_votes = [v["pos"] for v in votes if is_agenda_vote(v["citat"])]
    items, cursor = [], (agenda_votes[-1] if agenda_votes else 0)
    for n, title in enumerate(agenda, 1):
        if n > len(CARD):
            break
        found = None
        for m in _item_re(n).finditer(text, cursor):
            before = text[max(0, m.start() - 40):m.start()]
            after_result = any(0 < m.start() - p < 450 for p in result_positions)
            if TRANSITION_RE.search(before) or after_result:
                found = m
                break
        items.append({"n": n, "naslov": title, "pos": found.start() if found else None,
                      "ts": ts_at(starts, found.start()) if found else None})
        if found:
            cursor = found.end()
    # гласања по точка: сè меѓу најавата на точката и најавата на следната
    for i, it in enumerate(items):
        if it["pos"] is None:
            it["glasanja"] = []
            continue
        nxt = next((x["pos"] for x in items[i + 1:] if x["pos"] is not None), len(text) + 1)
        it["glasanja"] = [v for v in votes if it["pos"] <= v["pos"] < nxt]
    return items
