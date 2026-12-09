"""Чекор 2: поправка на транскриптот со LLM + проверка во код."""
import re

from . import glossary, llm, verify

WINDOW = 15  # редови (по најмногу 30 сек) во еден повик


def system_prompt(g: dict) -> str:
    return f"""Ти си лектор за автоматски транскрипти од седници на Совет на Општина {g['opstina']}.
Транскриптот е од Whisper и има погрешно слушнати зборови.

Задача: врати ги ИСТИТЕ редови, со ИСТИТЕ [timestamp] ознаки, со поправени само погрешно слушнати зборови.

ПРАВИЛА:
- Поправи само зборови што очигледно се погрешно слушнати. Не преформулирај, не скратувај, не додавај.
- Дијалектни и разговорни зборови (сеа, у, пошто, можда, ајде) НЕ се грешки.
- Бројки менувај САМО ако точната бројка е во РЕЧНИКОТ (пр. КП броеви). Гласови никогаш.
- Не додавај презимиња или имиња што не се кажани.
- Ако збор е име или презиме од РЕЧНИКОТ, не го менувај во друг збор, и кога е напишан со мала буква.
- Ако не си сигурен, остави го оригиналниот збор.
- Секој ред го содржи САМО својот текст. Не префрлај текст од следниот ред во тековниот, и обратно.
  Ако збор е пресечен на крајот или почетокот на редот, остави го пресечен.
- Враќаш ист број редови, ист редослед, секој почнува со својот [timestamp]. Ништо друго.

Примери:
  „освен“ во „дневниот ред е освен“ -> „усвоен“ (добро)
  „Витола“ -> „Битола“ (добро)
  „нивниот ред“ -> „дневниот ред“ (добро)
  „сеа“ -> „сега“ (ЛОШО, дијалект)
  „Горан повели“ -> „Горан Костовски повели“ (ЛОШО, додава)
  „Воздржани. Васе.“ -> „Воздржани. Вие.“ (ЛОШО, Васе е име од речникот)
  [00:18:00] „1 воз“ и [00:18:30] „оздржан констатирам…“ -> остануваат така, во два реда (добро)
  [00:18:00] „1 воздржан. Констатирам…“ и [00:18:30] изоставен (ЛОШО, спојува редови)

РЕЧНИК (точни имиња и поими):
{chr(10).join('- ' + t for t in g['zborovi'] + g['iminja'])}

ТОЧКИ ОД ДНЕВНИОТ РЕД (точни наслови и бројки):
{chr(10).join(f'{i}. {t}' for i, t in enumerate(g['tocki'], 1))}
"""


def _parse(reply: str) -> dict[str, str]:
    out = {}
    for line in reply.splitlines():
        m = re.match(r"^\s*\[(\d\d:\d\d:\d\d)\]\s*(.*)$", line)
        if m:
            out[m.group(1)] = m.group(2).strip()
    return out


def _bad(original: str, corrected: str | None) -> bool:
    """Редот недостасува, или е многу подолг од оригиналот (LLM спојил текст од соседен ред)."""
    if corrected is None:
        return True
    return len(corrected.split()) > len(original.split()) * 1.5 + 10


def _retry(system: str, lines: list[dict], k: int) -> str | None:
    """Мал повик само за редот k, со соседните редови како контекст (без timestamp)."""
    l = lines[k]
    prev = " ".join(lines[k - 1]["text"].split()[-15:]) if k > 0 else ""
    nxt = " ".join(lines[k + 1]["text"].split()[:15]) if k + 1 < len(lines) else ""
    user = (f"Контекст пред редот (НЕ го враќај): …{prev}\n"
            f"Контекст после редот (НЕ го враќај): {nxt}…\n\n"
            f"Врати го САМО овој ред, поправен, со истиот [timestamp]. Првиот збор може да е крај "
            f"на пресечен збор од контекстот пред (пр. „воз“ + „оздржан“), а последниот почеток на "
            f"збор од контекстот после. Таквите делови остави ги точно како што се, не ги дополнувај:\n"
            f"[{l['ts']}] {l['text']}")
    return _parse(llm.chat(system, user)).get(l["ts"])


def correct(lines: list[dict], g: dict, gblob: str, on_progress=None) -> list[dict]:
    """Враќа редови со: original, text (конечен), accepted, rejected."""
    system = system_prompt(g)
    zasteteni = glossary.zasteteni(g)
    result = []
    for i in range(0, len(lines), WINDOW):
        chunk = lines[i:i + WINDOW]
        if on_progress:
            on_progress(f"LLM: {chunk[0]['ts']} – {chunk[-1]['ts']}")
        reply = llm.chat(system, "\n".join(f"[{l['ts']}] {l['text']}" for l in chunk))
        fixed = _parse(reply)
        # ред што недостасува или е споен со соседниот -> уште еден мал повик само за него
        for k, l in enumerate(chunk):
            if _bad(l["text"], fixed.get(l["ts"])):
                again = _retry(system, lines, i + k)
                if on_progress:
                    on_progress(f"LLM повторно: {l['ts']} ({'успешно' if not _bad(l['text'], again) else 'оригинал'})")
                fixed[l["ts"]] = again if not _bad(l["text"], again) else l["text"]
        for l in chunk:
            corrected = fixed.get(l["ts"], l["text"])
            final, acc, rej = verify.merge(l["text"], corrected, gblob, zasteteni)
            result.append({**l, "original": l["text"], "text": final, "accepted": acc, "rejected": rej})
    return result
