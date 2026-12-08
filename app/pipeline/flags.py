"""Ознаки за записничарот: места што системот НЕ може сигурно да ги пополни.

Сите проверки гледаат само: транскрипт, дневен ред (решение за свикување), речник.
"""
import re

NO_VOTE_OK = re.compile(r"иницијативи|прашања|информаци", re.I)  # точки каде гласање не е задолжително


def build(lines, votes, present, items, broj_sovetnici=None) -> list[dict]:
    flags = []

    # A) гласање без изговорена бројка
    for v in votes:
        if not v["broj_izgovoren"]:
            flags.append({"ts": v["ts"], "tip": "broj_ne_e_izgovoren", "vaznost": "visoka",
                          "poraka": "Гласањето е усвоено, но бројката ЗА не е кажана. Пополни рачно.",
                          "citat": v["citat"][-200:]})

    # B) присутни и збир на гласови
    pres = present["broj"]
    if pres is None:
        flags.append({"ts": lines[0]["ts"] if lines else None, "tip": "prisutni_nepoznato", "vaznost": "sredna",
                      "poraka": "Бројот на присутни советници не е кажан. Пополни рачно."})
    max_seen = pres or 0
    for v in votes:
        if v["za"] is None:
            continue
        total = v["za"] + (v["protiv"] or 0) + (v["vozdrzani"] or 0)
        if total > max_seen:
            max_seen = total  # дошле нови советници во текот на седницата
            continue
        if pres and total < max_seen:
            flags.append({"ts": v["ts"], "tip": "zbir_ne_se_sovpaga", "vaznost": "sredna",
                          "poraka": f"Гласале {total}, а присутни биле најмалку {max_seen}. "
                                    f"{max_seen - total} не гласале (излезени, изземени?).",
                          "citat": v["citat"][-200:]})
    # ПРОТИВ / ВОЗДРЖАНИ што не се кажани -> една ознака за целата седница, не по гласање
    silent = [v["ts"] for v in votes if v["za"] is not None and (v["protiv"] is None or v["vozdrzani"] is None)]
    if silent:
        flags.append({"ts": silent[0], "tip": "nepoln_rezultat", "vaznost": "niska",
                      "poraka": f"Кај {len(silent)} гласања не е кажано ПРОТИВ и/или ВОЗДРЖАНИ. "
                                f"Во нацртот ќе пишува „нема“ — провери.", "site_ts": silent})
    if broj_sovetnici and max_seen and max_seen < broj_sovetnici:
        flags.append({"ts": None, "tip": "otsutni", "vaznost": "niska",
                      "poraka": f"Најмногу {max_seen} од {broj_sovetnici} советници гласале. Отсутните по име не се кажуваат — пополни."})

    # C) точки од дневниот ред
    for it in items:
        if it["pos"] is None:
            flags.append({"ts": None, "tip": "tocka_ne_e_najdena", "vaznost": "visoka",
                          "poraka": f"Точка {it['n']} не е пронајдена во снимката: {it['naslov'][:90]}"})
        elif not it["glasanja"] and not NO_VOTE_OK.search(it["naslov"]):
            flags.append({"ts": it["ts"], "tip": "tocka_bez_glasanje", "vaznost": "visoka",
                          "poraka": f"Точка {it['n']} е најавена, но во снимката нема гласање "
                                    f"(затворена седница? прекинат пренос?)."})

    # E) промени што кодот ги одбил
    for l in lines:
        for r in l.get("rejected", []):
            if r["reason"] in ("додава зборови",):
                continue  # не е важно за записничарот
            flags.append({"ts": l["ts"], "tip": "odbiena_popravka", "vaznost": "niska",
                          "poraka": f"Предлог: „{r['old']}“ → „{r['new']}“ ({r['reason']})"})

    order = {"visoka": 0, "sredna": 1, "niska": 2}
    flags.sort(key=lambda f: (order[f["vaznost"]], f["ts"] or ""))
    return flags
