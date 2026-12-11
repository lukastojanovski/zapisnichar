"""Резиме на дискусијата по точка — LLM пишува нацрт, кодот проверува.

    .venv\\Scripts\\python.exe -m app.pipeline.diskusija aerodrom15            (сите точки)
    .venv\\Scripts\\python.exe -m app.pipeline.diskusija aerodrom15 1 3        (само точки 1 и 3)

Чита и дополнува data/sednici/<id>/rezultat.json (клуч "diskusii"), без повторна поправка на текстот.
Моделот е DISK_MODEL (ако го нема -> LLM_MODEL). Со LLM_MOCK=1 нема резиме.

Правила (CLAUDE.md): резимето е само нацрт за записничарот. Гласањата и бројките за гласање
НЕ се во резимето — нив ги става кодот (votes.py). Што не е кажано не се измислува:
секоја бројка и секое име во резимето мора да го има во текстот на точката, инаку -> "proverka".
"""
import json
import os
import re
import sys

from . import glossary, llm

DATA = os.path.join(os.path.dirname(__file__), "..", "..", "data")
NEMA = "НЕМА ДИСКУСИЈА"


def system_prompt(g: dict) -> str:
    return f"""Ти си записничар на седница на Советот на Општина {g['opstina']}.
Од транскриптот на една точка од дневниот ред пишуваш дел „дискусија“ за официјалниот записник.

ПРАВИЛА:
- Литературен македонски, трето лице, минато време: „Советникот Х праша…“, „Градоначалникот одговори…“.
- Само она што е кажано во транскриптот. Ништо не додавај, не толкувај и не заклучувај.
- Без резултат од гласањето и без бројки за гласови (тоа го пишува друг дел од записникот).
- Не го повторувај насловот на точката.
- Имиња пиши точно како во РЕЧНИКОТ. Ако не е јасно кој зборува, напиши ја улогата („еден советник“, „претставник од администрацијата“), не погодувај име.
- Кратко и по ред: 2–8 реченици, според тоа колку е долга дискусијата.
- Транскриптот е од автоматско препознавање говор и има грешки; ако дел не е јасен, изостави го.
- Транскриптот може да почнува или завршува со делови од соседна точка — опиши САМО ја оваа точка.
- Ако по точката зборувал само претседавачот (најава, „дали некој бара збор“, гласање) или само
  известителот го прочитал извештајот без прашања, напиши кратко само тоа (пр. „Известителот го
  прочита извештајот на Комисијата.“). Ако нема ништо освен најава и гласање, врати точно: {NEMA}
- Врати само текстот на дискусијата, без наслов и без објаснувања.

РЕЧНИК (имиња и функции):
{chr(10).join('- ' + t for t in g['iminja'])}
"""


def segment(rez: dict, n: int) -> tuple[str, str, str] | None:
    """Текстот на точка n: од нејзината најава до нејзиното гласање (вклучително).

    Без гласање: до најавата на следната точка. Враќа (од_ts, до_ts, текст).
    """
    tocki = rez["tocki"]
    t = next(x for x in tocki if x["n"] == n)
    if t["ts"] is None:
        return None
    linii = rez["linii"]
    od = next(i for i, l in enumerate(linii) if l["ts"] == t["ts"])
    if t["glasanja"]:
        do = max(i for i, l in enumerate(linii) if l["ts"] == t["glasanja"][-1]) + 1
    else:
        sledna = next((x["ts"] for x in tocki if x["ts"] and x["ts"] > t["ts"]), None)
        do = next((i for i, l in enumerate(linii) if l["ts"] == sledna), len(linii))
    do = max(do, od + 1)
    del_ = linii[od:do]
    return del_[0]["ts"], del_[-1]["ts"], "\n".join(f"[{l['ts']}] {l['text']}" for l in del_)


def segment_pred(rez: dict) -> tuple[str, str, str] | None:
    """Делот пред точките (n=0): од отворањето до последното гласање пред првата точка.

    Тука е дискусијата по дневниот ред (предлози за дополнување, процедурални прашања).
    """
    linii = rez["linii"]
    prva = min((t["ts"] for t in rez["tocki"] if t["ts"]), default=None)
    pred = [g["ts"] for g in rez["glasanja"] if prva is None or g["ts"] < prva]
    if not linii or not pred:
        return None
    do = max(i for i, l in enumerate(linii) if l["ts"] == max(pred)) + 1
    del_ = linii[:do]
    return del_[0]["ts"], del_[-1]["ts"], "\n".join(f"[{l['ts']}] {l['text']}" for l in del_)


