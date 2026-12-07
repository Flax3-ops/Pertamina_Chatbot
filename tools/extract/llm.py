"""Pemanggilan LLM ekstraksi (kontrak-02 §5.5). STUB P0, diimplementasikan Paket A."""
from __future__ import annotations


def complete_json(prompt: str, *, system: str, timeout: float = 120) -> dict | None:
    """Model = config.EXTRACT_LLM_MODEL, temperature 0, max_retries 1. None bila
    EXTRACT_LLM_ENABLED false, OPENROUTER_API_KEY kosong, gagal, atau JSON tidak terbaca
    (pakai tools.rks.llm.parse_json). Test WAJIB mem-patch fungsi ini."""
    raise NotImplementedError
