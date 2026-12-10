"""Нацрт-записник (.docx) од rezultat.json — по шаблон во код, без LLM.

    .venv\\Scripts\\python.exe -m app.nacrt berovo12 bitola10 aerodrom15

Чита:   data/sednici/<id>/rezultat.json (+ izmeni.json ако постои: рачни поправки од веб апликацијата)
Пишува: data/sednici/<id>/nacrt.docx

Бројките се вметнуваат од rezultat.json и не се менуваат. Каде нешто не е кажано во снимката:
    црвено  = мора да се пополни (пр. бројката ЗА)
    жолто   = провери (пр. ПРОТИВ/ВОЗДРЖАНИ не се кажани -> „нема“)
"""
import json
import os
import sys
from datetime import datetime

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_COLOR_INDEX
from docx.shared import Pt, RGBColor

DATA = os.path.join(os.path.dirname(__file__), "..", "data")
MESECI = ["јануари", "февруари", "март", "април", "мај", "јуни", "јули", "август",
          "септември", "октомври", "ноември", "декември"]
SIVO = RGBColor(0x80, 0x80, 0x80)
ZNACI = {"visoka": "🔴", "sredna": "🟡", "niska": "🟡"}


# ---------- помошни за текст ----------
def datum(iso: str) -> str:
    g, m, d = iso.split("-")
    return f"{int(d)} {MESECI[int(m) - 1]} {g}"


def tekst(p, s: str, bold=False, italic=False, siv=False):
    r = p.add_run(s)
    r.bold, r.italic = bold, italic
    if siv:
        r.font.color.rgb = SIVO
        r.font.size = Pt(9)
    return r


def popolni(p, s: str, vaznost: str = "visoka"):
    """Поле за пополнување: црвено (мора) или жолто (провери)."""
    r = p.add_run(s)
    r.bold = True
    if vaznost == "visoka":
        r.font.highlight_color = WD_COLOR_INDEX.RED
        r.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
    else:
        r.font.highlight_color = WD_COLOR_INDEX.YELLOW
    return r


def glas(n: int) -> str:
    return "глас" if n == 1 else "гласа"


# ---------- рачни поправки (izmeni.json) ----------
def primeni_izmeni(rez: dict, izmeni: dict) -> dict:
    """izmeni.json: {"prisutni": 27, "glasanja": {"3": {"za": 15}}} (клуч = реден број на гласањето).

    Рачно внесените бројки се означуваат со "rucno", за да се знае што е од човек.
    """
    if izmeni.get("prisutni") is not None:
        rez["prisutni"] = {**rez["prisutni"], "broj": izmeni["prisutni"], "rucno": True}
    for k, v in izmeni.get("glasanja", {}).items():
        g = rez["glasanja"][int(k)]
        for pole in ("za", "protiv", "vozdrzani"):
            if pole in v:
                g[pole] = v[pole]
                g.setdefault("rucno", []).append(pole)
    return rez


# ---------- делови од записникот ----------
def recenica_glasanje(p, g: dict) -> None:
    """„…беше ставено на гласање и усвоено со 14 гласа ЗА, нема ПРОТИВ и 1 ВОЗДРЖАН.“"""
    tekst(p, "Беше ставено на гласање и усвоено со ")
    if g["za"] is None:
        popolni(p, "[___]", "visoka")
        tekst(p, " гласа ЗА")
    else:
        tekst(p, f"{g['za']} {glas(g['za'])} ЗА", bold=True)
    for pole, ime, kraj in (("protiv", "ПРОТИВ", ", "), ("vozdrzani", "ВОЗДРЖАНИ", " и ")):
        tekst(p, kraj)
        n = g[pole]
        if n is None:
            popolni(p, f"нема {ime}", "niska")  # не е кажано -> предлог „нема“, жолто
        elif n == 0:
            tekst(p, f"нема {ime}")
        else:
            tekst(p, f"{n} {ime if n > 1 or pole == 'protiv' else 'ВОЗДРЖАН'}", bold=True)
    tekst(p, ". ")
    if g["za"] is None or g["protiv"] is None or g["vozdrzani"] is None:
        c = g["citat"]
        i = c.lower().rfind("констатир")  # реченицата со резултатот, не почетокот на следната точка
        c = c[max(0, i - 60):i + 90] if i >= 0 else c[-120:]
        tekst(p, f"(снимка {g['ts']}: „…{c.strip()}…“)", italic=True, siv=True)
    else:
        tekst(p, f"(снимка {g['ts']})", italic=True, siv=True)


def za_proverka(doc, rez: dict) -> None:
    flags = [o for o in rez["oznaki"] if o["tip"] != "odbiena_popravka"]
    if not flags:
        return
    p = doc.add_paragraph()
    tekst(p, f"ЗА ПРОВЕРКА ПРЕД ПОТПИС ({len(flags)}) — избриши го овој дел пред печатење", bold=True)
    for o in flags:
        p = doc.add_paragraph(style="List Bullet")
        tekst(p, f"{ZNACI[o['vaznost']]} {o['ts'] or ''}  ", bold=True)
        tekst(p, o["poraka"])
    doc.add_paragraph()


