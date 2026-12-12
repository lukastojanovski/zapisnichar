"""Одговор на прашање за една седница: факти од правилата + извадоци од снимката -> LLM -> проверка во код.

Правила (CLAUDE.md):
  - бројките за гласања и присутни се од rezultat.json (votes.py), LLM-от само ги пренесува;
  - што не е кажано не се измислува: „Не го најдов ова во снимката“;
  - кодот проверува секоја бројка, име и временска ознака во одговорот; што не се совпаѓа се вади.

Режим (QA_REZIM): „embed“ = топ парчиња по сличност (ако има embedding), „cel“ = целиот транскрипт.
Без EMBED_* се користи „cel“. LLM: chat(..., prefix="QA") -> QA_* или LLM_*.
"""
import json
import os
import re

from ..pipeline import llm
from . import embed, index

NE_NAJDOV = "Не го најдов ова во снимката."
NE_KAZANO = "не е кажано"

SYSTEM = """Одговараш на прашања за една седница на општински совет, на македонски јазик.
Правила:
1. Користи САМО ФАКТИ и ИЗВАДОЦИ подолу. Ништо друго не знаеш за седницата.
2. Бројките за присутни и гласања препиши ги САМО од ФАКТИ. Не собирај, не одземај и не измислувај бројки. Смееш да споредиш бројки од ФАКТИ (пр. која точка има најмногу).
3. Ако во ФАКТИ пишува „не е кажано“, кажи дека бројот не е кажан во снимката. Не погодувај и не пишувај никаква бројка за тоа, ниту 0 (и „нема против“ без бројка не значи 0).
4. Ако одговорот го нема во ФАКТИ и ИЗВАДОЦИ, одговори точно: „Не го најдов ова во снимката.“
5. Кратко: од 1 до 4 реченици. Без наслови, без листи.
6. Во „izvori“ наведи ги временските ознаки (hh:mm:ss) од ФАКТИ или ИЗВАДОЦИ на кои се темели одговорот.
7. Прашањето може да е напишано на латиница („kolku glasale za tocka 2“) или со печатни грешки: разбери го по смисла и одговори на кирилица.
8. Ако прашањето се надоврзува на претходното („таа точка“, „тоа“, „објасни повеќе“), користи го ПРЕТХОДНИОТ РАЗГОВОР за да разбереш за што се прашува, но одговорот пак земи го само од ФАКТИ и ИЗВАДОЦИ.
9. Транскриптот не ги означува говорниците. Не тврди кој што рекол или направил, освен ако тоа јасно произлегува од текстот (пр. „Повели градоначалник“ значи дека следниот говорник е градоначалникот). Седницата ја отвора и води претседателот (претседавачот) на Советот, освен ако е кажано поинаку.
Врати САМО JSON: {"odgovor": "...", "izvori": ["hh:mm:ss"]}"""


def _br(x) -> str:
    return NE_KAZANO if x is None else str(x)


def fakti(rez: dict) -> list[dict]:
    """Структурирани факти од правилата, секој со временска ознака: [{"ts", "text"}]."""
    out = []
    p = rez.get("prisutni") or {}
    if p.get("broj") is not None:
        out.append({"ts": p.get("ts"), "text": f"Присутни советници: {p['broj']}."})
    else:
        out.append({"ts": None, "text": f"Присутни советници: {NE_KAZANO} во снимката."})
    vo_tocka = {ts: t for t in rez["tocki"] for ts in (t.get("glasanja") or [])}
    for t in rez["tocki"]:
        out.append({"ts": t.get("ts"), "text": f"Точка {t['n']}: {t['naslov']}" + ("" if t.get("ts") else " (не е најдена во снимката)")})
    for g in rez["glasanja"]:
        t = vo_tocka.get(g["ts"])
        za = f"ЗА {_br(g['za'])}"
        kade = f"по точка {t['n']}" if t else "пред точките (дневен ред, записник и сл.)"
        out.append({"ts": g["ts"], "text": f"Гласање {kade}: {za}, ПРОТИВ {_br(g['protiv'])}, ВОЗДРЖАНИ {_br(g['vozdrzani'])}. "
                                           f"Цитат: „{(g.get('citat') or '').strip()[:160]}“"})
    for o in rez.get("oznaki") or []:
        if o.get("tip") in ("broj_ne_e_izgovoren", "prisutni_nepoznato", "moguce_glasanje", "tocka_ne_e_najdena"):
            out.append({"ts": o.get("ts"), "text": f"Напомена: {o['poraka']}"})
    return out


def _kontekst(fk: list[dict], parc: list[dict]) -> str:
    f = "\n".join(f"[{x['ts']}] {x['text']}" if x["ts"] else f"[без време] {x['text']}" for x in fk)
    p = "\n".join(f"[{x['ts']}] ({'точка ' + str(x['tocka']) if x['tocka'] else 'пред точките'}) {x['text']}" for x in parc)
    return f"ФАКТИ (од правилата, точни):\n{f}\n\nИЗВАДОЦИ ОД СНИМКАТА:\n{p}"


def _json(txt: str) -> dict:
    m = re.search(r"\{.*\}", txt, re.S)
    try:
        d = json.loads(m.group(0)) if m else {}
    except json.JSONDecodeError:
        d = {}
    return {"odgovor": str(d.get("odgovor") or "").strip(), "izvori": [str(x) for x in (d.get("izvori") or [])]}


