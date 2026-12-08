"""Повик до LLM преку OpenAI-компатибилен API.

Истиот код работи со VEZILKA, OpenAI, Anthropic... се менуваат само променливите:
    LLM_BASE_URL, LLM_API_KEY, LLM_MODEL
LLM_MOCK=1  -> не прави вистински повик, го враќа текстот непроменет (за тестирање).
"""
import os


def is_mock() -> bool:
    return os.environ.get("LLM_MOCK") == "1"


def chat(system: str, user: str) -> str:
    if is_mock():
        return user
    from openai import OpenAI  # увоз тука, за mock да работи и без инсталиран openai
    client = OpenAI(
        base_url=os.environ.get("LLM_BASE_URL") or None,
        api_key=os.environ["LLM_API_KEY"],
    )
    r = client.chat.completions.create(
        model=os.environ["LLM_MODEL"],
        temperature=0,
        messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
    )
    return r.choices[0].message.content or ""
