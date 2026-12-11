# Prompt: frontend за „Записничар“

> Copy everything below this line into Claude Code / Claude Design.
> (Instructions are in English for precision; **all UI text must be in Macedonian**.)

---

## 1. What you are building

**Записничар** turns a video recording of a municipal council session (Macedonia) into a draft of the official minutes (записник). The backend is done: Whisper transcript → LLM-corrected text → votes, attendance and agenda items extracted **by rules** (never by AI) → review flags → AI summary of each item's discussion → a `.docx` generator.

You build the **web frontend**: the place where the minute-taker (записничар) reviews the draft next to the video, fixes what's missing, and downloads the final `.docx`.

**Who uses it:** municipal staff, often not tech-savvy, sometimes older. It must feel **easier than editing a Word document**: the app tells them *what* to check, *where* (video jumps there), and offers ready answers (buttons, checklists, numbers), instead of a blank page with colored highlights.

**Who judges it:** a hackathon jury (VEZILKA AI hackathon, FINKI) clicking a public link on Saturday. It must impress in 30 seconds and never show a broken screen.

## 2. Technical constraints (important)

- **Static files only, served by our FastAPI server from the same origin.** API base URL = `""` (relative paths like `/api/sednici`). No separate frontend server in production.
- Put the files in `frontend/`. Preferred: **plain HTML + CSS + JavaScript (ES modules), no build step** (`frontend/index.html`, `frontend/app.js`, `frontend/styles.css`, …). If you use React/Vue, configure the build to output to `frontend/dist/`, and the built `dist/` must be committed (the server serves `frontend/dist` if it exists, else `frontend/`). Render only runs `pip install`, never `npm`.
- No login, no database. **All user edits live in the browser** (`localStorage`, key `zapisnichar:izmeni:<sessionId>`) and are sent to the server only when downloading the `.docx`.
- YouTube embedded via the **YouTube IFrame Player API** (`https://www.youtube.com/iframe_api`), so timestamps can seek the video (`player.seekTo(seconds, true)`).
- Must work in current Chrome/Edge/Firefox; desktop first (1280–1920 px), usable on a laptop (1366×768). Tablet nice-to-have, phone not required.
- If you can't reach the real API while designing, build a small `mock.js` with the example data from section 4 and a switch `const USE_MOCK = false`.
- The free server sleeps after 15 min; the first request can take up to ~60 s. Show a friendly loading state („Се вчитува… првото отворање може да трае до една минута“), never a blank page.

## 3. API (already implemented)

```
GET  /api/health                      -> {"ok": true, "sednici": 3}
GET  /api/sednici                     -> list of sessions (cards on the home screen)
GET  /api/sednici/{id}                -> full result for one session (+ list of councillors)
POST /api/sednici/{id}/docx           -> .docx file; JSON body {"izmeni": {...}, "finalno": false|true}
GET  /api/sednici/{id}/docx?finalno=  -> .docx without edits (quick link)
```

### `GET /api/sednici` (example item)
```json
{"id": "aerodrom15", "opstina": "aerodrom", "ime": "15-та седница на Советот на Општина Аеродром",
 "datum": "2026-09-22", "video": "https://www.youtube.com/watch?v=zTMy_qQEprc",
 "vid": "gotova", "glasanja": 7, "tocki": 4, "znaminja": {"visoka": 2, "sredna": 1, "niska": 1}}
```

