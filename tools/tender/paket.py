"""Baca "paket pengadaan" dari artifact RKS (kontrak data: docs/GELOMBANG3_SPEC.md bagian 1).

Artifact baru memuat objek ``paket`` di manifest. Artifact lama tidak: untuk itu dipakai fallback yang membaca
DOCX RKS dengan ekstraktor yang ada. Field yang tidak diketahui bernilai ``None`` dan tercatat di ``tidak_ditemukan``.
Modul ini hanya membaca; tidak mengubah artifact.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Dict, List, Optional

from .lingkup import docx_plain_text, extract_lingkup_text

CSMS_VALUES = {"Tinggi", "Sedang", "Rendah"}
GOLONGAN_VALUES = {"Kecil", "Menengah", "Besar"}
_CSMS_CATEGORY = {"HIGH": "Tinggi", "MIDDLE": "Sedang", "LOW": "Rendah"}

INFO_LABELS = {
    "judul": "Judul pengadaan",
    "kualifikasi_csms": "Kualifikasi CSMS",
    "golongan_usaha": "Golongan usaha",
}


def _clean(value: Any, allowed: Optional[set] = None) -> Optional[str]:
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    if allowed:
        match = next((a for a in allowed if a.lower() == text.lower()), None)
        return match
    return text


def _normalize_paket(raw: Dict[str, Any]) -> Dict[str, Any]:
    scope = raw.get("ruang_lingkup") if isinstance(raw.get("ruang_lingkup"), dict) else None
    teks = scope.get("teks") if scope else None
    jangka = raw.get("jangka_waktu_hari")
    try:
        jangka = int(jangka) if jangka not in (None, "") else None
    except (TypeError, ValueError):
        jangka = None
    return {
        "judul": _clean(raw.get("judul")),
        "kualifikasi_csms": _clean(raw.get("kualifikasi_csms"), CSMS_VALUES),
        "golongan_usaha": _clean(raw.get("golongan_usaha"), GOLONGAN_VALUES),
        "jenis_pengadaan": _clean(raw.get("jenis_pengadaan")),
        "jangka_waktu_hari": jangka,
        # Teks lingkup tidak di-strip/diubah: harus persis seperti di DOCX RKS.
        "ruang_lingkup": {
            "judul_bagian": (scope or {}).get("judul_bagian"),
            "subbab": (scope or {}).get("subbab") or [],
            "teks": teks if isinstance(teks, str) and teks.strip() else None,
            "sumber": "paket RKS",
        },
    }


def _fallback_from_docx(manifest: Dict[str, Any], docx_path: Optional[Path]) -> Dict[str, Any]:
    """Artifact lama: isi paket dari manifest dan DOCX RKS (pola teks; tidak pasti, ditandai)."""
    from .extractor import extract_rks_info

    info: Dict[str, Any] = {}
    text = ""
    if docx_path is not None:
        try:
            info = extract_rks_info(docx_path)
        except Exception:
            info = {}
        try:
            text = docx_plain_text(docx_path)
        except Exception:
            text = ""
    csms = _CSMS_CATEGORY.get((manifest.get("csms_assessment") or {}).get("category")) or info.get("resiko_csms")
    golongan = None
    m = re.search(r"Syarat\s+Golongan\s+Usaha\s*[:|]?\s*(Kecil|Menengah|Besar)\b", text, re.I)
    if m:
        golongan = m.group(1).capitalize()
    lingkup = extract_lingkup_text(text)
    judul = info.get("nama_pengadaan") or None
    return {
        "judul": _clean(judul),
        "kualifikasi_csms": _clean(csms, CSMS_VALUES),
        "golongan_usaha": golongan,
        "jenis_pengadaan": None,
        "jangka_waktu_hari": None,
        "ruang_lingkup": {"judul_bagian": "LINGKUP PEKERJAAN", "subbab": [], "teks": lingkup,
                          "sumber": "ekstraksi DOCX RKS (artifact tanpa paket)"},
    }


def load_paket(artifact_id: str, output_dir: Optional[Path] = None) -> Dict[str, Any]:
    """Kembalikan paket ternormalisasi + ``sumber`` ('paket'|'fallback') + ``tidak_ditemukan``.

    Melempar FileNotFoundError bila artifact tidak ada.
    """
    from tools.rks import service

    kwargs = {"output_dir": output_dir} if output_dir is not None else {}
    manifest = service.get_document(artifact_id, **kwargs)
    if manifest.get("status") == "gagal":
        raise FileNotFoundError("Artifact RKS gagal dibuat; tidak ada data paket.")
    raw = manifest.get("paket")
    if isinstance(raw, dict):
        paket = _normalize_paket(raw)
        sumber = "paket"
    else:
        try:
            docx_path = service.artifact_file(artifact_id, "docx", **kwargs)
        except (OSError, KeyError, ValueError):
            docx_path = None
        paket = _fallback_from_docx(manifest, docx_path)
        sumber = "fallback"
    missing: List[str] = [k for k in ("judul", "kualifikasi_csms", "golongan_usaha") if not paket.get(k)]
    if not paket["ruang_lingkup"]["teks"]:
        missing.append("ruang_lingkup")
    if paket.get("jangka_waktu_hari") is None:
        missing.append("jangka_waktu_hari")
    return {"artifact_id": artifact_id, "sumber": sumber, **paket, "tidak_ditemukan": missing}
