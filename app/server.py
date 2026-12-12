"""Веб сервер (FastAPI): API за седниците + frontend-от како статички датотеки.

    .venv\\Scripts\\python.exe -m uvicorn app.server:app --reload          (локално, http://127.0.0.1:8000)
    uvicorn app.server:app --host 0.0.0.0 --port $PORT                    (Render)

Податоци: demo/<id>.json — готовите, проверени резултати (rezultat.json од pipeline-от, замрзнати во Git).
Промените на записничарот НЕ се чуваат на серверот (бесплатниот Render нема трајен диск):
frontend-от ги чува во прелистувачот и ги праќа при преземање на .docx.

API:
    GET  /api/health
    GET  /api/sednici                       -> листа (име, датум, број на гласања, знамиња…)
    GET  /api/sednici/{id}                  -> целиот резултат (текст, гласања, точки, знамиња, дискусии)
    POST /api/sednici/{id}/docx             -> .docx; тело: {"izmeni": {...}, "finalno": false}
    GET  /api/sednici/{id}/docx?finalno=0   -> .docx без промени (за брз линк)
    GET  /api/isecoci/{id}/obrabotka        -> SSE: обработка на исечок во живо (data/isecoci.json)
    POST /api/sednici/{id}/prasaj           -> „Прашај ја седницата“; тело: {"prasanje": "..."} (app/qa/)
"""
import json
import mimetypes
import os
import time
from collections import deque
from urllib.parse import quote

# Windows понекогаш ги мапира .js/.css на text/plain -> прелистувачот не ги вчитува ES модулите
mimetypes.add_type("application/javascript", ".js")
mimetypes.add_type("text/css", ".css")

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
import queue
import threading

from fastapi.responses import Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import isecoci, nacrt

ROOT = os.path.join(os.path.dirname(__file__), "..")
DEMO = os.path.join(ROOT, "demo")
FRONTEND = next((p for p in (os.path.join(ROOT, "frontend", "dist"), os.path.join(ROOT, "frontend"))
                 if os.path.exists(os.path.join(p, "index.html"))), None)

app = FastAPI(title="Записничар")
# за локален развој на frontend-от на друга порта (пр. Vite на 5173)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


@app.middleware("http")
async def ne_cuvaj_frontend(request, call_next):
    """Frontend-от без кеш: по секој deploy прелистувачот ги зема новите .js/.css (без стари модули)."""
    r = await call_next(request)
    if not request.url.path.startswith("/api/"):
        r.headers["Cache-Control"] = "no-cache"
    return r


def sednici() -> dict[str, dict]:
    out = {}
    for f in sorted(os.listdir(DEMO)):
        if f.endswith(".json"):
            out[f[:-5]] = json.load(open(os.path.join(DEMO, f), encoding="utf-8"))
    return out


def edna(sid: str) -> dict:
    s = sednici().get(sid)  # само познати id (без патеки од корисникот)
    if s is None:
        raise HTTPException(404, f"Нема седница „{sid}“")
    return s


def _postavki(prefix: str) -> dict:
    """Кои променливи ги гледа серверот (без вредностите на клучевите), за дијагноза на Render."""
    from urllib.parse import urlparse
    base = os.environ.get(f"{prefix}_BASE_URL") or os.environ.get("LLM_BASE_URL") or "(OpenAI)"
    model = os.environ.get(f"{prefix}_MODEL") or (None if prefix == "EMBED" else os.environ.get("LLM_MODEL"))
    return {"model": model,
            "server": urlparse(base).netloc or base,
            "svoj_kluc": bool(os.environ.get(f"{prefix}_API_KEY")),
            "kluc": bool(os.environ.get(f"{prefix}_API_KEY") or os.environ.get("LLM_API_KEY"))}


@app.get("/api/health")
def health():
    return {"ok": True, "sednici": len(sednici()), "prasaj": _postavki("QA"), "embedding": _postavki("EMBED")}


@app.get("/api/sednici")
def lista():
    out = []
    for sid, r in sednici().items():
        z = [o["vaznost"] for o in r["oznaki"] if o["tip"] != "odbiena_popravka"]
        out.append({"id": sid, **r["meta"], "vid": r.get("vid", "gotova"),
                    "glasanja": len(r["glasanja"]), "tocki": len(r["tocki"]),
                    "znaminja": {v: z.count(v) for v in ("visoka", "sredna", "niska")}})
    sed = sednici()
    for x in isecoci.lista():
        m = (isecoci.sec(x["do"]) - isecoci.sec(x["od"]) + 30) // 60
        out.append({"id": x["id"], "vid": "isecok", "ime": x["naslov"], "opis": x["opis"],
                    "trae": f"{m} мин ({x['od']}–{x['do']})", "min": m,
                    "opstina": sed.get(x["sednica"], {}).get("meta", {}).get("opstina")})
    return out


# ---------- „Пробај во живо“ ----------
# Исечоците не се чуваат никаде: секое пуштање е нова обработка, резултатот го има само страницата.
ZAKLUC = threading.Lock()        # една обработка во исто време (LLM трошоци / бесплатен сервер)


