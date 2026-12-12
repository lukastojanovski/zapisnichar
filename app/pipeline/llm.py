"""Повик до LLM преку OpenAI-компатибилен API.

Истиот код работи со VEZILKA, OpenAI, Anthropic... се менуваат само променливите:
    LLM_BASE_URL, LLM_API_KEY, LLM_MODEL      -> поправка на текстот (correct.py)
    DISK_BASE_URL, DISK_API_KEY, DISK_MODEL   -> резиме на дискусијата (diskusija.py);
                                                 ако некоја ја нема, се зема LLM_*
    QA_BASE_URL, QA_API_KEY, QA_MODEL         -> „Прашај ја седницата“ (app/qa/odgovor.py); ако ја нема, LLM_*
LLM_MOCK=1  -> не прави вистински повик, го враќа текстот непроменет (за тестирање).
"""
import os

USAGE: list[dict] = []  # потрошени токени по повик (за пресметка на цена)


def is_mock() -> bool:
    return os.environ.get("LLM_MOCK") == "1"


def _env(prefix: str, name: str) -> str | None:
    return os.environ.get(f"{prefix}_{name}") or os.environ.get(f"LLM_{name}")


def chat(system: str, user: str, prefix: str = "LLM", timeout: float | None = None) -> str:
    if is_mock():
        return user
    from openai import BadRequestError, OpenAI  # увоз тука, за mock да работи и без инсталиран openai
    client = OpenAI(base_url=_env(prefix, "BASE_URL") or None, api_key=_env(prefix, "API_KEY"),
                    timeout=timeout, max_retries=1 if timeout else 2)
    model = _env(prefix, "MODEL")
    msgs = [{"role": "system", "content": system}, {"role": "user", "content": user}]
    # Qwen на VEZILKA: без чекорот „размислување“, за побрз одговор
    extra = {"chat_template_kwargs": {"enable_thinking": False}} if (model or "").lower().startswith("qwen") else None
    try:
        r = client.chat.completions.create(model=model, temperature=0, messages=msgs, extra_body=extra)
    except BadRequestError as e:
        if "temperature" not in str(e):
            raise
        r = client.chat.completions.create(model=model, messages=msgs, extra_body=extra)  # пр. gpt-6.x: само default temperature
    if r.usage:
        USAGE.append({"model": model, "vlez": r.usage.prompt_tokens, "izlez": r.usage.completion_tokens})
    return r.choices[0].message.content or ""
