"""Регресија пред/после без нови LLM трошоци: снимај ги LLM одговорите еднаш, повтори ги после промената.

    # 1) пред промената (со вистински LLM, ги снима сите повици):
    .venv\\Scripts\\python.exe -m eval.snimi record eval/snimki/cache.json eval/snimki/pred berovo12 bitola10 aerodrom15
    # 2) после промената (истите одговори, без трошок):
    .venv\\Scripts\\python.exe -m eval.snimi replay eval/snimki/cache.json eval/snimki/posle berovo12 bitola10 aerodrom15
    # mock (без LLM):
    .venv\\Scripts\\python.exe -m eval.snimi mock - eval/snimki/pred_mock berovo12 bitola10 aerodrom15
    # 3) споредба:
    .venv\\Scripts\\python.exe -m eval.snimi sporedi eval/snimki/pred eval/snimki/posle berovo12 bitola10 aerodrom15

Опција --data <папка>: седниците (meta, dneven_red, transkript) од друга папка (пр. нов транскрипт во scratch).
Replay важи само ако промптовите не се сменети (клучот е промпт + порака); ако се сменети, снимај одново.
eval/snimki/ е во .gitignore.
"""
import json
import os
import shutil
import sys

from app.pipeline import llm, run


def obrabotka(mode: str, cache_path: str, outdir: str, sessions: list[str], data: str | None) -> None:
    if data:
        run.DATA = data
    cache = json.load(open(cache_path, encoding="utf-8")) if mode == "replay" else {}
    real = llm.chat

    def chat(system, user, prefix="LLM"):
        key = prefix + "|" + system + "\n<<<>>>\n" + user
        if mode == "replay":
            if key not in cache:
                raise SystemExit("Нема снимен одговор за овој повик (сменет промпт или текст?). Снимај одново со record.")
            return cache[key]
        cache[key] = real(system, user, prefix=prefix)
        return cache[key]

    os.environ["LLM_MOCK"] = "1" if mode == "mock" else "0"
    if mode != "mock":
        llm.chat = chat
    os.makedirs(outdir, exist_ok=True)
    for s in sessions:
        run.process(s, on_progress=lambda *_: None)
        shutil.copy(os.path.join(run.DATA, "sednici", s, "rezultat.json"), os.path.join(outdir, f"{s}.json"))
    if mode == "record":
        os.makedirs(os.path.dirname(cache_path) or ".", exist_ok=True)
        json.dump(cache, open(cache_path, "w", encoding="utf-8"), ensure_ascii=False)
    print(f"готово: {mode}, {len(cache)} LLM повици, резултати во {outdir}")


def sporedi(pred: str, posle: str, sessions: list[str]) -> None:
    for s in sessions:
        b = json.load(open(os.path.join(pred, f"{s}.json"), encoding="utf-8"))
        a = json.load(open(os.path.join(posle, f"{s}.json"), encoding="utf-8"))
        delovi = {k: a.get(k) == b.get(k) for k in ("glasanja", "tocki", "prisutni", "linii", "diskusii", "oznaki")}
        print(f"\n=== {s}: " + ", ".join(f"{k} {'исто' if v else 'РАЗЛИЧНО'}" for k, v in delovi.items()))
        print("    ЗА пред:  ", [g["za"] for g in b["glasanja"]])
        print("    ЗА после: ", [g["za"] for g in a["glasanja"]])
        for o in a["oznaki"]:
            if o not in b["oznaki"]:
                print(f"    + знаме [{o['vaznost']}] {o['ts']} {o['tip']}: {o['poraka'][:100]}")
        for o in b["oznaki"]:
            if o not in a["oznaki"]:
                print(f"    - знаме [{o['vaznost']}] {o['ts']} {o['tip']}")
        for lb, la in zip(b["linii"], a["linii"]):
            if lb["text"] != la["text"]:
                print(f"    текст [{la['ts']}] пред:  {lb['text'][:120]}\n{'':12}после: {la['text'][:120]}")


if __name__ == "__main__":
    args = sys.argv[1:]
    data = None
    if "--data" in args:
        i = args.index("--data")
        data = args[i + 1]
        del args[i:i + 2]
    if not args or args[0] not in ("record", "replay", "mock", "sporedi"):
        sys.exit(__doc__)
    if args[0] == "sporedi":
        sporedi(args[1], args[2], args[3:])
    else:
        obrabotka(args[0], args[1], args[2], args[3:], data)
