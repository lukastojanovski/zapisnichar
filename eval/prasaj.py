"""Тест за „Прашај ја седницата“: прашања со очекувани одговори од податоците (demo/<id>.json), не од записниците.

    $env:LLM_MOCK="1"; $env:EMBED_MOCK="1"; .venv\\Scripts\\python.exe -m eval.prasaj        (рутата и проверката)
    $env:LLM_MOCK="0"; .venv\\Scripts\\python.exe -m eval.prasaj [--rezim embed|cel]         (содржината, вистински модел)

Во mock се проверува само обликот: одговор, ai=True, изворите постојат во седницата.
Со вистински модел се проверуваат и бројките, изворите и „не е кажано“ / „не го најдов“.
"""
import json
import os
import re
import sys
import time

ROOT = os.path.join(os.path.dirname(__file__), "..")

# (седница, прашање, очекувано)
#   broevi: бројки што мора да ги има во одговорот; izvori: временски ознаки од кои барем една мора да е во изворите
#   ne_kazano: одговорот мора да каже дека не е кажано и да нема бројка; ne_najden: pronajden=False
TESTOVI = [
    ("bitola10", "Колку советници присуствуваа?", {"broevi": ["23"], "izvori": ["00:04:41"]}),
    ("bitola10", "Која точка доби најмногу гласови ПРОТИВ?", {"broevi": ["8", "13"], "izvori": ["00:19:08"]}),
    ("bitola10", "Дали дневниот ред беше усвоен?", {"broevi": ["28"], "izvori": ["00:07:49"]}),
    ("bitola10", "Има ли гласање без изговорен број?", {"izvori": ["00:05:36"]}),
    ("berovo12", "Колку советници присуствуваа?", {"broevi": ["14"], "izvori": ["00:15:09"]}),
    ("berovo12", "Имаше ли воздржани?", {"izvori": ["00:33:33"]}),
    ("aerodrom15", "Колку советници присуствуваа?", {"ne_kazano": True}),
    ("aerodrom15", "Колку гласа ЗА доби секоја точка?", {"broevi": ["16", "27", "22"],
                                                        "izvori": ["00:38:45", "00:39:09", "00:39:34", "00:41:19"]}),
    ("bitola10", "Кој е градоначалникот?", {"ne_najden": True}),
]


def oceni(od: dict, ocek: dict, mock: bool, rez: dict) -> list[str]:
    greski = []
    if not od.get("ai") or not isinstance(od.get("odgovor"), str) or not od["odgovor"]:
        greski.append("нема одговор / ai")
    ts_vo_sednica = {l["ts"] for l in rez["linii"]} | {g["ts"] for g in rez["glasanja"]} | \
                    {t["ts"] for t in rez["tocki"] if t.get("ts")} | {rez["prisutni"].get("ts")}
    for i in od.get("izvori", []):
        if i["ts"] not in ts_vo_sednica:
            greski.append(f"извор {i['ts']} го нема во седницата")
    if mock:
        return greski
    t = od["odgovor"].lower()
    broevi = set(re.findall(r"\d+", od["odgovor"]))
    for b in ocek.get("broevi", []):
        if b not in broevi:
            greski.append(f"ја нема бројката {b}")
    if ocek.get("izvori") and not {i["ts"] for i in od["izvori"]} & set(ocek["izvori"]):
        greski.append(f"ниту еден од изворите {ocek['izvori']}")
    if ocek.get("ne_kazano"):
        if "не е кажан" not in t and "не се кажа" not in t and "не го најдов" not in t:
            greski.append("не кажува дека не е кажано")
        if broevi:
            greski.append(f"погодува бројка {sorted(broevi)}")
    if ocek.get("ne_najden") and od.get("pronajden"):
        greski.append("требаше „не го најдов“")
    return greski


def main():
    if "--rezim" in sys.argv:
        os.environ["QA_REZIM"] = sys.argv[sys.argv.index("--rezim") + 1]
    from app.pipeline import llm
    from app.qa import odgovor
    mock = llm.is_mock()
    rezim = odgovor.rezim()
    print(f"Режим: {rezim} · LLM: {'mock' if mock else os.environ.get('QA_MODEL') or os.environ.get('LLM_MODEL')}"
          f" · embedding: {'mock' if os.environ.get('EMBED_MOCK') == '1' else os.environ.get('EMBED_MODEL') or 'нема'}\n")
    ok = 0
    for sid, q, ocek in TESTOVI:
        rez = json.load(open(os.path.join(ROOT, "demo", f"{sid}.json"), encoding="utf-8"))
        t0 = time.time()
        od = odgovor.odgovori(sid, rez, q)
        g = oceni(od, ocek, mock, rez)
        ok += not g
        print(f"{'✅' if not g else '❌'} {sid}: {q}  ({time.time() - t0:.1f} с)")
        print(f"   {od['odgovor']}")
        print(f"   извори: {', '.join(i['ts'] for i in od['izvori']) or '—'}"
              + (f" · извадено од проверката: {od['provereno']}" if od["provereno"] else ""))
        for x in g:
            print(f"   ⚠ {x}")
    print(f"\n{ok}/{len(TESTOVI)} поминаа ({'облик, mock' if mock else 'содржина'})")
    if llm.USAGE:
        print(f"Токени: влез {sum(u['vlez'] for u in llm.USAGE)}, излез {sum(u['izlez'] for u in llm.USAGE)}")


if __name__ == "__main__":
    main()