def proveri(odgovor: str, kontekst: str) -> tuple[str, list[str]]:
    """Ги вади речениците со бројка или име што ги нема во контекстот. Враќа (прочистен одговор, проблеми)."""
    kl = kontekst.lower()
    broevi = set(re.findall(r"\d+", kontekst.replace(".", " ").replace(",", " ")))
    ostanati, problemi = [], []
    for r in re.split(r"(?<=[.!?])\s+", odgovor.strip()):
        lose = [b for b in re.findall(r"\d+", r.replace(".", " ").replace(",", " ")) if b not in broevi]
        for m in re.finditer(r"(?<!^)(?<=\s)([А-ЯЃЌЉЊЏЅЈ][а-яѓќљњџѕј]{3,})", r):
            w = m.group(1).lower()
            if w[:max(4, len(w) - 3)] not in kl:
                lose.append(m.group(1))
        if lose:
            problemi.append(f"„{r}“: {', '.join(lose)} го нема во снимката")
        else:
            ostanati.append(r)
    return " ".join(ostanati).strip(), problemi


def _video(rez: dict, ts: str) -> str | None:
    url = rez["meta"].get("video")
    if not url:
        return None
    return f"{url}{'&' if '?' in url else '?'}t={index._sec(ts)}s"


def rezim() -> str:
    r = os.environ.get("QA_REZIM", "embed")
    return "embed" if r == "embed" and embed.dostapen() else "cel"


LAT = [("dzh", "џ"), ("dž", "џ"), ("gj", "ѓ"), ("kj", "ќ"), ("lj", "љ"), ("nj", "њ"), ("dz", "ѕ"), ("zh", "ж"), ("ch", "ч"), ("sh", "ш"),
       ("ž", "ж"), ("č", "ч"), ("š", "ш"), ("ć", "ќ"), ("đ", "ѓ"), ("a", "а"), ("b", "б"), ("v", "в"), ("g", "г"), ("d", "д"), ("e", "е"),
       ("z", "з"), ("i", "и"), ("j", "ј"), ("k", "к"), ("l", "л"), ("m", "м"), ("n", "н"), ("o", "о"), ("p", "п"), ("r", "р"), ("s", "с"),
       ("t", "т"), ("u", "у"), ("f", "ф"), ("h", "х"), ("c", "ц"), ("w", "в"), ("y", "ј"), ("q", "ќ"), ("x", "кс")]


def kirilica(t: str) -> str | None:
    """Прашање на латиница -> кирилица (за пребарувањето и како помош на моделот). None ако е веќе на кирилица."""
    lat = len(re.findall(r"[A-Za-zčćđšžČĆĐŠŽ]", t))
    if lat < max(3, len(re.findall(r"[А-Яа-яЃЌЉЊЏЅЈѓќљњџѕј]", t))):
        return None
    out, i, low = [], 0, t.lower()
    while i < len(t):
        for a, b in LAT:
            if low.startswith(a, i):
                out.append(b.upper() if t[i].isupper() else b)
                i += len(a)
                break
        else:
            out.append(t[i])
            i += 1
    return "".join(out)


def _istorija(ist: list[dict] | None) -> list[dict]:
    """Последните 3 прашања и одговори од разговорот (скратени), за прашања што се надоврзуваат."""
    out = []
    for x in (ist or [])[-3:]:
        q, a = str(x.get("prasanje") or "")[:300].strip(), str(x.get("odgovor") or "")[:600].strip()
        if q:
            out.append({"prasanje": q, "odgovor": a})
    return out


def odgovori(sid: str, rez: dict, prasanje: str, istorija: list[dict] | None = None) -> dict:
    fk = fakti(rez)
    ist = _istorija(istorija)
    # пребарувањето го зема и претходното прашање: „За што е таа точка?“ сама нема што да најде
    kir = kirilica(prasanje)
    baranje = " ".join([x["prasanje"] for x in ist[-1:]] + [kir or prasanje])
    rz = rezim()
    if rz == "embed":
        try:
            parc = index.baraj(sid, rez, baranje)
        except Exception:  # embedding недостапен (мрежа, клуч): резервно, целиот транскрипт
            rz, parc = "cel", index.parcinja(rez)
    else:
        parc = index.parcinja(rez)
    kontekst = _kontekst(fk, parc)

    if llm.is_mock():  # без LLM: првото најсродно парче (за тест на рутата и проверката)
        prv = next((x for x in parc if x.get("top")), parc[0] if parc else None)
        d = {"odgovor": f"Најблиску до прашањето е изјавата во {prv['ts']}." if prv else NE_NAJDOV,
             "izvori": [prv["ts"]] if prv else []}
    else:
        razg = "".join(f"П: {x['prasanje']}\nО: {x['odgovor']}\n" for x in ist)
        razg = f"\n\nПРЕТХОДЕН РАЗГОВОР:\n{razg}" if razg else ""
        pr = f"{prasanje}\n(на кирилица, автоматски: {kir})" if kir else prasanje
        d = _json(llm.chat(SYSTEM, f"{kontekst}{razg}\n\nПРАШАЊЕ: {pr}", prefix="QA", timeout=45))

    # проверка: само наспроти фактите, извадоците и прашањата (претходните одговори не се извор)
    odg, problemi = proveri(d["odgovor"], kontekst + "\n" + prasanje + "\n" + (kir or "") + "\n" + " ".join(x["prasanje"] for x in ist))
    pronajden = bool(odg) and "не го најдов" not in odg.lower()
    if not pronajden:
        odg = NE_NAJDOV

    # извори: само временски ознаки што ги има во контекстот
    poznati = {x["ts"]: x["text"] for x in parc}
    for x in fk:
        if x["ts"]:
            poznati.setdefault(x["ts"], x["text"])
    izvori = []
    for ts in dict.fromkeys(d["izvori"]):
        if pronajden and ts in poznati:
            izvori.append({"ts": ts, "citat": poznati[ts][:220], "video": _video(rez, ts)})
    return {"odgovor": odg, "izvori": izvori, "ai": True, "pronajden": pronajden,
            "rezim": rz, "provereno": problemi}
