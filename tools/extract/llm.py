"""Pemanggilan LLM ekstraksi (kontrak-02 §5.5)."""
from __future__ import annotations

import logging

import config
from tools.rks.llm import parse_json

log = logging.getLogger(__name__)


def complete_json(prompt: str, *, system: str, timeout: float = 120) -> dict | None:
    """Model = config.EXTRACT_LLM_MODEL, temperature 0, max_retries 1. None bila
    EXTRACT_LLM_ENABLED false, OPENROUTER_API_KEY kosong, gagal, atau JSON tidak terbaca
    (pakai tools.rks.llm.parse_json). Test WAJIB mem-patch fungsi ini."""
    if not config.EXTRACT_LLM_ENABLED or not config.OPENROUTER_API_KEY:
        return None
    try:
        from langchain_core.messages import HumanMessage, SystemMessage
        from langchain_openrouter import ChatOpenRouter
        model = ChatOpenRouter(model=config.EXTRACT_LLM_MODEL, api_key=config.OPENROUTER_API_KEY,
                               temperature=0, timeout=int(timeout * 1000), max_retries=1)
        messages = ([SystemMessage(content=system)] if system else []) + [HumanMessage(content=prompt)]
        content = model.invoke(messages).content
        if isinstance(content, list):
            content = "".join(x.get("text", "") if isinstance(x, dict) else str(x) for x in content)
        hasil = parse_json(str(content).strip() or None)
    except Exception as exc:  # noqa: BLE001 - LLM bersifat opsional
        log.warning("Panggilan LLM ekstraksi gagal: %s", exc)
        return None
    return hasil if isinstance(hasil, dict) else None
