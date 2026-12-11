"""Го пушта целиот pipeline за една седница.

    python -m app.pipeline.run aerodrom15

Чита:   data/sednici/<id>/meta.json, transkript.txt, dneven_red.txt
Пишува: data/sednici/<id>/rezultat.json   <- ова подоцна го чита веб-апликацијата
"""
import json
import os
import sys

from . import correct, diskusija, flags, glossary, transcript, votes, llm

DATA = os.path.join(os.path.dirname(__file__), "..", "..", "data")


def process(session_id: str, on_progress=print) -> dict:
    folder = os.path.join(DATA, "sednici", session_id)
    meta = json.load(open(os.path.join(folder, "meta.json"), encoding="utf-8"))
    agenda = glossary.load_agenda(os.path.join(folder, "dneven_red.txt"))
    g = glossary.build(meta["opstina"], agenda)
    gblob = glossary.blob(g)

    lines = transcript.load(os.path.join(folder, "transkript.txt"))
    pre, lines = transcript.cut_before_opening(lines)
    for l in lines:
        l["text"] = transcript.dedupe_sentences(l["text"])

    on_progress(f"{len(lines)} редови, {len(pre)} пред отворањето. LLM mock: {llm.is_mock()}")
    lines = correct.correct(lines, g, gblob, on_progress)

    vs = votes.find_votes(lines)
    present = votes.find_present(lines)
    items = votes.find_items(lines, agenda, vs)
    fl = flags.build(lines, vs, present, items, g.get("broj_sovetnici"), votes.find_unresolved(lines, vs))

    result = {
        "sednica": session_id,
        "meta": meta,
        "pred_otvoranje": [l["ts"] for l in pre],
        "prisutni": present,
        "linii": [{k: l[k] for k in ("ts", "sec", "original", "text", "accepted", "rejected")} for l in lines],
        "glasanja": [{k: v for k, v in x.items() if k != "pos"} for x in vs],
        "tocki": [{"n": it["n"], "naslov": it["naslov"], "ts": it["ts"],
                   "glasanja": [v["ts"] for v in it["glasanja"]]} for it in items],
        "oznaki": fl,
    }
    # резиме на дискусијата по точка (LLM нацрт, проверен во код); со LLM_MOCK=1 -> празно
    result["diskusii"] = diskusija.napravi(result, g, on_progress=on_progress)
    with open(os.path.join(folder, "rezultat.json"), "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    return result


def summary(r: dict) -> str:
    out = [f"\n=== {r['sednica']} ===",
           f"Присутни (кажано): {r['prisutni']['broj']}",
           f"Поправки: прифатени {sum(len(l['accepted']) for l in r['linii'])}, "
           f"одбиени {sum(len(l['rejected']) for l in r['linii'])}",
           "\nТОЧКИ И ГЛАСАЊА:"]
    by_ts = {v["ts"]: v for v in r["glasanja"]}
    shown = set()
    for t in r["tocki"]:
        out.append(f"  {t['n']}. [{t['ts'] or '  не е најдена '}] {t['naslov'][:70]}")
        for ts in t["glasanja"]:
            v = by_ts[ts]; shown.add(ts)
            out.append(f"       ▶ {ts}  ЗА {v['za']}  ПРОТИВ {v['protiv']}  ВОЗДРЖАНИ {v['vozdrzani']}")
    rest = [v for v in r["glasanja"] if v["ts"] not in shown]
    if rest:
        out.append("  Гласања пред точките (дневен ред, дополнувања):")
        for v in rest:
            out.append(f"       ▶ {v['ts']}  ЗА {v['za']}  ПРОТИВ {v['protiv']}  ВОЗДРЖАНИ {v['vozdrzani']}")
    out.append(f"\nОЗНАКИ ({len(r['oznaki'])}):")
    for f in r["oznaki"]:
        out.append(f"  [{f['vaznost']:7}] {f['ts'] or '--:--:--'}  {f['poraka']}")
    return "\n".join(out)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit("Употреба: python -m app.pipeline.run <sednica_id>   (пр. aerodrom15)")
    for sid in sys.argv[1:]:
        print(summary(process(sid)))
