"""Споредба: гласањата од апликацијата (rezultat.json) против официјалниот записник (eval/tocno).

    .venv\\Scripts\\python.exe -m eval.sporedi berovo12 bitola10 aerodrom15

Прво пушти го pipeline-от (app.pipeline.run) за да има свеж rezultat.json.
Само eval/ смее да ги чита официјалните записници (правило 1 во CLAUDE.md).

Секоја бројка (ЗА / ПРОТИВ / ВОЗДРЖАНИ) е во една од групите:
    tocno      апликацијата = записникот
    znak       апликацијата нема бројка (None), но има знаме -> записничарот знае да ја впише
    nepoznato  апликацијата нема бројка и нема знаме
    pogresno   различна бројка (најлош случај)
    propusteno гласањето воопшто не е најдено
Полињата што записникот не ги кажува (null) не се споредуваат.
"""
import json
import os
import sys

ROOT = os.path.join(os.path.dirname(__file__), "..")
POLINJA = ("za", "protiv", "vozdrzani")
IME = {"za": "ЗА", "protiv": "ПРОТИВ", "vozdrzani": "ВОЗДРЖ."}
ZNAK = {"tocno": "✅", "znak": "⚠️", "nepoznato": "❔", "pogresno": "❌", "propusteno": "❓"}


def ima_znak(rez: dict, ts: str, pole: str) -> bool:
    for o in rez["oznaki"]:
        if o["tip"] == "broj_ne_e_izgovoren" and o["ts"] == ts:
            return True  # целото гласање е означено (висока) -> записничарот го проверува
        if pole != "za" and o["tip"] == "nepoln_rezultat" and ts in o.get("site_ts", []):
            return True
    return False


def podeli(rez: dict) -> tuple[dict[int, list[dict]], list[dict]]:
    """Гласањата на апликацијата по точка, и тие пред точките (по ред)."""
    slobodni = list(rez["glasanja"])
    po_tocka = {}
    for t in rez["tocki"]:
        po_tocka[t["n"]] = []
        for ts in t["glasanja"]:
            v = next(v for v in slobodni if v["ts"] == ts)  # ист ts може да има две гласања
            slobodni.remove(v)
            po_tocka[t["n"]].append(v)
    return po_tocka, slobodni


def sporedi_glasanje(rez: dict, nase: dict | None, tocno: dict, opis: str, red: list) -> None:
    for pole in POLINJA:
        t = tocno.get(pole)
        if t is None:
            continue
        if nase is None:
            red.append(("propusteno", opis, pole, None, t, None))
            continue
        n = nase[pole]
        if n == t:
            g = "tocno"
        elif n is None:
            g = "znak" if ima_znak(rez, nase["ts"], pole) else "nepoznato"
        else:
            g = "pogresno"
        red.append((g, opis, pole, n, t, nase["ts"]))


def sporedi(sednica: str) -> list:
    rez = json.load(open(os.path.join(ROOT, "data", "sednici", sednica, "rezultat.json"), encoding="utf-8"))
    tocno = json.load(open(os.path.join(ROOT, "eval", "tocno", f"{sednica}.json"), encoding="utf-8"))
    po_tocka, pred = podeli(rez)
    red = []
    for i, t in enumerate(tocno["pred_tockite"]):
        sporedi_glasanje(rez, pred[i] if i < len(pred) else None, t, f"пред точките {i + 1} ({t['opis']})", red)
    for v in pred[len(tocno["pred_tockite"]):]:
        red.append(("visok", f"пред точките: вишок гласање", "za", v["za"], None, v["ts"]))
    for t in tocno["tocki"]:
        nasi = po_tocka.get(t["n"], [])
        if t.get("glasanje") is False:
            if nasi:
                red.append(("visok", f"точка {t['n']}: гласање што го нема во записникот", "za", nasi[0]["za"], None, nasi[0]["ts"]))
            continue
        # ако апликацијата нашла повеќе гласања по точка, се зема последното (конечната одлука)
        sporedi_glasanje(rez, nasi[-1] if nasi else None, t, f"точка {t['n']}", red)
    return red


def main(sednici: list[str]) -> None:
    vkupno, site = {}, []
    for s in sednici:
        red = sporedi(s)
        site += red
        broj = {g: sum(1 for r in red if r[0] == g) for g in list(ZNAK) + ["visok"]}
        for g, n in broj.items():
            vkupno[g] = vkupno.get(g, 0) + n
        print(f"\n=== {s} ===   " + "  ".join(f"{ZNAK[g]} {broj[g]}" for g in ZNAK) +
              (f"  ➕ вишок {broj['visok']}" if broj["visok"] else ""))
        for g, opis, pole, n, t, ts in red:
            if g != "tocno":
                kade = f" [{ts}]" if ts else ""
                print(f"   {ZNAK.get(g, '➕')} {opis}, {IME[pole]}: апликација {n}, записник {t}{kade}")
    vk = sum(vkupno.get(g, 0) for g in ZNAK)
    print(f"\n=== ВКУПНО ({vk} бројки) ===   " + "  ".join(f"{ZNAK[g]} {vkupno.get(g, 0)}" for g in ZNAK))
    for ime, polinja in (("ЗА", ("za",)), ("ПРОТИВ/ВОЗДРЖАНИ", ("protiv", "vozdrzani"))):
        r = [x for x in site if x[2] in polinja and x[0] in ZNAK]
        print(f"    {ime:17} ({len(r)}): " + "  ".join(f"{ZNAK[g]} {sum(1 for x in r if x[0] == g)}" for g in ZNAK))
    print("✅ точно  ⚠️ нема бројка, но има знаме  ❔ нема бројка, без знаме  ❌ погрешно  ❓ гласањето не е најдено")


if __name__ == "__main__":
    main(sys.argv[1:] or ["berovo12", "bitola10", "aerodrom15"])