@app.get("/api/isecoci/{iid}/obrabotka")
def obrabotka(iid: str):
    x = isecoci.najdi(iid)
    if x is None:
        raise HTTPException(404, f"Нема исечок „{iid}“")

    def nastan(**d):
        return f"data: {json.dumps(d, ensure_ascii=False)}\n\n"

    def tek():
        if not ZAKLUC.acquire(blocking=False):
            yield nastan(greska="Друг исечок се обработува во моментов. Обидете се за минута.")
            return
        try:
            q: queue.Queue = queue.Queue()
            def rabota():
                try:
                    q.put(("gotovo", isecoci.obrabotka(x, lambda c, p: q.put(("cekor", (c, p))))))
                except Exception as e:  # LLM недостапен, клуч, мрежа…
                    q.put(("greska", str(e)))
            threading.Thread(target=rabota, daemon=True).start()
            while True:
                try:
                    vid, d = q.get(timeout=10)
                except queue.Empty:
                    yield ": ping\n\n"  # да не се прекине врската
                    continue
                if vid == "cekor":
                    yield nastan(cekor=d[0], poraka=d[1])
                elif vid == "gotovo":
                    yield nastan(gotovo=True, rezultat=d)
                    return
                else:
                    yield nastan(greska=d)
                    return
        finally:
            ZAKLUC.release()

    return StreamingResponse(tek(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.get("/api/sednici/{sid}")
def detali(sid: str):
    r = edna(sid)
    # листа советници/функционери од речникот на општината — за штиклирање присутни/отсутни
    path = os.path.join(ROOT, "data", "recnik", "opstini", f"{r['meta']['opstina']}.json")
    o = json.load(open(path, encoding="utf-8")) if os.path.exists(path) else {}
    return {**r, "sovetnici": o.get("sovetnici", []), "funkcioneri": o.get("funkcioneri", []),
            "broj_sovetnici": o.get("broj_sovetnici")}


class DocxBaranje(BaseModel):
    izmeni: dict | None = None
    finalno: bool = False
    rezultat: dict | None = None  # само за исечок: серверот не го чува, го праќа страницата


def docx_odgovor(sid: str, r: dict, izmeni: dict | None, finalno: bool) -> Response:
    try:
        bajti = nacrt.dokument_bajti(r, izmeni, finalno)
    except (KeyError, IndexError, ValueError) as e:
        raise HTTPException(400, f"Неважечки промени: {e}")
    ime = f"{'zapisnik' if finalno else 'nacrt'}_{sid}.docx"
    return Response(bajti, media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                    headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(ime)}"})


@app.post("/api/sednici/{sid}/docx")
def docx_post(sid: str, b: DocxBaranje):
    if isecoci.najdi(sid) and b.rezultat and b.rezultat.get("isecok"):
        return docx_odgovor(sid, b.rezultat, b.izmeni, b.finalno)
    return docx_odgovor(sid, edna(sid), b.izmeni, b.finalno)


@app.get("/api/sednici/{sid}/docx")
def docx_get(sid: str, finalno: bool = False):
    return docx_odgovor(sid, edna(sid), None, finalno)


# ---------- „Прашај ја седницата“ ----------
class Prasanje(BaseModel):
    prasanje: str
    istorija: list[dict] | None = None  # претходните прашања и одговори во листот (до 3), за „таа точка“, „објасни повеќе“


PRASANJA_LIMIT = (40, 600)  # најмногу 40 прашања на 10 минути по IP (жирито може да е на иста мрежа)
_PRASANJA: dict[str, deque] = {}


def _ogranicuvanje(ip: str) -> None:
    n, sek = PRASANJA_LIMIT
    q = _PRASANJA.setdefault(ip, deque())
    now = time.time()
    while q and now - q[0] > sek:
        q.popleft()
    if len(q) >= n:
        raise HTTPException(429, "Премногу прашања за кратко време. Обидете се повторно за неколку минути.")
    q.append(now)


@app.post("/api/sednici/{sid}/prasaj")
def prasaj(sid: str, b: Prasanje, request: Request):
    from .qa import odgovor  # тука: numpy се вчитува само кога ќе се праша
    r = edna(sid)
    q = " ".join(b.prasanje.split())
    if len(q) < 3:
        raise HTTPException(400, "Напишете прашање.")
    if len(q) > 300:
        raise HTTPException(400, "Прашањето е подолго од 300 знаци. Скратете го.")
    ip = (request.headers.get("x-forwarded-for") or (request.client.host if request.client else "?")).split(",")[0].strip()
    _ogranicuvanje(ip)
    try:
        return odgovor.odgovori(sid, r, q, (b.istorija or [])[-3:])
    except Exception as e:  # мрежа, timeout, лош одговор од моделот
        name = type(e).__name__
        print(f"[prasaj] {sid}: {name}: {str(e)[:300]}", flush=True)  # во логот на Render (без клучот)
        if "Timeout" in name:
            raise HTTPException(504, "Моделот не одговори навреме. Обидете се повторно.")
        raise HTTPException(502, "Одговорот не можеше да се добие од моделот. Обидете се повторно.")


# frontend-от (ако постои) — на крај, за да не ги покрие /api рутите
if FRONTEND:
    app.mount("/", StaticFiles(directory=FRONTEND, html=True), name="frontend")
