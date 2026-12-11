"""Нацрт-записник (.docx) од rezultat.json — по шаблон во код, без LLM.

    .venv\\Scripts\\python.exe -m app.nacrt berovo12 bitola10 aerodrom15
    .venv\\Scripts\\python.exe -m app.nacrt --final aerodrom15      (финална верзија)

Чита:   data/sednici/<id>/rezultat.json (+ izmeni.json ако постои: рачни поправки од записничарот)
Пишува: data/sednici/<id>/nacrt.docx  (или zapisnik_final.docx со --final)
Веб апликацијата го вика dokument_bajti(rez, izmeni, finalno) — без датотеки на диск.

Бројките се вметнуваат од rezultat.json и не се менуваат. Каде нешто не е кажано во снимката:
    црвено  = мора да се пополни (пр. бројката ЗА)
    жолто   = провери (пр. ПРОТИВ/ВОЗДРЖАНИ не се кажани -> „нема“)
Финална верзија: без бои, без „За проверка“, без ознаки „нацрт од AI“ и цитати; наслов „ЗАПИСНИК“.

izmeni (од записничарот), сите полиња по избор:
    {"pocetok": "12:30", "kraj": "13:15", "prisutni": 27,
     "prisutni_iminja": ["..."], "otsutni_iminja": ["..."],
     "glasanja": {"<реден број од 0>": {"za": 15, "protiv": 0, "vozdrzani": 0, "predmet": "Дневен ред"}},
     "diskusii": {"<број на точка>": "текст на дискусијата"}}
"""
import copy
import io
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


def datum(iso: str) -> str:
    g, m, d = iso.split("-")
    return f"{int(d)} {MESECI[int(m) - 1]} {g}"


def glas(n: int) -> str:
    return "глас" if n == 1 else "гласа"


# ---------- рачни поправки ----------
def primeni_izmeni(rez: dict, izmeni: dict | None) -> dict:
    """Ги става поправките на записничарот врз копија од rezultat (оригиналот не се менува)."""
    rez = copy.deepcopy(rez)
    izmeni = izmeni or {}
    rez["izmeni"] = izmeni
    if izmeni.get("prisutni") is not None:
        rez["prisutni"] = {**rez["prisutni"], "broj": izmeni["prisutni"]}
    for k, v in (izmeni.get("glasanja") or {}).items():
        g = rez["glasanja"][int(k)]
        for pole in ("za", "protiv", "vozdrzani", "predmet"):
            if pole in v and v[pole] is not None:
                g[pole] = v[pole]
                g.setdefault("rucno", []).append(pole)
    for n, tekst_ in (izmeni.get("diskusii") or {}).items():
        d = next((d for d in rez.get("diskusii", []) if d["n"] == int(n)), None)
        if d is None:
            rez.setdefault("diskusii", []).append(d := {"n": int(n), "od": "", "do": "", "model": ""})
        d.update({"tekst": tekst_, "nema": not tekst_.strip(), "proverka": [], "rucno": True})
    return rez


AI_NAPOMENA = ("Напомена: ова резиме го напиша вештачка интелигенција и е само ориентационо. "
               "Записничарот задолжително треба да го провери со снимката и да го измени пред да го одобри.")


