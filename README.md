# Записничар — pipeline

## Структура
```
app/pipeline/      <- логиката (истите функции подоцна ги повикува веб-апликацијата)
  transcript.py    читање транскрипт, сечење пред отворањето, бришење повторени реченици
  glossary.py      речник во три слоја (општ + општина + дневен ред)
  llm.py           повик до LLM (OpenAI-компатибилен; LLM_MOCK=1 за тест без API)
  correct.py       LLM поправка, ред по ред, со задржани timestamps
  verify.py        проверка збор-по-збор: што од поправките се прифаќа
  votes.py         гласања, присутни, точки — само со правила, без LLM
  flags.py         ознаки за записничарот
  run.py           го пушта сè за една седница -> data/sednici/<id>/rezultat.json
data/
  recnik/opsto.json, recnik/opstini/<opstina>.json
  sednici/<id>/meta.json, dneven_red.txt, transkript.txt   (влез)
  sednici/<id>/rezultat.json                                (излез)
eval/              <- (следно) споредба со официјалниот записник
zapisnici/         <- официјалните записници; ги чита САМО eval/, никогаш app/
```

## Пуштање (PowerShell, од фолдерот на проектот)
Без LLM (тест на гласања и ознаки):
```
$env:LLM_MOCK = "1"
python -m app.pipeline.run berovo12 bitola10 aerodrom15
```
Со LLM:
```
Remove-Item Env:LLM_MOCK
$env:LLM_BASE_URL = "https://api.anthropic.com/v1/"
$env:LLM_API_KEY  = "..."
$env:LLM_MODEL    = "claude-haiku-5-5"
python -m app.pipeline.run aerodrom15
```

## Нова седница
1. Направи `data/sednici/<id>/` со `meta.json`, `dneven_red.txt` (точки од решението за свикување), `transkript.txt` (од Whisper).
2. Ако е нова општина: `data/recnik/opstini/<opstina>.json`.
