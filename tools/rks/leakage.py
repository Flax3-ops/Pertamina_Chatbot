"""Penjaga kebocoran fakta dari contoh RKS lain (kontrak-01 §5.6)."""
from __future__ import annotations

import copy
import re

from .structure import LOCKED_LABELS
from .taxonomy import KODE_ASET_RE, kode_baku, normalize

DIISI_PENAWAR = "[Diisi Penawar]"

KAPASITAS_RE = re.compile(r"\d[\d.,]*\s*(?:KL|kl|M3|m3|m³|ton|GPM|MW|MMSCFD)\b")
BADAN_USAHA_RE = re.compile(r"\bPT\.?\s+[A-Z][\w&.\-]*(?:\s+[A-Z][\w&.\-]*){0,4}")

PENGGANTI = {
    "kode": "[kode aset]",
    "kapasitas": "[kapasitas]",
    "perusahaan": "[nama perusahaan]",
    "lokasi": "[lokasi pekerjaan]",
}


def _has(norm_haystack: str, norm_term: str) -> bool:
    """Frasa utuh pada batas kata, dibandingkan setelah taxonomy.normalize."""
    return bool(norm_term) and f" {norm_term} " in f" {norm_haystack} "


def _map_strings(node, fn):
    """Salin struktur dengan menerapkan fn pada setiap string yang boleh dipindai."""
    if isinstance(node, str):
        return node if node == DIISI_PENAWAR else fn(node)
    if isinstance(node, list):
        return [_map_strings(v, fn) for v in node]
    if isinstance(node, dict):
        return {k: _map_strings(v, fn) for k, v in node.items()}
    return copy.deepcopy(node)


def _map_content(content: dict, fn) -> dict:
    out = {}
    for key, val in content.items():
        if key == "cover" and isinstance(val, dict):
            out[key] = {k: (copy.deepcopy(v) if k == "judul" else _map_strings(v, fn)) for k, v in val.items()}
        elif key == "ketentuan" and isinstance(val, list):
            out[key] = [copy.deepcopy(row) if isinstance(row, dict) and row.get("label") in LOCKED_LABELS
                        else _map_strings(row, fn) for row in val]
        else:
            out[key] = _map_strings(val, fn)
    return out


def guard_leakage(content: dict, contoh_text: str, allowed_text: str,
                  lokasi_kb: list[str]) -> tuple[dict, list[dict]]:
    """Kembalikan (content_baru, issues). content tidak dimutasi (deep copy)."""
    result = copy.deepcopy(content)
    contoh_text = contoh_text or ""
    if not contoh_text.strip():
        return result, []

    scanned: list[str] = []
    _map_content(content, lambda s: (scanned.append(s), s)[1])
    hasil_text = "\n".join(scanned)

    n_contoh = normalize(contoh_text)
    n_allowed = normalize(allowed_text or "")
    kode_contoh = {kode_baku(m.group(0)) for m in KODE_ASET_RE.finditer(contoh_text)}
    kode_allowed = {kode_baku(m.group(0)) for m in KODE_ASET_RE.finditer(allowed_text or "")}

    def leaks(norm_term: str) -> bool:
        return _has(n_contoh, norm_term) and not _has(n_allowed, norm_term)

    # Setiap aturan: (jenis, daftar kunci yang bocor, fungsi yang memberi kunci pada kecocokan teks mentah).
    issues: list[dict] = []
    rules: list[tuple[str, set[str], object]] = []  # (jenis, kunci bocor, regex)
    seen_label: dict[tuple[str, str], str] = {}

    def register(jenis: str, key: str, label: str) -> None:
        if (jenis, key) not in seen_label:
            seen_label[(jenis, key)] = label

    bocor_kode = set()
    for m in KODE_ASET_RE.finditer(hasil_text):
        k = kode_baku(m.group(0))
        if k in kode_contoh and k not in kode_allowed:
            bocor_kode.add(k)
            register("kode", k, m.group(0))
    rules.append(("kode", bocor_kode, KODE_ASET_RE))

    bocor_kap = set()
    for m in KAPASITAS_RE.finditer(hasil_text):
        k = normalize(m.group(0))
        if leaks(k):
            bocor_kap.add(k)
            register("kapasitas", k, m.group(0))
    rules.append(("kapasitas", bocor_kap, KAPASITAS_RE))

    bocor_pt = set()
    for m in BADAN_USAHA_RE.finditer(hasil_text):
        if "pertamina" in m.group(0).casefold():
            continue
        k = normalize(m.group(0))
        if leaks(k):
            bocor_pt.add(k)
            register("perusahaan", k, m.group(0).strip().rstrip(".-"))
    rules.append(("perusahaan", bocor_pt, BADAN_USAHA_RE))

    n_hasil = normalize(hasil_text)
    lokasi_bocor: dict[str, str] = {}
    for lok in sorted({str(x).strip() for x in (lokasi_kb or []) if str(x).strip()}, key=len, reverse=True):
        k = normalize(lok)
        if _has(n_hasil, k) and leaks(k):
            lokasi_bocor[k] = lok
            register("lokasi", k, lok)

    def replace(text: str) -> str:
        for jenis, bocor, regex in rules:
            if not bocor:
                continue
            if jenis == "kode":
                key = lambda m: kode_baku(m.group(0))  # noqa: E731
            elif jenis == "perusahaan":
                key = lambda m: normalize(m.group(0))  # noqa: E731
            else:
                key = lambda m: normalize(m.group(0))  # noqa: E731

            def sub(m, jenis=jenis, bocor=bocor, key=key):
                if jenis == "perusahaan":
                    nama = m.group(0)
                    inti = nama.rstrip(".-")  # titik/tanda hubung penutup kalimat bukan bagian nama
                    if "pertamina" in nama.casefold() or key(m) not in bocor:
                        return nama
                    return PENGGANTI[jenis] + nama[len(inti):]
                return PENGGANTI[jenis] if key(m) in bocor else m.group(0)
            text = regex.sub(sub, text)
        for k, lok in lokasi_bocor.items():
            text = re.sub(rf"(?<!\w){re.escape(lok)}(?!\w)", PENGGANTI["lokasi"], text, flags=re.I)
        return text

    if not seen_label:
        return result, []
    new_content = _map_content(content, replace)

    for (jenis, _key), label in seen_label.items():
        pengganti = PENGGANTI[jenis]
        issues.append({"page": None,
                       "message": f"Istilah '{label}' berasal dari contoh RKS lain dan diganti menjadi {pengganti}.",
                       "istilah": label, "pengganti": pengganti})
    return new_content, issues
