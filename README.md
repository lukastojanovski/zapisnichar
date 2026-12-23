# Zapisnichar (Записничар)

**Draft minutes of a municipal council session from its video recording, with every vote count checked by code, not by AI.**

Built in 2026 by team **LADs** for the VEZILKA hackathon (AJ HACK) at FINKI, Skopje. Finalist, 9th of 67 teams.

**Live app:** https://zapisnichar.onrender.com (free hosting; the first load can take up to a minute). The interface and the output are in Macedonian.

![Home: processed council sessions](docs/screenshot-home.png)

## The problem

Every Macedonian municipal council records its sessions, and a clerk then writes the official minutes by hand: who attended, each agenda item, each vote with its FOR, AGAINST and ABSTAINED counts, and a summary of the discussion. That means listening to hours of video.

Speech-to-text only gives raw text, not minutes. Asking a language model to write the minutes is risky, because it can invent a name or a vote count, and a wrong number in an official document is worse than a blank one.

## How it works

The rule behind the design: **AI proposes, code checks, a person decides.**

1. **Transcription.** Whisper large-v3-turbo with VEZILKA's Macedonian LoRA, run locally. Audio is cut at the quietest moment between 24 and 30 seconds, so words are not split. This step is not part of the web app.
2. **Clean-up.** Everything before "I open the session" is set aside, and sentences Whisper repeated are removed.
3. **Correction, suggested by AI.** A language model receives 15 lines at a time, plus a glossary of councillor names, places and the agenda.
4. **Correction, checked by code.** Every suggested change is checked word by word. It is rejected if it deletes content, adds words, changes a number, changes a name from the glossary, is too different from the original, or rewrites more than 25% of the line. Rejected changes keep Whisper's text.
5. **Votes, attendance and agenda items, by rules only.** Regular expressions plus tolerant matching for Whisper's spelling errors ("освоен" is read as "усвоен", *adopted*). Votes are read from the original transcript, so AI cannot change them.
6. **Flags.** What the recording does not say is flagged for the clerk instead of guessed: a vote adopted without a spoken number, an agenda item that was never announced, a call to vote with no recognised result.
7. **Discussion summaries.** AI writes a short summary per agenda item. Code checks that every name and number in it occurs in the recording, and the summary is labelled as an AI draft.
8. **Draft minutes.** A Word document built from a template, without AI. Red means *must fill in*, yellow means *check*.

![Workspace: video, session timeline, checks and the draft minutes](docs/screenshot-workspace.webp)

In the web app the clerk opens a session, jumps to each flagged moment in the video, edits the draft and downloads the `.docx`. There are two more features:

- **Try it live.** Five short clips from the sessions are processed while you watch: correction, votes, flags and summaries. Transcription is done in advance. Nothing is stored.
- **Ask the session.** Citizens and journalists can ask questions in Cyrillic or Latin. The app finds relevant transcript lines by meaning (embeddings), always adds the rule-extracted facts, and removes sentences with names or numbers that are not in the source. With no basis, it answers *"I did not find this in the recording."*

## Accuracy

We compared the app's vote counts with the published official minutes. The comparison lives in `eval/`; the app itself never reads official minutes.

| Session | FOR counts: correct / flagged | AGAINST and ABSTAINED: correct / flagged |
|---|---|---|
| Berovo, 12th | 11 / 0 | 1 / 21 |
| Bitola, 10th | 9 / 1 | 10 / 0 |
| Aerodrom, 15th | 5 / 2 | 2 / 12 |
| Aerodrom, 3rd (held out) | 6 / 2 | 4 / 12 |
| **Total (98 numbers)** | **31 / 5** | **17 / 45** |

**0 wrong numbers.** "Flagged" means the app left the number for the clerk, usually because it was never said aloud (for example, "AGAINST: none" is often skipped). This is not 100% accuracy; it means the app did not put a wrong number in the draft.

The rules were not changed for Aerodrom 3rd, so it is the fairest test. It first had one wrong value because Whisper dropped 30 seconds of audio; that part was transcribed again and inserted by hand.

The "Ask the session" feature answers 9 of 9 questions on our own small test set (`eval/prasaj.py`), with a further 24 edge-case questions in `eval/rubni.py`.

## Known limits

- Tested on only 4 sessions from 3 municipalities. Another council chair may phrase votes differently.
- A municipality without its own glossary file stops the pipeline (`app/pipeline/glossary.py`).
- Only the first 20 agenda items are detected, and items past 20 are not flagged.
- Attendance is not scored: in Bitola, 23 was spoken, but the official minutes say 30.
- AI correction sometimes changes correct words or dialect.
- New sessions cannot be uploaded in the web app; they are processed locally.
- Whisper's word error rate and the time saved for clerks were never measured.
- Macedonian only.
- The VEZILKA Whisper LoRA is licensed CC BY-NC 4.0 (non-commercial).

## Running it locally

Requires Python 3.12. API keys are read from environment variables only, never from the code.

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt

# without any API key: AI steps return the text unchanged
$env:LLM_MOCK="1"
.venv\Scripts\python.exe -m app.pipeline.run berovo12 bitola10 aerodrom15

# web app on http://127.0.0.1:8000
.venv\Scripts\python.exe -m uvicorn app.server:app --reload
```

| Variable | Used for |
|---|---|
| `LLM_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL` | transcript correction (OpenAI-compatible) |
| `DISK_MODEL` (+ optional `DISK_API_KEY`, `DISK_BASE_URL`) | discussion summaries |
| `QA_BASE_URL`, `QA_API_KEY`, `QA_MODEL` | "Ask the session" answers |
| `EMBED_BASE_URL`, `EMBED_API_KEY`, `EMBED_MODEL` | "Ask the session" search |

Models used: gpt-4.1-mini (correction), gpt-6.2-sol (summaries), and through the VEZILKA gateway qwen4-6 (answers) and qwen3-embedding-0.6b (search).

## Project layout

```text
app/pipeline/   transcript, correct, verify, votes, flags, diskusija, run
app/nacrt.py    Word draft from rezultat.json
app/qa/         "Ask the session": embeddings, search, checked answers
app/server.py   FastAPI: API + serves frontend/
frontend/       plain HTML, CSS and ES modules, no build step
demo/           frozen, checked results that the app serves
data/           session inputs (transcript, agenda) and glossaries
eval/           comparison with official minutes (app/ never reads them)
```

## Team

Team **LADs**:

- **Luka Stojanovski** ([@lukastojanovski](https://github.com/lukastojanovski)): all of the code: transcription, the processing pipeline, the web app, "Ask the session" and the evaluation.
- **Andrej Shehtanski**: the hackathon presentation.

Coats of arms from Wikimedia Commons (credits in the app's footer).
