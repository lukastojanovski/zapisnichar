"""Речник во три слоја: општ + општина + седница (дневен ред).

Официјалниот записник НИКОГАШ не се користи тука.
"""
import json
import os

DATA = os.path.join(os.path.dirname(__file__), "..", "..", "data")


def _load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def load_agenda(path: str) -> list[str]:
    """dneven_red.txt: една точка по ред (од решението за свикување)."""
    with open(path, encoding="utf-8") as f:
        return [l.strip() for l in f if l.strip()]


def build(opstina: str, agenda: list[str]) -> dict:
    g = _load(os.path.join(DATA, "recnik", "opsto.json"))
    o = _load(os.path.join(DATA, "recnik", "opstini", f"{opstina}.json"))
    zborovi = g["zborovi"] + g["komisii"] + g["institucii"] + g["opstini"] \
        + o.get("mesta", []) + o.get("institucii", [])
    iminja = o.get("sovetnici", []) + o.get("funkcioneri", [])
    return {
        "opstina": o["ime"],
        "broj_sovetnici": o.get("broj_sovetnici"),
        "zborovi": zborovi,
        "iminja": iminja,
        "mesta": o.get("mesta", []),
        "dvosmisleni": o.get("dvosmisleni", []),
        "tocki": agenda,
    }


def zasteteni(glossary: dict) -> dict:
    """Што verify.py не смее да дозволи LLM да го смени (сè во мали букви).

    zborovi:     зборови со голема буква од имињата и местата, 3+ букви
                 („улица“, „булевар“, „четврт“ не се имиња)
    parovi:      соседни зборови од исто име/место („маја тушевска“) — секогаш се штитат
    dvosmisleni: имиња што се и обични зборови („маја“ = месец) — во ред без големи
                 букви се штитат само во пар
    Општите зборови и насловите на точките не се тука: имаат „за“, „на“, „одлука“...
    """
    zborovi, parovi = set(), set()
    for fraza in glossary["iminja"] + glossary.get("mesta", []):
        ws = [w for w in fraza.split() if len(w) >= 3 and w[0].isupper()]
        zborovi.update(w.lower() for w in ws)
        parovi.update((x.lower(), y.lower()) for x, y in zip(ws, ws[1:]))
    return {"zborovi": zborovi, "parovi": parovi,
            "dvosmisleni": {w.lower() for w in glossary.get("dvosmisleni", [])}}


def blob(glossary: dict) -> str:
    """Сите поими во еден текст (мали букви) за брзо пребарување во код."""
    return "\n".join(glossary["zborovi"] + glossary["iminja"] + glossary["tocki"]).lower()
