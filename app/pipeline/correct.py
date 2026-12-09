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
- Враќаш ист број редови, ист редослед, секој почнува со својот [timestamp]. Ништо друго.

Примери:
  „освен“ во „дневниот ред е освен“ -> „усвоен“ (добро)
  „Витола“ -> „Битола“ (добро)
  „нивниот ред“ -> „дневниот ред“ (добро)
  „сеа“ -> „сега“ (ЛОШО, дијалект)
  „Горан повели“ -> „Горан Костовски повели“ (ЛОШО, додава)
  „Воздржани. Васе.“ -> „Воздржани. Вие.“ (ЛОШО, Васе е име од речникот)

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
        for l in chunk:
            corrected = fixed.get(l["ts"], l["text"])  # ако LLM го прескокнал редот -> оригинал
            final, acc, rej = verify.merge(l["text"], corrected, gblob, zasteteni)
            result.append({**l, "original": l["text"], "text": final, "accepted": acc, "rejected": rej})
    return result