class Zapisnik:
    """Го гради документот; finalno=True -> чист записник без бои и ознаки."""

    def __init__(self, rez: dict, finalno: bool = False):
        self.rez, self.f = rez, finalno
        self.doc = Document()
        self.doc.styles["Normal"].font.name = "Times New Roman"
        self.doc.styles["Normal"].font.size = Pt(12)

    # --- помошни ---
    def tekst(self, p, s: str, bold=False, italic=False, siv=False):
        r = p.add_run(s)
        r.bold, r.italic = bold, italic
        if siv:
            r.font.color.rgb = SIVO
            r.font.size = Pt(9)
        return r

    def popolni(self, p, s: str, vaznost: str = "visoka"):
        """Поле за пополнување: црвено (мора) или жолто (провери). Финално: обичен текст."""
        r = p.add_run(s)
        if self.f:
            return r
        r.bold = True
        if vaznost == "visoka":
            r.font.highlight_color = WD_COLOR_INDEX.RED
            r.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
        else:
            r.font.highlight_color = WD_COLOR_INDEX.YELLOW
        return r

    def para(self, style=None, center=False):
        p = self.doc.add_paragraph(style=style)
        if center:
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        return p

    def vrednost(self, p, v, prazno: str, vaznost: str):
        if v:
            self.tekst(p, str(v))
        else:
            self.popolni(p, "___" if self.f else prazno, vaznost)

    # --- делови ---
    def glasanje(self, p, g: dict) -> None:
        """„Беше ставено на гласање и усвоено со 14 гласа ЗА, нема ПРОТИВ и 1 ВОЗДРЖАН.“"""
        self.tekst(p, "Беше ставено на гласање и усвоено со ")
        if g["za"] is None:
            self.popolni(p, "___" if self.f else "[___]", "visoka")
            self.tekst(p, " гласа ЗА")
        else:
            self.tekst(p, f"{g['za']} {glas(g['za'])} ЗА", bold=True)
        for pole, ime, kraj in (("protiv", "ПРОТИВ", ", "), ("vozdrzani", "ВОЗДРЖАНИ", " и ")):
            self.tekst(p, kraj)
            n = g[pole]
            if n is None:
                self.popolni(p, f"нема {ime}", "niska")  # не е кажано -> предлог „нема“, жолто
            elif n == 0:
                self.tekst(p, f"нема {ime}")
            else:
                self.tekst(p, f"{n} {ime if n > 1 or pole == 'protiv' else 'ВОЗДРЖАН'}", bold=True)
        self.tekst(p, ".")
        if self.f:
            return
        if g["za"] is None or g["protiv"] is None or g["vozdrzani"] is None:
            c = g["citat"]
            i = c.lower().rfind("констатир")  # реченицата со резултатот, не почетокот на следната точка
            c = c[max(0, i - 60):i + 90] if i >= 0 else c[-120:]
            self.tekst(p, f" (снимка {g['ts']}: „…{c.strip()}…“)", italic=True, siv=True)
        else:
            self.tekst(p, f" (снимка {g['ts']})", italic=True, siv=True)

    def za_proverka(self) -> None:
        if self.f:
            return
        flags = [o for o in self.rez["oznaki"] if o["tip"] != "odbiena_popravka"]
        if not flags:
            return
        self.tekst(self.para(), f"ЗА ПРОВЕРКА ПРЕД ПОТПИС ({len(flags)}) — избриши го овој дел пред печатење",
                   bold=True)
        for o in flags:
            p = self.para("List Bullet")
            self.tekst(p, f"{ZNACI[o['vaznost']]} {o['ts'] or ''}  ", bold=True)
            self.tekst(p, o["poraka"])
        self.para()

    def napravi(self) -> Document:
        rez, izm = self.rez, self.rez.get("izmeni", {})
        meta = rez["meta"]

        ise = bool(rez.get("isecok"))  # исечок: само делот за точките во него
        # наслов
        naslov = ("ДЕЛ ОД ЗАПИСНИК" if self.f else "ДЕЛ ОД НАЦРТ-ЗАПИСНИК") if ise else ("ЗАПИСНИК" if self.f else "НАЦРТ-ЗАПИСНИК")
        for s, size in ((naslov, 16), (f"од {meta.get('izvor') or meta['ime']}", 12)):
            self.tekst(self.para(center=True), s, bold=True).font.size = Pt(size)
        p = self.para(center=True)
        if ise:
            self.tekst(p, f"одржана на {datum(meta['datum'])} година; исечок {rez['linii'][0]['ts']}–{rez['linii'][-1]['ts']}")
        else:
            self.tekst(p, f"одржана на {datum(meta['datum'])} година, со почеток во ")
            self.vrednost(p, izm.get("pocetok"), "[__:__]", "niska")
            self.tekst(p, " часот")
        if not self.f:
            self.tekst(self.para(center=True),
                       "Автоматски нацрт од снимката. Обоените полиња треба да се пополнат или проверат.",
                       italic=True, siv=True)

        self.za_proverka()

        # присутни
        if not ise:
            self.prisutni(rez, izm)
        self.ostatok(rez, izm, ise)
        return self.doc

    def prisutni(self, rez: dict, izm: dict) -> None:
        p = self.para()
        self.tekst(p, "На седницата присуствуваа ")
        broj = rez["prisutni"]["broj"]
        if broj is None:
            self.popolni(p, "___" if self.f else "[___]", "sredna")
        else:
            self.tekst(p, str(broj), bold=True)
        self.tekst(p, " советници: ")
        self.vrednost(p, ", ".join(izm.get("prisutni_iminja") or []), "[имиња на присутните]", "niska")
        self.tekst(p, ". Отсутни: ")
        otsutni = izm.get("otsutni_iminja")
        self.vrednost(p, ", ".join(otsutni) if otsutni else ("нема" if otsutni == [] else ""), "[имиња]", "niska")
        self.tekst(p, ".")

    def ostatok(self, rez: dict, izm: dict, ise: bool) -> None:
        # гласањата по точка; останатите се пред точките (дополнувања, дневен ред).
        # Ист ts може да има две гласања, па се трошат по ред.
        slobodni, po_tocka = list(rez["glasanja"]), {}
        for t in rez["tocki"]:
            po_tocka[t["n"]] = []
            for ts in t["glasanja"]:
                g = next(g for g in slobodni if g["ts"] == ts)
                slobodni.remove(g)
                po_tocka[t["n"]].append(g)
        d0 = next((d for d in rez.get("diskusii", []) if d["n"] == 0), None)
        if d0 and not d0["nema"]:
            self.para()
            self.tekst(self.para(), "Дискусија по дневниот ред", bold=True)
            if not self.f and not d0.get("rucno"):
                self.tekst(self.para(), f"Нацрт од AI ({d0['model']}), провери со снимката {d0['od']}–{d0['do']}",
                           italic=True, siv=True)
                self.popolni(self.para(), AI_NAPOMENA, "sredna")
            self.tekst(self.para(), d0["tekst"])
            if not self.f:
                for problem in d0["proverka"]:
                    self.popolni(self.para(), f"[Провери: {problem}]", "sredna")
        if slobodni:
            self.para()
            self.tekst(self.para(), "Гласања пред точките (записници, дополнувања, дневен ред)", bold=True)
            for g in slobodni:
                p = self.para("List Number")
                self.vrednost(p, g.get("predmet"), "[предмет на гласањето]", "niska")
                self.tekst(p, ": ")
                self.glasanje(p, g)

        # дневен ред
        if not ise:
            self.dneven_red(rez)
        self.tocki(rez, izm, po_tocka)
        if not ise:
            self.kraj(izm)

    def dneven_red(self, rez: dict) -> None:
        self.para()
        self.tekst(self.para(center=True), "Д Н Е В Е Н   Р Е Д", bold=True)
        for t in rez["tocki"]:
            self.tekst(self.para(), f"{t['n']}. {t['naslov']}")

    def tocki(self, rez: dict, izm: dict, po_tocka: dict) -> None:
        tocki = rez["tocki"]
        diskusii = {d["n"]: d for d in rez.get("diskusii", [])}
        for i, t in enumerate(tocki):
            self.para()
            self.tekst(self.para(), f"{t['n']}. {t['naslov']}", bold=True)
            if t["ts"] is None:
                self.popolni(self.para(), "[Точката не е пронајдена во снимката — пополни]", "visoka")
                continue
            d = diskusii.get(t["n"])
            if d is None:  # нема резиме (пр. LLM_MOCK=1) -> празно поле
                sledna = next((x["ts"] for x in tocki[i + 1:] if x["ts"] and x["ts"] > t["ts"]), None)
                self.popolni(self.para(), "___" if self.f else f"[Дискусија {t['ts']}–{sledna or 'крај'}: пополни]",
                             "niska")
            else:
                if not self.f and not d.get("rucno"):
                    self.tekst(self.para(), f"Дискусија — нацрт од AI ({d['model']}), провери со снимката "
                                            f"{d['od']}–{d['do']}", italic=True, siv=True)
                    self.popolni(self.para(), AI_NAPOMENA, "sredna")
                self.tekst(self.para(), "Немаше дискусија по оваа точка." if d["nema"] else d["tekst"])
                if not self.f:
                    for problem in d["proverka"]:
                        self.popolni(self.para(), f"[Провери: {problem}]", "sredna")
            if not po_tocka[t["n"]]:
                self.tekst(self.para(), "По оваа точка немаше гласање." if self.f
                           else "Во снимката нема гласање по оваа точка.", italic=not self.f)
            for g in po_tocka[t["n"]]:
                self.glasanje(self.para(), g)

    def kraj(self, izm: dict) -> None:
        self.para()
        p = self.para()
        self.tekst(p, "Седницата заврши во ")
        self.vrednost(p, izm.get("kraj"), "[__:__]", "niska")
        self.tekst(p, " часот.")
        self.para()
        self.tekst(self.para(), "Записничар: ____________________                Претседател: ____________________")


