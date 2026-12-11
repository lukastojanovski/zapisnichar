"""Ознаки за записничарот: места што системот НЕ може сигурно да ги пополни.

Сите проверки гледаат само: транскрипт, дневен ред (решение за свикување), речник.
"""
import re

NO_VOTE_OK = re.compile(r"иницијативи|прашања|информаци|барања", re.I)  # точки каде гласање не е задолжително


def _words(s: str) -> list[str]:
    return [w for w in re.sub(r"[.,!?;:„“\"'()]+", "", s.lower()).split() if w]


def _not_important(r: dict, original: str) -> bool:
    """Одбиен предлог за кој записничарот нема што да одлучи.

    - бришење на повторен збор: „на на ЕВН“ -> „на ЕВН“, „да го да го исчистите“
    - „у“ -> „во“ (дијалект)
    """
    old, new = _words(r["old"]), _words(r["new"])
    if old == ["у"] and new == ["во"]:
        return True
    if new or not old:
        return False
    orig, k = _words(original), len(old)
    return any(orig[i:i + k] == old and (orig[i + k:i + 2 * k] == old or orig[max(0, i - k):i] == old)
               for i in range(len(orig)))


def build(lines, votes, present, items, broj_sovetnici=None, nepoznati=None) -> list[dict]:
    flags = []

    # F) повик за гласање без препознат резултат: гласањето можеби е пропуштено (не се погодува)
    for u in nepoznati or []:
        flags.append({"ts": u["ts"], "tip": "moguce_glasanje", "vaznost": "sredna",
                      "poraka": "Тука има повик за гласање, но програмата не го препозна резултатот. "
                                "Слушнете дали е изгласано нешто што го нема во записникот.",
                      "citat": u["citat"]})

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
    pomalku = []  # гласања каде гласале помалку од присутните -> една ознака за целата седница
    for v in votes:
        if v["za"] is None:
            continue
        total = v["za"] + (v["protiv"] or 0) + (v["vozdrzani"] or 0)
        if total > max_seen:
            max_seen = total  # дошле нови советници во текот на седницата
            continue
        if pres and total < max_seen:
            pomalku.append(f"{v['ts']} ({total} од {max_seen})")
    if pomalku:
        broj = {}  # две гласања во ист ред -> „00:18:46 ×2 (13 од 14)“
        for p in pomalku:
            broj[p] = broj.get(p, 0) + 1
        lista = [p if n == 1 else f"{p[:8]} ×{n}{p[8:]}" for p, n in broj.items()]
        flags.append({"ts": pomalku[0][:8], "tip": "zbir_ne_se_sovpaga", "vaznost": "sredna",
                      "poraka": f"Кај {len(pomalku)} гласања гласале помалку од присутните: "
                                f"{', '.join(lista)}. Провери дали се кажани отсутни.",
                      "site_ts": [p[:8] for p in broj]})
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
            if r["reason"] in ("додава зборови",) or _not_important(r, l.get("original", "")):
                continue  # не е важно за записничарот
            flags.append({"ts": l["ts"], "tip": "odbiena_popravka", "vaznost": "niska",
                          "poraka": f"Предлог: „{r['old']}“ → „{r['new']}“ ({r['reason']})"})

    # исто знаме двапати (пр. две гласања во ист ред) -> еднаш
    seen, unique = set(), []
    for f in flags:
        key = (f["tip"], f["ts"], f["poraka"])
        if key not in seen:
            seen.add(key)
            unique.append(f)
    order = {"visoka": 0, "sredna": 1, "niska": 2}
    unique.sort(key=lambda f: (order[f["vaznost"]], f["ts"] or ""))
    return unique