### `GET /api/sednici/{id}` (shape, values from the real Аеродром session)
```jsonc
{
  "sednica": "aerodrom15",
  "meta": {"opstina": "aerodrom", "ime": "15-та седница на Советот на Општина Аеродром",
           "datum": "2026-09-22", "video": "https://www.youtube.com/watch?v=zTMy_qQEprc"},
           // later, for short live clips: "video_start": 1110  (seconds; add to every ts)
  "prisutni": {"broj": null, "ts": null, "citat": null},   // number of present councillors, null = not said
  "sovetnici": ["Сузана Павловска", "Елена Богатиновска", "..."],   // 27 names, for the attendance checklist
  "funkcioneri": ["Муцунски"],
  "broj_sovetnici": 27,

  "tocki": [   // agenda items, in order
    {"n": 1, "naslov": "Предлог-одлука за суспензија на градежна парцела бр. 1.06 …",
     "ts": "00:18:58",              // when the item was announced (null = not found in recording)
     "glasanja": ["00:38:45"]}      // ts of the votes that belong to this item
  ],

  "glasanja": [   // ALL votes, in order. Index in this array = key used in izmeni.glasanja
    {"ts": "00:18:02", "za": 15, "protiv": 0, "vozdrzani": null,
     "citat": "…Дали има против? Не. Воздржани. Не. Вас е за 15. Констатирам дека предлогот е усвен со 15 гласа за.",
     "broj_izgovoren": true},
    {"ts": "00:18:30", "za": null, "protiv": null, "vozdrzani": null,       // null = NOT SAID in the recording
     "citat": "…крене рака. Дали има против? Воздржани васа. Констатирам дека дневниот ред … е освен.",
     "broj_izgovoren": false}
  ],
  // Votes NOT listed in any tocki[].glasanja are "before the agenda items" (agenda approval, additions…).
  // Two votes can share the same ts: assign them in order (consume the first unused vote with that ts).

  "diskusii": [   // AI draft of the discussion, one per item (may be missing entirely)
    {"n": 1, "od": "00:18:58", "do": "00:38:45", "model": "gpt-6.2-sol",
     "tekst": "Советникот Милутин Ристески посочи дека низ парцелата … Градоначалникот одговори …",
     "nema": false,          // true = "no discussion" (tekst is "")
     "proverka": []}         // e.g. ["бројката 20 ја нема во снимката"] -> show as a yellow warning
  ],

  "oznaki": [   // review flags, sorted by importance
    {"ts": "00:18:30", "tip": "broj_ne_e_izgovoren", "vaznost": "visoka",
     "poraka": "Гласањето е усвоено, но бројката ЗА не е кажана. Пополни рачно."},
    {"ts": "00:17:38", "tip": "prisutni_nepoznato", "vaznost": "sredna",
     "poraka": "Бројот на присутни советници не е кажан. Пополни рачно."},
    {"ts": "00:18:02", "tip": "nepoln_rezultat", "vaznost": "niska",
     "poraka": "Кај 5 гласања не е кажано ПРОТИВ и/или ВОЗДРЖАНИ. Во нацртот ќе пишува „нема“ — провери.",
     "site_ts": ["00:18:02", "00:38:45", "00:39:09", "00:39:34", "00:41:19"]},
    {"ts": "00:18:30", "tip": "odbiena_popravka", "vaznost": "niska",
     "poraka": "Предлог: „васа.“ → „вие сте.“ (премногу различно (0.46))"}
  ],

  "linii": [   // the transcript, ~30 s per line
    {"ts": "00:18:30", "sec": 1110, "original": "…Whisper text…", "text": "…corrected text…",
     "accepted": [{"old": "Кое", "new": "Кој е"}],
     "rejected": [{"old": "васа.", "new": "вие сте.", "reason": "премногу различно (0.46)"}]}
  ]
}
```

**Flag types (`tip`) and what the UI should do:**

| tip | vaznost | Meaning | UI action |
|---|---|---|---|
| `broj_ne_e_izgovoren` | visoka 🔴 | Vote passed, but the ZA number was not said | ▶ seek video to `ts`; ask „Колку гласаа ЗА?“ with a number field + quick buttons (e.g. „сите присутни: N“ if attendance is known); optionally ПРОТИВ/ВОЗДРЖАНИ |
| `tocka_ne_e_najdena` | visoka 🔴 | Agenda item not found in the recording | explain; let user write a note/discussion manually |
| `tocka_bez_glasanje` | visoka 🔴 | Item announced but no vote found | ▶ seek; options „Немаше гласање“ / enter numbers |
| `prisutni_nepoznato` | sredna 🟡 | Number present not said | attendance checklist (see below) |
| `zbir_ne_se_sovpaga` | sredna 🟡 | Fewer voted than present (one flag per session, lists times in `poraka`/`site_ts`) | show the vote quotes; „Во ред“ to dismiss |
| `nepoln_rezultat` | niska 🟡 | ПРОТИВ/ВОЗДРЖАНИ not said for votes in `site_ts`; draft will say „нема“ | one button **„Потврди „нема“ за сите“**, or edit a single vote |
| `otsutni` | niska 🟡 | Fewer voted than total councillors; absentees not named | attendance checklist |
| `odbiena_popravka` | niska ⚪ | AI suggested a text fix that the code rejected | belongs to the transcript tab only, not the minutes; show as „Предлог од AI“ info. Do NOT include in the review wizard progress |

**Time helper:** `ts "HH:MM:SS"` → seconds; seek to `(meta.video_start || 0) + seconds`. YouTube id = the `v=` param of `meta.video`.

## 4. User edits (`izmeni`) — stored in localStorage, sent on download

