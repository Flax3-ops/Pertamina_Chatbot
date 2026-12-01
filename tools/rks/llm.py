"""Pemanggilan LLM tunggal untuk penyusunan RKS. Mudah di-mock pada test (``llm.complete``)."""
from __future__ import annotations

import json
import logging
import re

import config

log = logging.getLogger(__name__)


def available() -> bool:
    return bool(config.OPENROUTER_API_KEY)


def complete(prompt: str, *, system: str = "", temperature: float = 0.2, timeout: float = 120) -> str | None:
    """Kembalikan teks jawaban LLM, atau None bila LLM tidak tersedia/gagal (pemanggil memakai cadangan)."""
    if not available():
        return None
    try:
        from langchain_core.messages import HumanMessage, SystemMessage
        from langchain_openrouter import ChatOpenRouter
        model = ChatOpenRouter(model=config.LLM_MODEL_NAME, api_key=config.OPENROUTER_API_KEY,
                               temperature=temperature, timeout=int(timeout * 1000), max_retries=1)
        messages = ([SystemMessage(content=system)] if system else []) + [HumanMessage(content=prompt)]
        content = model.invoke(messages).content
        if isinstance(content, list):
            content = "".join(x.get("text", "") if isinstance(x, dict) else str(x) for x in content)
        return str(content).strip() or None
    except Exception as exc:  # noqa: BLE001 - LLM bersifat opsional
        log.warning("Panggilan LLM RKS gagal: %s", exc)
        return None


def parse_json(text: str | None):
    """Ambil objek/larik JSON dari jawaban LLM (toleran terhadap pagar kode dan teks pengantar)."""
    if not text:
        return None
    clean = re.sub(r"<think>.*?</think>", "", text, flags=re.S).strip()
    clean = re.sub(r"^```(?:json)?\s*|\s*```$", "", clean, flags=re.I).strip()
    for candidate in (clean, *re.findall(r"(\{.*\}|\[.*\])", clean, flags=re.S)):
        try:
            return json.loads(candidate)
        except (ValueError, TypeError):
            continue
    return None
