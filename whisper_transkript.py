# transkript.py
import sys, time
import numpy as np
import torch, librosa
from transformers import WhisperForConditionalGeneration, WhisperProcessor
from peft import PeftModel
import re, zlib

# ====== ПОДЕСУВАЊА ======
AUDIO_PATH = r"C:\Users\lukas\aerodrom15.wav"
OUTPUT_PATH = r"C:\Users\lukas\aerodrom15_transkript.txt"
BASE_MODEL = "openai/whisper-large-v3-turbo"
LORA_MODEL = "vezilka-ai/vezilka-whisper-large-v3-turbo-mk-lora"
USE_VEZILKA = True
CHUNK_SECONDS = 30
BATCH_SIZE = 8          # ако добиеш "CUDA out of memory", намали на 4
SILENCE_RMS = 0.005     # потивки парчиња се прескокнуваат; 0 = исклучено
# ========================

if not torch.cuda.is_available():
    sys.exit("CUDA не е достапна.")
dev, dtype = "cuda", torch.float16
print("GPU:", torch.cuda.get_device_name(0))

print("Вчитувам модел...")
proc = WhisperProcessor.from_pretrained(BASE_MODEL)
model = WhisperForConditionalGeneration.from_pretrained(BASE_MODEL, torch_dtype=dtype)
if USE_VEZILKA:
    model = PeftModel.from_pretrained(model, LORA_MODEL)
    model = model.merge_and_unload()
model = model.to(dev).eval()

print("Вчитувам аудио...")
audio, sr = librosa.load(AUDIO_PATH, sr=16000, mono=True)
total = len(audio) / sr
print(f"Должина: {total / 60:.1f} мин")

def ts(sec):
    return f"{int(sec // 3600):02d}:{int(sec % 3600 // 60):02d}:{int(sec % 60):02d}"
def clean(t):
    # остави само кирилица, бројки и интерпункција (го брише „เ“ и сл.)
    t = re.sub(r"[^\u0400-\u04FF0-9\s.,!?;:\"'()%\-–„“]", "", t)
    t = re.sub(r"\s+", " ", t).strip()
    return t if len(t) >= 3 else ""

def is_loop(t):
    # заглавено: многу долг „збор“ или речиси исти зборови постојано
    words = t.split()
    if any(len(w) > 40 for w in words):
        return True
    return len(words) >= 20 and len(set(words)) / len(words) < 0.3

def collapse(t):
    # „добродобродобро“ -> „добро“, „сте сте сте“ -> „сте“
    t = re.sub(r"(.{2,15}?)\1{3,}", r"\1", t)
    t = re.sub(r"\b(\w+)(\s+\1\b){2,}", r"\1", t)
    return t
chunk = CHUNK_SECONDS * sr
starts = list(range(0, len(audio), chunk))
t0 = time.time()

with open(OUTPUT_PATH, "w", encoding="utf-8") as out:
    for b in range(0, len(starts), BATCH_SIZE):
        batch_starts, pieces = [], []
        for s in starts[b:b + BATCH_SIZE]:
            p = audio[s:s + chunk]
            if len(p) < sr:
                continue
            if np.sqrt(np.mean(p ** 2)) < SILENCE_RMS:
                continue
            batch_starts.append(s)
            pieces.append(p)
        if not pieces:
            continue

        feats = proc(pieces, sampling_rate=sr, return_tensors="pt").input_features
        feats = feats.to(dev, dtype=dtype)
        with torch.no_grad():
            ids = model.generate(feats, language="mk", task="transcribe")
        texts = proc.batch_decode(ids, skip_special_tokens=True)

        for s, p, t in zip(batch_starts, pieces, texts):
            t = clean(t)
            if t and is_loop(t):  # заглавило: пробај пак со забрана за повторување
                f1 = proc(p, sampling_rate=sr, return_tensors="pt").input_features.to(dev, dtype=dtype)
                with torch.no_grad():
                    i1 = model.generate(f1, language="mk", task="transcribe", no_repeat_ngram_size=4)
                t2 = clean(proc.batch_decode(i1, skip_special_tokens=True)[0])
                if t2 and not is_loop(t2):
                    t = t2
            t = collapse(t)
            if not t:
                continue
            line = f"[{ts(s / sr)}] {t}"
            print(line)
            out.write(line + "\n")
        out.flush()

        done = min((b + BATCH_SIZE) * CHUNK_SECONDS, total)
        print(f"--- {done / 60:.0f}/{total / 60:.0f} мин  ({time.time() - t0:.0f} сек)")

print("Зачувано во:", OUTPUT_PATH)