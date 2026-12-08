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
        "tocki": agenda,
    }


def blob(glossary: dict) -> str:
    """Сите поими во еден текст (мали букви) за брзо пребарување во код."""
    return "\n".join(glossary["zborovi"] + glossary["iminja"] + glossary["tocki"]).lower()
