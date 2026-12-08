"""Evaluasi akurasi ekstraksi Tender dan Amandemen terhadap kunci jawaban (kontrak-02 §2, §5.7, §12).

Contoh:
    set PERTAMINA_SAMPLE_DIR=D:/.../Agenticv4
    python scripts/eval_ekstraksi.py --kasus semua
    python scripts/eval_ekstraksi.py --kasus tender-banjarmasin --llm --out D:/hasil-eval

Dokumen klien dan kunci berada di luar repo (PERTAMINA_SAMPLE_DIR). Keluaran (hasil.json dan ringkasan.md)
hanya memuat nilai yang disamarkan; jangan menyalinnya ke repo.
Kode keluar: 0 selesai, 2 data uji (PERTAMINA_SAMPLE_DIR atau kunci) tidak ada.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from contextlib import ExitStack
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.extract import skor  # noqa: E402

KASUS_SEMUA = ("tender-banjarmasin", "amandemen-palangkaraya", "amandemen-ikn-ii")
# Target kontrak §12: (persen ada_sumber tanpa LLM, dengan LLM), batas waktu proses detik (tanpa LLM).
TARGET = {
    "tender-banjarmasin": {"tanpa_llm": 80.0, "llm": 85.0, "detik": 120},
    "amandemen-palangkaraya": {"tanpa_llm": 85.0, "llm": 85.0, "detik": 30},
    "amandemen-ikn-ii": {"tanpa_llm": 85.0, "llm": 85.0, "detik": 30},
}
KODE_DATA_TIDAK_ADA = 2


# ---------------------------------------------------------------------------
# Menjalankan ekstraktor
# ---------------------------------------------------------------------------

def jalankan_tender(masukan: dict, pakai_llm: bool) -> dict:
    from api.main import _extract_context_sync
    return _extract_context_sync(dp3_tuples=masukan["dp3_tuples"], use_llm=pakai_llm)


def jalankan_amandemen(masukan: dict, pakai_llm: bool) -> dict:
    from tools.amendment.autofill import autofill_amandemen
    return autofill_amandemen(None, masukan["kontrak_file"], masukan["dasar_files"], pakai_llm=pakai_llm)


PELARI = {"tender-banjarmasin": "jalankan_tender", "amandemen-palangkaraya": "jalankan_amandemen",
         "amandemen-ikn-ii": "jalankan_amandemen"}


def _berkas_masukan(kasus: str, masukan: dict) -> List[tuple]:
    if kasus == "tender-banjarmasin":
        return list(masukan.get("dp3_tuples") or [])
    return [masukan["kontrak_file"], *masukan.get("dasar_files", [])]


def _specs(kasus: str) -> Dict[str, Any]:
    try:
        if kasus == "tender-banjarmasin":
            from tools.tender.autofill import TENDER_SPECS as specs
        else:
            from tools.amendment.autofill import AMANDEMEN_SPECS as specs
    except ImportError:
        return {}
    return {s.key: s for s in specs}


def _kunci_pejabat(key: str) -> bool:
    return key.startswith("pejabat_") or "_rep_" in key or key == "pengawas_pekerjaan"


# ---------------------------------------------------------------------------
# Verifikasi ulang kutipan LLM
# ---------------------------------------------------------------------------

def verifikasi_llm(kasus: str, masukan: dict, fields: Dict[str, dict]) -> List[str]:
    """Key field metode 'llm' yang kutipannya gagal diverifikasi ulang (§4.2)."""
    llm_keys = [k for k, v in fields.items() if v and v.get("metode") == "llm"]
    if not llm_keys:
        return []
    from tools.extract import pages, verify
    dokumen: List[dict] = []
    for nama, raw in _berkas_masukan(kasus, masukan):
        try:
            dokumen.append(pages.read_pages(nama, raw))
        except Exception:  # berkas tak terbaca = tidak bisa memverifikasi
            continue
    specs = _specs(kasus)
    gagal = []
    for key in llm_keys:
        sumber = fields[key].get("source") or {}
        kutipan = sumber.get("kutipan") or ""
        try:
            ditemukan = verify.cari_kutipan(kutipan, dokumen, sumber.get("filename") or "", sumber.get("halaman"))
            ok = ditemukan is not None
            if ok and key in specs:
                ok = bool(verify.nilai_didukung(specs[key], fields[key].get("value"), kutipan))
        except Exception:
            ok = False
        if not ok:
            gagal.append(key)
    return gagal


# ---------------------------------------------------------------------------
# Evaluasi satu kasus
# ---------------------------------------------------------------------------

def evaluasi_kasus(kasus: str, pakai_llm: bool, masukan: dict, kunci: dict) -> dict:
    pelari = globals()[PELARI[kasus]]
    with ExitStack() as stack:
        if not pakai_llm:
            stack.enter_context(mock.patch("tools.extract.llm.complete_json", return_value=None))
            stack.enter_context(mock.patch("tools.tender.extractor._summarize_dp3", return_value=("", "heuristik")))
        mulai = time.perf_counter()
        hasil = pelari(masukan, pakai_llm)
        detik = round(time.perf_counter() - mulai, 2)
    fields = hasil.get("field_status") or {}
    s = skor.skor_akurasi(fields, kunci)
    llm_keys = sorted(k for k, v in fields.items() if v and v.get("metode") == "llm")
    kutipan_gagal = verifikasi_llm(kasus, masukan, fields)
    pejabat_llm = sorted(k for k in llm_keys if _kunci_pejabat(k))
    detail = {}
    for key, d in s["detail"].items():
        detail[key] = {"status": d["status"], "metode": d["metode"], "benar": d["benar"],
                       "harap": skor.samarkan(key, d["harap"]), "dapat": skor.samarkan(key, d["dapat"])}
    return {
        "kasus": kasus, "llm": pakai_llm, "detik": detik,
        "ada_sumber": s["ada_sumber"], "tanpa_sumber": s["tanpa_sumber"],
        "belum_pasti": s["belum_pasti"], "salah": s["salah"], "detail": detail,
        "llm_field": llm_keys,
        "llm_kutipan_gagal": len(kutipan_gagal), "llm_kutipan_gagal_key": kutipan_gagal,
        "llm_pejabat": len(pejabat_llm), "llm_pejabat_key": pejabat_llm,
    }


# ---------------------------------------------------------------------------
# Laporan
# ---------------------------------------------------------------------------

def _sel(teks: Any) -> str:
    return str(teks).replace("|", "/").replace("\n", " ")


def _ringkasan_kasus(h: dict) -> List[str]:
    target = TARGET[h["kasus"]]
    batas = target["llm"] if h["llm"] else target["tanpa_llm"]
    a, t = h["ada_sumber"], h["tanpa_sumber"]
    lulus_a = a["persen"] >= batas
    lulus_t = t["persen"] == 100.0
    baris = [f"## {h['kasus']} ({'dengan LLM' if h['llm'] else 'tanpa LLM'})", "",
             f"- Ada sumber: {a['benar']}/{a['total']} = {a['persen']}% (target >= {batas}%): "
             f"{'LULUS' if lulus_a else 'BELUM'}",
             f"- Tanpa sumber: {t['benar']}/{t['total']} = {t['persen']}% (target 100%): "
             f"{'LULUS' if lulus_t else 'BELUM'}"]
    if not h["llm"]:
        baris.append(f"- Waktu proses: {h['detik']} detik (batas {target['detik']}): "
                     f"{'LULUS' if h['detik'] <= target['detik'] else 'BELUM'}")
    else:
        baris.append(f"- Waktu proses: {h['detik']} detik")
        baris.append(f"- llm_kutipan_gagal: {h['llm_kutipan_gagal']} (target 0)")
        baris.append(f"- llm_pejabat: {h['llm_pejabat']} (target 0)")
    baris.append(f"- Field salah: {', '.join(h['salah']) or '-'}")
    baris += ["", "| Field | Status | Metode | Benar | Harapan | Hasil |", "|---|---|---|---|---|---|"]
    for key, d in h["detail"].items():
        benar = "ya" if d["benar"] else "TIDAK"
        if key in h["belum_pasti"]:
            benar += " (belum pasti)"
        baris.append(f"| {_sel(key)} | {_sel(d['status'])} | {_sel(d['metode'] or '-')} | {benar} | "
                     f"{_sel(d['harap'])} | {_sel(d['dapat'])} |")
    return baris + [""]


def tulis_laporan(out: Path, hasil: List[dict], pakai_llm: bool) -> None:
    out.mkdir(parents=True, exist_ok=True)
    payload = {"dibuat": datetime.now().isoformat(timespec="seconds"), "llm": pakai_llm,
               "target": TARGET, "kasus": {h["kasus"]: h for h in hasil}}
    (out / "hasil.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    baris = ["# Evaluasi ekstraksi", "", f"Mode: {'dengan LLM' if pakai_llm else 'tanpa LLM'}. "
             "Nilai uang dan nama orang disamarkan.", ""]
    for h in hasil:
        baris += _ringkasan_kasus(h)
    (out / "ringkasan.md").write_text("\n".join(baris), encoding="utf-8")


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def _out_bawaan(pakai_llm: bool) -> Path:
    root = skor.sample_dir() or Path(".")
    stempel = datetime.now().strftime("%Y%m%d-%H%M")
    return root / "revisi" / "eval" / f"{stempel}-ekstraksi{'-llm' if pakai_llm else ''}"


IMAGE_DOCKER = "pertaminacbafcd6c4f.azurecr.io/pertamina-backend:latest"


def _jalankan_di_docker(args: argparse.Namespace) -> int:
    """Jalankan skrip ini di image lokal: tanpa jaringan, repo dan sampel read-only, hanya folder keluaran yang rw."""
    root = skor.sample_dir()
    if root is None:
        print(f"Galat: {skor.ENV_SAMPLE_DIR} belum diatur atau bukan folder.", file=sys.stderr)
        return KODE_DATA_TIDAK_ADA
    out = Path(args.out) if args.out else root / "revisi" / "eval" / f"{datetime.now():%Y%m%d}-ekstraksi-docker"
    out.mkdir(parents=True, exist_ok=True)
    perintah = ["docker", "run", "--rm", "--network", "none",
                "-e", "PYTHONDONTWRITEBYTECODE=1", "-e", "PYTHONPATH=/repo", "-e", f"{skor.ENV_SAMPLE_DIR}=/sample",
                "-v", f"{ROOT}:/repo:ro", "-v", f"{root}:/sample:ro", "-v", f"{out.resolve()}:/out:rw",
                "-w", "/repo", IMAGE_DOCKER, "python", "scripts/eval_ekstraksi.py", "--kasus", args.kasus,
                "--out", "/out"]
    env = {**os.environ, "MSYS_NO_PATHCONV": "1"}
    print(f"Menjalankan di Docker (tanpa jaringan); keluaran: {out}", flush=True)
    return subprocess.call(perintah, env=env)


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Evaluasi akurasi ekstraksi Tender/Amandemen.")
    ap.add_argument("--kasus", choices=[*KASUS_SEMUA, "semua"], default="semua")
    ap.add_argument("--llm", action="store_true", help="pakai LLM sungguhan (bawaan: tanpa LLM)")
    ap.add_argument("--out", help="folder keluaran (bawaan: $PERTAMINA_SAMPLE_DIR/revisi/eval/<waktu>-ekstraksi[-llm])")
    ap.add_argument("--docker", action="store_true",
                    help="jalankan di image lokal --network none (OCR tersedia; tidak bisa dengan --llm)")
    args = ap.parse_args(argv)
    if args.docker:
        if args.llm:
            ap.error("--docker tanpa jaringan: tidak bisa dipakai bersama --llm")
        return _jalankan_di_docker(args)

    if skor.sample_dir() is None:
        print(f"Galat: {skor.ENV_SAMPLE_DIR} belum diatur atau bukan folder. Atur ke folder Agenticv4 "
              "(berisi contoh-dokumen/, sample_klien/, kunci/).", file=sys.stderr)
        return KODE_DATA_TIDAK_ADA
    daftar = list(KASUS_SEMUA) if args.kasus == "semua" else [args.kasus]
    bahan = {}
    for kasus in daftar:
        kunci, masukan = skor.muat_kunci(kasus), skor.muat_masukan(kasus)
        if kunci is None or masukan is None:
            print(f"Galat: kunci/{kasus}.json atau berkas masukan kasus {kasus} tidak ditemukan di "
                  f"{skor.ENV_SAMPLE_DIR}.", file=sys.stderr)
            return KODE_DATA_TIDAK_ADA
        bahan[kasus] = (masukan, kunci)

    hasil = []
    for kasus in daftar:
        print(f"Menjalankan {kasus} ({'LLM' if args.llm else 'tanpa LLM'}) ...", flush=True)
        masukan, kunci = bahan[kasus]
        hasil.append(evaluasi_kasus(kasus, args.llm, masukan, kunci))
    out = Path(args.out) if args.out else _out_bawaan(args.llm)
    tulis_laporan(out, hasil, args.llm)
    for h in hasil:
        print(f"{h['kasus']}: ada_sumber {h['ada_sumber']['persen']}%, tanpa_sumber {h['tanpa_sumber']['persen']}%, "
              f"{h['detik']} detik")
    print(f"Keluaran: {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
