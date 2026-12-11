# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Stack

Static HTML/CSS/JavaScript (ES modules, no build step) in `frontend/`, served by the FastAPI app (`app/server.py`) from the same origin. Deployed as one Render Web Service (free tier: sleeps after 15 min, cold start up to ~60 s; only `pip install` runs, never npm). Confirmed by the user.

## Users

- **Записничар (minute-taker)** of a Macedonian municipal council: municipal staff, often not tech-savvy, sometimes older. Today they listen to hours of recording and write the minutes by hand. Job: produce correct official minutes (записник) of a session quickly, checking only what the recording leaves unclear.
- **Hackathon jury** (VEZILKA AI hackathon, FINKI, 12–13.12.2026) opening a public link, possibly on a phone. They must understand the product within ~30 seconds and never meet a broken screen.

## Product Purpose

Turn a video recording of a council session into a draft of the official minutes, then let the minute-taker review it next to the video, fill what is missing, and download a `.docx`. Success: minutes in minutes instead of hours, with zero wrong numbers.

## Positioning

Numbers (votes, attendance, agenda items) are extracted by rules from the recording and never by AI; AI only corrects transcript text and drafts discussion summaries, always marked as drafts. Where the recording does not say a number, the app does not guess: it raises a flag and jumps the video to that moment. Measured on 3 sessions against the official minutes: 0 wrong numbers.

## Operating Context

- Input: YouTube recording of the session (public), Whisper transcript made locally, agenda from the convocation, municipality glossary (councillors, places).
- Output: `.docx` minutes, as a draft (coloured review marks) or final (clean, „ЗАПИСНИК“).
- Review happens with the video beside the document; the minute-taker confirms flags (missing ЗА count, attendance, unspoken ПРОТИВ/ВОЗДРЖАНИ).
- Official minutes follow a fixed civic form: title, attendance, agenda, per item discussion and vote sentence, signatures.

## Capabilities and Constraints

- API: `/api/sednici`, `/api/sednici/{id}`, `POST /api/sednici/{id}/docx` with `{izmeni, finalno}`; live clip processing (`/api/isecoci/{id}/obrabotka`, SSE) is planned and required for the demo.
- No login, no database: user edits live in the browser (localStorage) and reach the server only on download.
- Three ready sessions (Берово, Битола, Аеродром) plus 3–4 short live clips.
- All UI text in Macedonian (Cyrillic incl. ѓ ќ ѕ џ љ њ ѝ). Phone and desktop both required.

## Brand Commitments

Name „Записничар“. Calm, trustworthy civic tone; plain Macedonian, no jargon. Visual world from the Claude Design mock-ups (official-folder blue, paper sheet, ruled lines, session tape) is kept by the user's decision; typography and spacing must be reworked to not look generic.

## Evidence on Hand

- `demo/*.json`: real results for 3 sessions; `eval/`: comparison with official minutes (0 wrong numbers, 25/28 ЗА filled, 3 flagged).
- No testimonials, customers or usage numbers exist; do not invent them.

## Product Principles

1. Never guess a number; flag it and show where to listen.
2. The app asks, the human answers: one clear question at a time.
3. Draft vs. final is always visible; AI text is always labelled.
4. Nothing is lost: edits autosave locally, undo is always there.
5. Works on the jury's phone as well as the clerk's desktop.

## Accessibility & Inclusion

Older, non-technical users: large readable type, 44 px+ targets, visible focus, colour never alone (icon/word too), keyboard-friendly wizard, reduced-motion respected.