PRED_UPATSTVO = ("ОВА Е ДЕЛОТ ПРЕД ТОЧКИТЕ (дискусија по дневниот ред): опиши кој предложил дополнување или "
                 "измена на дневниот ред и со кое образложение, кој реплицирал и што одговорил претседавачот. "
                 "Може до 12 реченици ако дискусијата е долга. Без резултати од гласањата.")


def proveri(rezime: str, izvor: str, g: dict) -> list[str]:
    """Бројки и имиња во резимето што ги нема во текстот на точката (ниту во речникот)."""
    problemi = []
    izvor_l = izvor.lower()
    izvor_broevi = set(re.findall(r"\d+", izvor.replace(".", "").replace(",", "")))
    for b in re.findall(r"\d+", rezime.replace(".", "").replace(",", "")):
        if b not in izvor_broevi:
            problemi.append(f"бројката {b} ја нема во снимката")
    recnik = " ".join(g["iminja"] + g["zborovi"] + g.get("mesta", []) + g["tocki"]).lower()
    for m in re.finditer(r"(?<![.!?]\s)(?<!^)\b([А-ЯЃЌЉЊЏЅЈ][а-яѓќљњџѕј]{3,})", rezime):
        w = m.group(1).lower()
        koren = w[:max(4, len(w) - 3)]  # „Ристески“ / „Ристескиот“ -> ист корен
        if koren not in izvor_l and koren not in recnik:
            problemi.append(f"„{m.group(1)}“ го нема во снимката")
    return list(dict.fromkeys(problemi))


def napravi(rez: dict, g: dict, tocki: list[int] | None = None, on_progress=print) -> list[dict]:
    if llm.is_mock():
        return []
    system = system_prompt(g)
    out = []
    seg = segment_pred(rez) if (not tocki or 0 in tocki) else None
    if seg:
        od, do, izvor = seg
        on_progress(f"Дискусија: пред точките ({od}–{do})")
        tekst = llm.chat(system, f"{PRED_UPATSTVO}\n\nТРАНСКРИПТ:\n{izvor}", prefix="DISK").strip()
        nema = tekst.strip(" .").upper() == NEMA
        out.append({"n": 0, "od": od, "do": do, "tekst": "" if nema else tekst, "nema": nema,
                    "proverka": [] if nema else proveri(tekst, izvor, g),
                    "model": os.environ.get("DISK_MODEL") or os.environ.get("LLM_MODEL")})
    for t in rez["tocki"]:
        if tocki and t["n"] not in tocki:
            continue
        seg = segment(rez, t["n"])
        if seg is None:
            continue
        od, do, izvor = seg
        on_progress(f"Дискусија: точка {t['n']} ({od}–{do})")
        user = f"ТОЧКА {t['n']}: {t['naslov']}\n\nТРАНСКРИПТ:\n{izvor}"
        tekst = llm.chat(system, user, prefix="DISK").strip()
        nema = tekst.strip(" .").upper() == NEMA
        out.append({"n": t["n"], "od": od, "do": do, "tekst": "" if nema else tekst, "nema": nema,
                    "proverka": [] if nema else proveri(tekst, izvor, g),
                    "model": os.environ.get("DISK_MODEL") or os.environ.get("LLM_MODEL")})
    return out


if __name__ == "__main__":
    sid, *br = sys.argv[1:]
    folder = os.path.join(DATA, "sednici", sid)
    path = os.path.join(folder, "rezultat.json")
    rez = json.load(open(path, encoding="utf-8"))
    agenda = glossary.load_agenda(os.path.join(folder, "dneven_red.txt"))
    g = glossary.build(rez["meta"]["opstina"], agenda)
    novi = napravi(rez, g, [int(x) for x in br] or None)
    stari = {d["n"]: d for d in rez.get("diskusii", [])}
    stari.update({d["n"]: d for d in novi})
    rez["diskusii"] = [stari[n] for n in sorted(stari)]
    json.dump(rez, open(path, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    for d in novi:
        print(f"\n=== точка {d['n']} ({d['od']}–{d['do']}) ===\n{d['tekst'] or NEMA}")
        if d["proverka"]:
            print("ПРОВЕРИ:", "; ".join(d["proverka"]))
    vl, iz = sum(u["vlez"] for u in llm.USAGE), sum(u["izlez"] for u in llm.USAGE)
    print(f"\nТокени: влез {vl}, излез {iz}")