def dokument(rez: dict, izmeni: dict | None = None, finalno: bool = False) -> Document:
    return Zapisnik(primeni_izmeni(rez, izmeni), finalno).napravi()


def dokument_bajti(rez: dict, izmeni: dict | None = None, finalno: bool = False) -> bytes:
    buf = io.BytesIO()
    dokument(rez, izmeni, finalno).save(buf)
    return buf.getvalue()


def napravi(sednica: str, finalno: bool = False) -> str:
    folder = os.path.join(DATA, "sednici", sednica)
    rez = json.load(open(os.path.join(folder, "rezultat.json"), encoding="utf-8"))
    izm_path = os.path.join(folder, "izmeni.json")
    izmeni = json.load(open(izm_path, encoding="utf-8")) if os.path.exists(izm_path) else None
    doc = dokument(rez, izmeni, finalno)
    ime = "zapisnik_final" if finalno else "nacrt"
    out = os.path.join(folder, f"{ime}.docx")
    try:
        doc.save(out)
    except PermissionError:  # отворен во Word -> зачувај до него, не го пребришувај
        out = os.path.join(folder, f"{ime}_{datetime.now():%H%M%S}.docx")
        doc.save(out)
        print(f"{ime}.docx е отворен во Word; зачувано како {os.path.basename(out)}")
    return out


if __name__ == "__main__":
    args = sys.argv[1:]
    finalno = "--final" in args
    for sid in [a for a in args if a != "--final"] or ["berovo12", "bitola10", "aerodrom15"]:
        print(napravi(sid, finalno))