def napravi(sednica: str) -> str:
    folder = os.path.join(DATA, "sednici", sednica)
    rez = json.load(open(os.path.join(folder, "rezultat.json"), encoding="utf-8"))
    izm_path = os.path.join(folder, "izmeni.json")
    if os.path.exists(izm_path):
        rez = primeni_izmeni(rez, json.load(open(izm_path, encoding="utf-8")))
    meta = rez["meta"]

    doc = Document()
    doc.styles["Normal"].font.name = "Times New Roman"
    doc.styles["Normal"].font.size = Pt(12)

    # наслов
    for s, size in (("НАЦРТ-ЗАПИСНИК", 16), (f"од {meta['ime']}", 12)):
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        tekst(p, s, bold=True).font.size = Pt(size)
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    tekst(p, f"одржана на {datum(meta['datum'])} година, со почеток во ")
    popolni(p, "[__:__]", "niska")
    tekst(p, " часот")
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    tekst(p, "Автоматски нацрт од снимката. Обоените полиња треба да се пополнат или проверат.",
          italic=True, siv=True)

    za_proverka(doc, rez)

    # присутни
    p = doc.add_paragraph()
    tekst(p, "На седницата присуствуваа ")
    pr = rez["prisutni"]
    if pr["broj"] is None:
        popolni(p, "[___]", "sredna")
    else:
        tekst(p, str(pr["broj"]), bold=True)
    tekst(p, " советници: ")
    popolni(p, "[имиња на присутните]", "niska")
    tekst(p, ". Отсутни: ")
    popolni(p, "[имиња]", "niska")
    tekst(p, ".")

    # гласањата по точка; останатите се пред точките (дополнувања, дневен ред).
    # Ист ts може да има две гласања, па се трошат по ред.
    slobodni, po_tocka = list(rez["glasanja"]), {}
    for t in rez["tocki"]:
        po_tocka[t["n"]] = []
        for ts in t["glasanja"]:
            g = next(g for g in slobodni if g["ts"] == ts)
            slobodni.remove(g)
            po_tocka[t["n"]].append(g)
    pred = slobodni
    if pred:
        doc.add_paragraph()
        tekst(doc.add_paragraph(), "Гласања пред точките (записници, дополнувања, дневен ред)", bold=True)
        for g in pred:
            p = doc.add_paragraph(style="List Number")
            popolni(p, "[предмет на гласањето]", "niska")
            tekst(p, ": ")
            recenica_glasanje(p, g)

    # дневен ред
    doc.add_paragraph()
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    tekst(p, "Д Н Е В Е Н   Р Е Д", bold=True)
    for t in rez["tocki"]:
        tekst(doc.add_paragraph(), f"{t['n']}. {t['naslov']}")

    # точки
    tocki = rez["tocki"]
    diskusii = {d["n"]: d for d in rez.get("diskusii", [])}
    for i, t in enumerate(tocki):
        doc.add_paragraph()
        tekst(doc.add_paragraph(), f"{t['n']}. {t['naslov']}", bold=True)
        if t["ts"] is None:
            p = doc.add_paragraph()
            popolni(p, "[Точката не е пронајдена во снимката — пополни]", "visoka")
            continue
        d = diskusii.get(t["n"])
        if d is None:  # нема резиме (пр. LLM_MOCK=1) -> празно поле
            sledna = next((x["ts"] for x in tocki[i + 1:] if x["ts"] and x["ts"] > t["ts"]), None)
            p = doc.add_paragraph()
            popolni(p, f"[Дискусија {t['ts']}–{sledna or 'крај'}: пополни]", "niska")
        else:
            p = doc.add_paragraph()
            tekst(p, f"Дискусија — нацрт од AI ({d['model']}), провери со снимката {d['od']}–{d['do']}",
                  italic=True, siv=True)
            p = doc.add_paragraph()
            tekst(p, "Немаше дискусија по оваа точка." if d["nema"] else d["tekst"])
            for problem in d["proverka"]:
                popolni(doc.add_paragraph(), f"[Провери: {problem}]", "sredna")
        glasanja = po_tocka[t["n"]]
        if not glasanja:
            tekst(doc.add_paragraph(), "Во снимката нема гласање по оваа точка.", italic=True)
        for g in glasanja:
            recenica_glasanje(doc.add_paragraph(), g)

    # крај
    doc.add_paragraph()
    p = doc.add_paragraph()
    tekst(p, "Седницата заврши во ")
    popolni(p, "[__:__]", "niska")
    tekst(p, " часот.")
    doc.add_paragraph()
    p = doc.add_paragraph()
    tekst(p, "Записничар: ____________________                Претседател: ____________________")

    out = os.path.join(folder, "nacrt.docx")
    try:
        doc.save(out)
    except PermissionError:  # отворен во Word -> зачувај до него, не го пребришувај
        out = os.path.join(folder, f"nacrt_{datetime.now():%H%M%S}.docx")
        doc.save(out)
        print(f"nacrt.docx е отворен во Word; зачувано како {os.path.basename(out)}")
    return out


if __name__ == "__main__":
    for sid in sys.argv[1:] or ["berovo12", "bitola10", "aerodrom15"]:
        print(napravi(sid))
