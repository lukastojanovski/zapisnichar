"""„Пробај во живо“: обработка на краток исечок од седница (data/isecoci.json).

Whisper е направен однапред (транскриптот е во data/sednici/<id>/transkript.txt); во живо се прават
поправката (LLM + verify.py), гласањата и точките (правила), знамињата и резимето на дискусијата.
Резултатот е ДЕЛ од записникот: само точките што се во исечокот (без присутни, почеток, крај,
без знамиња „точката не е најдена“ за точките надвор од исечокот).
"""
import json
import os

from .pipeline import correct, diskusija, flags, glossary, transcript, votes

ROOT = os.path.join(os.path.dirname(__file__), "..")
DATA = os.path.join(ROOT, "data")
LISTA = os.path.join(DATA, "isecoci.json")
# знамиња што се однесуваат на цела седница, не на исечок
NE_ZA_ISECOK = {"prisutni_nepoznato", "otsutni", "zbir_ne_se_sovpaga", "tocka_ne_e_najdena"}


def lista() -> list[dict]:
    return json.load(open(LISTA, encoding="utf-8")) if os.path.exists(LISTA) else []


def najdi(iid: str) -> dict | None:
    return next((x for x in lista() if x["id"] == iid), None)


def sec(ts: str) -> int:
    h, m, s = (int(x) for x in ts.split(":"))
    return h * 3600 + m * 60 + s


def najdi_tocki(lines: list[dict], agenda: list[str], vs: list[dict], broevi: list[int]) -> list[dict]:
    """Како votes.find_items, но само за точките што се во исечокот (по ред, од почетокот на исечокот).

    find_items ги бара сите точки од 1 по ред; во исечок што почнува од точка 3 тоа може да најде
    лажна „1“ и да ги прескокне вистинските. Истите правила (најава по преод или по резултат).
    """
    text, starts = votes.full_text(lines, "original")
    poz = [v["pos"] for v in vs]
    items, cursor = [], 0
    for n in broevi:
        found = None
        for m in votes._item_re(n).finditer(text, cursor):
            before = text[max(0, m.start() - 40):m.start()]
            if votes.TRANSITION_RE.search(before) or any(0 < m.start() - p < 450 for p in poz) or m.start() < 200:
                found = m
                break
        items.append({"n": n, "naslov": agenda[n - 1], "pos": found.start() if found else None,
                      "ts": votes.ts_at(starts, found.start()) if found else None})
        if found:
            cursor = found.end()
    for i, it in enumerate(items):
        nxt = next((x["pos"] for x in items[i + 1:] if x["pos"] is not None), len(text) + 1)
        it["glasanja"] = [] if it["pos"] is None else [v for v in vs if it["pos"] <= v["pos"] < nxt]
    return items


def obrabotka(isecok: dict, javi=lambda cekor, poraka: None) -> dict:
    folder = os.path.join(DATA, "sednici", isecok["sednica"])
    meta = json.load(open(os.path.join(folder, "meta.json"), encoding="utf-8"))
    agenda = glossary.load_agenda(os.path.join(folder, "dneven_red.txt"))
    g = glossary.build(meta["opstina"], agenda)

    od, do = sec(isecok["od"]), sec(isecok["do"])
    lines = [l for l in transcript.load(os.path.join(folder, "transkript.txt")) if od <= l["sec"] <= do]
    for l in lines:
        l["text"] = transcript.dedupe_sentences(l["text"])
    javi("whisper", f"Транскрипт: {len(lines)} редови ({isecok['od']}–{isecok['do']})")

    javi("korekcija", "LLM ги предлага поправките, verify.py ги проверува збор по збор…")
    lines = correct.correct(lines, g, glossary.blob(g), lambda *_: None)

    javi("glasanja", "Гласања и точки по правила…")
    vs = votes.find_votes(lines)
    items = najdi_tocki(lines, agenda, vs, isecok.get("tocki", []))
    # само точките што почнуваат во исечокот и имаат гласање во него
    items = [it for it in items if it["ts"] and it["glasanja"]]
    vo_tocka = {id(v) for it in items for v in it["glasanja"]}
    if not isecok.get("pred"):  # гласањето од претходната точка во првиот ред не е дел од исечокот
        vs = [v for v in vs if id(v) in vo_tocka]
    present = votes.find_present(lines)
    fl = [f for f in flags.build(lines, vs, present, items, g.get("broj_sovetnici"), votes.find_unresolved(lines, vs))
          if f["tip"] not in NE_ZA_ISECOK]
    if vs and not isecok.get("pred"):  # повик по последното гласање = следната точка, надвор од исечокот
        # повик пред најавата на првата точка или по последното гласање = соседна точка, надвор од исечокот
        prva, posl = min(it["ts"] for it in items), max(v["ts"] for v in vs)
        fl = [f for f in fl if not (f["tip"] == "moguce_glasanje" and not prva < (f["ts"] or "") < posl)]

    rez = {
        "sednica": isecok["id"],
        "isecok": True,
        "meta": {**meta, "ime": isecok["naslov"], "izvor": meta["ime"]},
        "pred_otvoranje": [],
        "prisutni": {"broj": None, "ts": None, "citat": None},
        "linii": [{k: l[k] for k in ("ts", "sec", "original", "text", "accepted", "rejected")} for l in lines],
        "glasanja": [{k: v for k, v in x.items() if k != "pos"} for x in vs],
        "tocki": [{"n": it["n"], "naslov": it["naslov"], "ts": it["ts"],
                   "glasanja": [v["ts"] for v in it["glasanja"]]} for it in items],
        "oznaki": fl,
    }
    javi("diskusija", "Резиме на дискусијата (AI нацрт, проверен во код)…")
    rez["diskusii"] = diskusija.napravi(rez, g, on_progress=lambda *_: None)
    return rez