```jsonc
{
  "pocetok": "12:30",                       // session start time (HH:MM)
  "kraj": "13:15",                          // session end time
  "prisutni": 27,                           // number of present councillors
  "prisutni_iminja": ["Сузана Павловска", "..."],
  "otsutni_iminja": [],                     // [] = explicitly "nobody absent" (prints „нема“)
  "glasanja": {                             // key = index in rez.glasanja (0-based, as a string)
    "1": {"za": 15, "protiv": 0, "vozdrzani": 0, "predmet": "Дневен ред со дополнувањето"},
    "0": {"predmet": "Дополнување на дневниот ред"}
  },
  "diskusii": {"1": "edited discussion text…", "2": ""}   // key = item number n; "" = "no discussion"
}
```
- Any field can be omitted. Only send what the user changed/confirmed.
- `predmet` = what a pre-agenda vote was about (the backend can't know). Offer a dropdown with suggestions: „Записник од претходната седница“, „Дневен ред“, „Дополнување на дневниот ред“, „Дополнување: точка N — <title>“ (one per agenda item), „Друго…“ (free text).
- Download: `POST /api/sednici/{id}/docx` with `{"izmeni": <izmeni>, "finalno": false}` (draft with colors) or `true` (clean final minutes: title „ЗАПИСНИК“, no colors, no AI labels). Response is a file; save it with the filename from `Content-Disposition` (fallback `zapisnik_<id>.docx`).
- Keep an **undo** (at least the last ~20 edits) and a „Врати на почетно“ (reset this session's edits, with confirmation).

## 5. Screens and UX

### 5.1 Home — „Седници“
- Header: product name „Записничар“ + one-line value proposition: „Од снимка на седница до нацрт-записник — за минути, не часови.“
- Cards for each session: municipality, session name, date, „4 точки · 7 гласања“, flags summary („🔴 2 за пополнување“ / „✓ Готово“ computed from the user's local edits), progress bar of resolved flags, buttons „Отвори“ and a small „Видео ↗“.
- A second section **„Пробај во живо“** (live clips, see 5.5).
- Short „Како работи“ strip (3–4 steps with icons): Снимка → Транскрипт → Гласања и проверки → Записник.

### 5.2 Session workspace (the main screen)
Two-column layout:
- **Left (≈40%), sticky: the video box.** Embedded YouTube player. Under it: current item/vote context („Точка 1 · гласање 00:38:45“) and buttons „◀ 10с“, „10с ▶“, „▶ Пушти од тука“.
- **Right (≈60%): tabs**
  1. **„Проверки“ (default when there are open red/yellow flags)** — the **guided wizard**. One card at a time: icon + plain-language question, the quote from the recording (`citat`, shortened around „Констатирам…“), a „▶ Слушни“ chip that seeks the video, and big answer controls. Buttons „Потврди“, „Прескокни“, „Назад“. Top: „2 од 5 проверки“ progress. Finishing shows a success state with a button to the document.
  2. **„Записник“** — the minutes as a **structured, editable document** that looks like the real paper (serif font, A4-like column). Sections in this order:
     - Title „НАЦРТ-ЗАПИСНИК“, session name, date, start time (editable time field).
     - Attendance: „На седницата присуствуваа **N** советници“ + **checklist of all councillors** (from `sovetnici`): everyone checked by default; unchecking someone moves them to „Отсутни“ and updates N. A „Сите се присутни“ shortcut.
     - Votes before the agenda items: each with its `predmet` dropdown and the vote sentence.
     - Agenda (list of item titles).
     - For each item: title; **discussion block** (AI text, labeled „Нацрт од AI — провери“ with model name and a ▶ chip to `od`; buttons „Прифати“, „Уреди“ (inline textarea), „Немаше дискусија“; `proverka` warnings in yellow); then the vote sentence(s).
     - End time (editable) and signature lines.
     The vote sentence is rendered like „Беше ставено на гласање и усвоено со **16** гласа ЗА, нема ПРОТИВ и нема ВОЗДРЖАНИ.“ — every number is a **clickable chip**: click opens a small popover with a number input (validated: not negative; warn if ЗА+ПРОТИВ+ВОЗДРЖАНИ > present). Missing values (`null`) show as a **red** „___“ chip (must fill); unspoken ПРОТИВ/ВОЗДРЖАНИ show as a **yellow** „нема“ chip (confirm). Values the user entered show a small „✎ рачно“ marker.
     **Every timestamp in the document is a chip** (e.g. „00:38:45“) — clicking it seeks the video. Hover shows the quote.
  3. **„Транскрипт“** — the full corrected transcript, one row per `linii` item with a ts chip (click → seek). While the video plays, highlight the current row and auto-scroll (toggle „Следи го видеото“). Show AI corrections subtly (`accepted`: underline, tooltip „Whisper: <old>“). `rejected` suggestions = the `odbiena_popravka` flags: small „Предлог од AI“ badge with tooltip; read-only is fine. Search box („Пребарај во транскриптот“).
- **Top bar of the workspace:** back to „Седници“, session name, save status („Зачувано“ — automatic), undo, and the primary button **„Преземи записник“**.
- **Download dialog:** two choices — „Нацрт (со бои за проверка)“ and „Финален записник“. If red flags are still open, show a clear warning listing them („Останува 1 непополнета бројка: 00:18:30“) with „Оди до проверката“ and „Сепак преземи“.

### 5.3 Video ↔ document sync (key wow-factor)
- Clicking any ts chip anywhere → video seeks and plays.
- While the video plays, the workspace shows which item/vote is being discussed (based on `tocki[].ts` and `glasanja[].ts`), and the transcript tab highlights the current line.

### 5.4 Empty/edge states
- No `diskusii` for an item → dashed box „Дискусијата не е генерирана — напиши ја или ▶ слушни го делот 00:18:58–00:38:45“.
- Item with no vote → „Во снимката нема гласање по оваа точка.“
- API error → friendly card with retry; never a stack trace.

### 5.5 „Пробај во живо“ (live processing of short clips) — backend endpoint coming, build the UI now
- `GET /api/sednici` will also return items with `"vid": "isecok"` plus `"trae": "04:12"` and `"obraboteno": true|false`. Show them as cards „Аеродром — гласање за Буџет (4 мин)“ with a button **„Обработи во живо“**.
- Processing uses **Server-Sent Events**: `new EventSource("/api/isecoci/{id}/obrabotka")`. Events (JSON in `data:`):
  - `{"cekor": "korekcija", "poraka": "Поправка на текстот…", "procent": 35}` (also `glasanja`, `diskusija`, …)
  - `{"gotovo": true, "rezultat": { …same shape as GET /api/sednici/{id}… }}` → open the normal workspace with this result
  - `{"greska": "…"}` → close the stream and show: **„Обработката во живо моментално не е достапна. Погледнете ги готовите седници.“** with buttons to the ready sessions.
- Show an animated step list: „✓ Транскрипт (Whisper, однапред) → ⏳ Поправка на текстот → Гласања и проверки → Резиме на дискусијата“. Time out after 90 s with the same fallback message.
- For clips, timestamps are relative to the clip: always add `meta.video_start`.

## 6. Visual direction
- Civic, trustworthy, calm — think modern government service (clear, generous whitespace), not a flashy startup. But it must look **finished and premium**, not like a default template.
- The document column should feel like paper (serif, e.g. "Source Serif"/"PT Serif" with Cyrillic support); the UI chrome a clean sans with full Cyrillic support (e.g. "Inter", "IBM Plex Sans", "Noto Sans" — check Macedonian letters ѓ ќ ѕ џ љ њ render).
- Semantic colors used consistently: red = must fill, amber/yellow = check, green = done, neutral gray = AI draft label. Never rely on color alone (icons + text too).
- Large readable type (body ≥ 16 px, document ≥ 17 px), big click targets, visible focus states, keyboard navigation in the wizard (Enter = Потврди).
- Subtle, purposeful motion only (card transitions in the wizard, progress fill, check animation on completion).

## 7. Out of scope
Login/users, server-side saving, editing the raw transcript text, uploading new videos, mobile phone layout, translations.

## 8. Acceptance checklist
- [ ] Home lists the 3 sessions from `/api/sednici` with flag counts and local progress.
- [ ] Workspace: YouTube plays in the box; every timestamp chip seeks the video.
- [ ] Wizard walks through all non-`odbiena_popravka` flags; answers update the document and `izmeni`.
- [ ] Attendance checklist from `sovetnici` sets `prisutni`, `prisutni_iminja`, `otsutni_iminja`.
- [ ] Vote numbers editable inline; nulls red, unspoken „нема“ yellow; manual values marked.
- [ ] Discussion: accept / edit / „Немаше дискусија“; proverka warnings visible.
- [ ] Edits survive a page reload (localStorage); undo works; reset works.
- [ ] Download draft and final `.docx` via `POST /api/sednici/{id}/docx`; warning when red flags remain.
- [ ] Live clip cards + SSE progress UI + fallback message (can be tested with a mock until the endpoint exists).
- [ ] Friendly loading state for the ~60 s cold start; no blank screens or raw errors.
- [ ] All UI text in Macedonian.
