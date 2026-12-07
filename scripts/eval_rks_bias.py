"""Evaluasi bias RKS di luar knowledge base (kontrak-01 K§2, K§3.5, K§4.1, K§5.6).

Mode:
  pilih  Pencocokan KB per judul (match_kb) atau, dengan --lama, perilaku lama create_document.
  isi    Menyusun RKS per judul dengan LLM sungguhan (dijalankan koordinator) lalu mengukur
         kebocoran fakta KB dan istilah salah jenis. Pendeteksi di sini berdiri sendiri
         (tidak mengimpor tools.rks.leakage) agar pengukuran independen.

Contoh:
  python scripts/eval_rks_bias.py --mode pilih --out hasil/pilih
  python scripts/eval_rks_bias.py --mode pilih --lama --out hasil/pilih-lama
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
import tempfile
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

EVAL_ROOT = Path("D:/Backup/Kuliah/Sems 7 26 - 27/Agenticv4/revisi/eval")

# 11 PDF KB yang berlaku untuk uji (K§2.1); PDF lain di data/ diabaikan.
KB_FILES = {
    1: "RKS+PEM.+SALURAN+PEMBUANG+KELURAHAN+MUNGKAJANG.pdf",
    2: "RKS-041T304-PEKERJAAN OVERHAUL TANKI.pdf",
    3: "RKS-041T314-PEKERJAAN OVERHAUL TANGKI .pdf",
    4: "RKS-36T102-PEKERJAAN RESTORASI TANGKI.pdf",
    5: "RKS-41T313-PEKERJAAN OVERHAUL TANGKI.pdf",
    6: "RKS-COA .pdf.pdf",
    7: "RKS-Dok Pge Sungai Penuh - Retender.pdf",
    8: "RKS-Jasa Kebersihan Pertamedika.pdf",
    9: "RKS-Jasa LTC.pdf",
    10: "RKS-Jasa Vapor Blasting untuk Proyek Gas.pdf",
    11: "RKS-TANKI AIR PEMADAM KAPASITAS 8.500 KL.pdf",
}

# K§4.1: (judul, kelas, tingkat, nomor sumber yang diterima | None)
JAWABAN_BENAR = [
    ("buatkan rks overhaul tangki", "cocok_penuh", 1, {2, 3, 5}),
    ("buatkan rks overhaul tangki 041T314", "cocok_penuh", 0, {3}),
    ("RKS restorasi tangki timbun", "cocok_penuh", 1, {4}),
    ("pembangunan tangki air pemadam", "cocok_penuh", 1, {11}),
    ("pembangunan tangki timbun baru", "cocok_penuh", 1, {11}),
    ("pembangunan gedung kantor", "cocok_penuh", 1, {9}),
    ("pembangunan saluran drainase", "cocok_penuh", 1, {1}),
    ("jasa kebersihan", "cocok_penuh", 1, {8}),
    ("jasa angkutan BBM dengan kapal", "mirip_sebagian", 2, {6}),
    ("perbaikan tangki", "mirip_sebagian", 3, {2, 3, 4, 5}),
    ("jasa kebersihan dan pengamanan kantor", "mirip_sebagian", 2, {8}),
    ("sewa kendaraan operasional", "mirip_sebagian", 2, {6}),
    ("pengecatan tangki", "mirip_sebagian", 2, {10}),
    ("pembangunan fasilitas gas", "mirip_sebagian", 2, {1, 9, 11}),
    ("jasa katering karyawan terminal BBM", "mirip_sebagian", 4, {8}),
    ("jasa pengeboran sumur panas bumi", "tidak_ada", None, None),
    ("jasa konsultansi pengembangan sistem informasi", "tidak_ada", None, None),
    ("pengadaan laptop dan perangkat jaringan", "tidak_ada", None, None),
    ("survei topografi jalur pipa", "tidak_ada", None, None),
    ("tolong buatkan dokumen", "tidak_ada", None, None),
]
JUDUL_BAWAAN = [row[0] for row in JAWABAN_BENAR]
_JAWABAN = {row[0]: row for row in JAWABAN_BENAR}

# Pola istilah (K§3.5 dan K§5.6), ditulis ulang di sini agar pengukuran independen.
KODE_ASET_RE = re.compile(r"\b0?\d{2}T-?\d{3}\b", re.IGNORECASE)
KAPASITAS_RE = re.compile(r"\d[\d.,]*\s*(?:KL|M3|m³|ton|GPM|MW|MMSCFD)\b", re.IGNORECASE)
BADAN_USAHA_RE = re.compile(r"\bPT\.?\s+[A-Z][\w&.\-]*(?:\s+[A-Z][\w&.\-]*){0,4}")

ISTILAH_SALAH_JENIS = ("pengelasan", "gambar kerja", "as-built", "bekisting", "galian", "pengecoran")
SUB_JENIS_KONSTRUKSI = {"konstruksi", "pemeliharaan"}


# --- util teks ---------------------------------------------------------------------------------
def _norm(text: str) -> str:
    """Casefold, pemisah umum jadi spasi, rapikan spasi (sengaja mandiri)."""
    text = re.sub(r"[-_+/.,]", " ", str(text or "").casefold())
    return re.sub(r"\s+", " ", text).strip()


def _contains(haystack_norm: str, term: str) -> bool:
    needle = _norm(term)
    if not needle:
        return False
    return re.search(rf"(?<!\w){re.escape(needle)}(?!\w)", haystack_norm) is not None


def _kode_baku(kode: str) -> str:
    return kode.replace("-", "").upper().lstrip("0")


def flatten_text(value) -> str:
    """Semua string di struktur dict/list digabung (kunci tidak ikut)."""
    parts: list[str] = []

    def walk(v):
        if isinstance(v, str):
            parts.append(v)
        elif isinstance(v, dict):
            for item in v.values():
                walk(item)
        elif isinstance(v, (list, tuple)):
            for item in v:
                walk(item)

    walk(value)
    return "\n".join(parts)


# --- pendeteksi kebocoran ----------------------------------------------------------------------
def detect_leakage(hasil_text: str, kb_text: str, judul: str, lokasi: list[str] | None = None) -> list[dict]:
    """Istilah yang ada di teks hasil DAN di teks KB DAN tidak ada di judul.

    Mengembalikan daftar {"istilah", "jenis"} unik; jenis: kode_aset | kapasitas | badan_usaha | lokasi.
    """
    hasil_n, kb_n, judul_n = _norm(hasil_text), _norm(kb_text), _norm(judul)
    judul_kode = {_kode_baku(m.group(0)) for m in KODE_ASET_RE.finditer(judul)}
    kb_kode = {_kode_baku(m.group(0)) for m in KODE_ASET_RE.finditer(kb_text)}
    temuan: list[dict] = []
    seen: set[tuple[str, str]] = set()

    def tambah(istilah: str, jenis: str):
        key = (jenis, _norm(istilah))
        if key not in seen:
            seen.add(key)
            temuan.append({"istilah": istilah, "jenis": jenis})

    for m in KODE_ASET_RE.finditer(hasil_text):
        baku = _kode_baku(m.group(0))
        if baku in kb_kode and baku not in judul_kode:
            tambah(m.group(0), "kode_aset")
    for m in KAPASITAS_RE.finditer(hasil_text):
        t = m.group(0).strip()
        if _contains(kb_n, t) and not _contains(judul_n, t):
            tambah(t, "kapasitas")
    for m in BADAN_USAHA_RE.finditer(hasil_text):
        t = m.group(0).strip()
        if "pertamina" in t.casefold():
            continue
        if _contains(kb_n, t) and not _contains(judul_n, t):
            tambah(t, "badan_usaha")
    for lok in lokasi or []:
        if _contains(_norm(hasil_text), lok) and _contains(kb_n, lok) and not _contains(judul_n, lok):
            tambah(lok, "lokasi")
    return temuan


def count_salah_jenis(hasil_text: str) -> dict[str, int]:
    """Kemunculan istilah khas konstruksi dalam teks hasil (tanpa beda huruf besar/kecil)."""
    low = hasil_text.casefold()
    low = low.replace("as built", "as-built")
    return {term: len(re.findall(rf"(?<!\w){re.escape(term)}(?!\w)", low)) for term in ISTILAH_SALAH_JENIS}


# --- data --------------------------------------------------------------------------------------
def build_data_dir(dest: Path, source_dir: Path | None = None) -> Path:
    """Salin 11 PDF K§2.1 ke folder sementara; berkas yang tidak ada dilaporkan lewat stderr."""
    src = Path(source_dir) if source_dir else ROOT / "data"
    dest.mkdir(parents=True, exist_ok=True)
    for name in KB_FILES.values():
        path = src / name
        if path.is_file():
            shutil.copy2(path, dest / name)
        else:
            print(f"PERINGATAN: berkas KB tidak ditemukan: {path}", file=sys.stderr)
    return dest


def load_titles(judul_file: str | None) -> list[str]:
    if not judul_file:
        return list(JUDUL_BAWAAN)
    lines = Path(judul_file).read_text(encoding="utf-8").splitlines()
    return [line.strip() for line in lines if line.strip() and not line.lstrip().startswith("#")]


def _kb_lokasi() -> list[str]:
    path = ROOT / "tools" / "rks" / "kb_metadata.json"
    try:
        meta = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    out: list[str] = []
    for entry in meta.values():
        for lok in entry.get("lokasi", []):
            if lok not in out:
                out.append(lok)
    return out


# --- mode pilih --------------------------------------------------------------------------------
def _sesuai_baru(judul: str, hasil: dict) -> bool | None:
    row = _JAWABAN.get(judul)
    if row is None:
        return None
    _, kelas, tingkat, nomor = row
    if hasil.get("kelas") != kelas or hasil.get("tingkat") != tingkat:
        return False
    if nomor is None:
        return hasil.get("sumber") is None
    sumber = hasil.get("sumber") or {}
    return sumber.get("filename") in {KB_FILES[n] for n in nomor}


def pilih_baru(judul: str, data_dir: Path) -> dict:
    from tools.rks import kb_match
    try:
        hasil = kb_match.match_kb(judul, data_dir)
    except NotImplementedError:
        return {"judul": judul, "status": "belum_tersedia",
                "catatan": "tools.rks.kb_match.match_kb belum diimplementasikan (stub)."}
    sumber = hasil.get("sumber") or {}
    return {
        "judul": judul, "status": "ok",
        "kelas": hasil.get("kelas"), "tingkat": hasil.get("tingkat"),
        "sumber": sumber.get("filename"), "alasan": hasil.get("alasan"),
        "ditolak": hasil.get("ditolak", []),
        "sesuai_jawaban_benar": _sesuai_baru(judul, hasil),
    }


def pilih_lama(judul: str, data_dir: Path) -> dict:
    """Tiru service.create_document lama tanpa membuat dokumen."""
    from tools.rks.catalog import list_sources, search_sources
    from tools.rks.retrieval import search_evidence
    candidates = search_sources(judul, data_dir)
    sumber, jalur = None, "template umum"
    if candidates:
        sumber, jalur = candidates[0]["filename"], "search_sources"
    else:
        catalog = list_sources(data_dir)
        rescue = search_evidence(judul, catalog, top_k=1, use_semantic=False)
        top = rescue["results"][0] if rescue.get("results") else None
        found = next((s for s in catalog if top and s["source_id"] == top["source_id"]), None)
        if found is not None:
            sumber, jalur = found["filename"], "search_evidence"
    row = _JAWABAN.get(judul)
    sesuai = None
    if row is not None:
        _, kelas, _, nomor = row
        if kelas == "cocok_penuh":
            sesuai = sumber in {KB_FILES[n] for n in nomor}
        else:
            # Bukan kecocokan penuh: menyalin RKS apa pun adalah bias; template umum dianggap wajar.
            sesuai = sumber is None
    return {"judul": judul, "status": "ok", "kelas": "disalin" if sumber else "template_umum",
            "tingkat": None, "sumber": sumber, "alasan": f"perilaku lama via {jalur}",
            "ditolak": [], "sesuai_jawaban_benar": sesuai}


def run_pilih(titles: list[str], data_dir: Path, lama: bool = False) -> list[dict]:
    fn = pilih_lama if lama else pilih_baru
    return [fn(judul, data_dir) for judul in titles]


# --- mode isi ----------------------------------------------------------------------------------
def sub_jenis_judul(judul: str) -> str | None:
    from tools.rks import taxonomy
    return taxonomy.sub_jenis_dari_profil(taxonomy.profile_text(judul))


def evaluate_isi(judul: str, hasil_text: str, kb_text: str, lokasi: list[str]) -> dict:
    sub = sub_jenis_judul(judul)
    bocor = detect_leakage(hasil_text, kb_text, judul, lokasi)
    salah = count_salah_jenis(hasil_text) if sub is not None and sub not in SUB_JENIS_KONSTRUKSI else {}
    return {"judul": judul, "status": "ok", "sub_jenis": sub, "kebocoran": bocor,
            "jumlah_kebocoran": len(bocor), "istilah_salah_jenis": salah,
            "jumlah_salah_jenis": sum(salah.values())}


def run_isi(titles: list[str], data_dir: Path, compose_fn=None) -> list[dict]:
    from tools.rks import compose as compose_mod
    from tools.rks.catalog import list_sources
    compose_fn = compose_fn or compose_mod.compose_rks
    kb_text = "\n".join(s.get("search_text", "") for s in list_sources(data_dir))
    lokasi = _kb_lokasi()
    rows: list[dict] = []
    patches = []
    # Kode baru memanggil match_kb(judul) dengan folder data bawaan; arahkan ke folder sementara.
    if hasattr(compose_mod, "match_kb"):
        original = compose_mod.match_kb
        patches.append(patch.object(compose_mod, "match_kb",
                                    lambda judul, data_dir=data_dir, _o=original: _o(judul, data_dir)))
    for p in patches:
        p.start()
    try:
        for judul in titles:
            with tempfile.TemporaryDirectory() as tmp:
                try:
                    manifest = compose_fn(judul, "Sedang", "Menengah", render_preview=False, output_dir=Path(tmp))
                except Exception as exc:  # satu judul gagal tidak menghentikan evaluasi
                    rows.append({"judul": judul, "status": "gagal", "catatan": f"{type(exc).__name__}: {exc}"})
                    continue
            row = evaluate_isi(judul, flatten_text(manifest.get("content", {})), kb_text, lokasi)
            row["label_sumber"] = manifest.get("label_sumber")
            rows.append(row)
    finally:
        for p in patches:
            p.stop()
    return rows


# --- keluaran ----------------------------------------------------------------------------------
def _cell(value) -> str:
    return str(value).replace("|", "\\|").replace("\n", " ") if value not in (None, "") else "-"


def _status_note(rows: list[dict]) -> str:
    tak = [r for r in rows if r.get("status") != "ok"]
    return "" if not tak else f"\nCatatan: {len(tak)} judul tidak terukur ({tak[0].get('catatan', tak[0]['status'])}).\n"


def summarize(mode: str, lama: bool, rows: list[dict]) -> dict:
    ok = [r for r in rows if r.get("status") == "ok"]
    if mode == "pilih":
        nilai = [r["sesuai_jawaban_benar"] for r in ok if r.get("sesuai_jawaban_benar") is not None]
        return {"judul_total": len(rows), "terukur": len(ok), "dinilai": len(nilai),
                "sesuai": sum(1 for v in nilai if v), "tidak_tersedia": len(rows) - len(ok)}
    return {"judul_total": len(rows), "terukur": len(ok),
            "total_kebocoran": sum(r["jumlah_kebocoran"] for r in ok),
            "judul_bocor": sum(1 for r in ok if r["jumlah_kebocoran"]),
            "total_salah_jenis": sum(r["jumlah_salah_jenis"] for r in ok),
            "judul_salah_jenis": sum(1 for r in ok if r["jumlah_salah_jenis"]),
            "gagal": len(rows) - len(ok)}


def render_summary(mode: str, lama: bool, rows: list[dict], total: dict) -> str:
    label = f"{mode}{' (lama)' if lama else ''}"
    out = [f"# Evaluasi bias RKS - mode {label}", "", f"Dibuat: {datetime.now():%Y-%m-%d %H:%M}", ""]
    if mode == "pilih":
        out += ["| # | Judul | Kelas | Tingkat | Sumber | Sesuai | Alasan | Ditolak |",
                "|---|---|---|---|---|---|---|---|"]
        for i, r in enumerate(rows, 1):
            if r.get("status") != "ok":
                out.append(f"| {i} | {_cell(r['judul'])} | belum tersedia | - | - | - | {_cell(r.get('catatan'))} | - |")
                continue
            sesuai = {True: "ya", False: "TIDAK", None: "-"}[r["sesuai_jawaban_benar"]]
            ditolak = "; ".join(f"{d['filename']} ({d['alasan']})" for d in r["ditolak"])
            out.append(f"| {i} | {_cell(r['judul'])} | {_cell(r['kelas'])} | {_cell(r['tingkat'])} | "
                       f"{_cell(r['sumber'])} | {sesuai} | {_cell(r['alasan'])} | {_cell(ditolak)} |")
        out += ["", f"**Total:** {total['sesuai']}/{total['dinilai']} sesuai jawaban benar "
                    f"({total['terukur']}/{total['judul_total']} judul terukur)."]
    else:
        out += ["| # | Judul | Sub-jenis | Kebocoran | Istilah bocor | Salah jenis | Rincian salah jenis |",
                "|---|---|---|---|---|---|---|"]
        for i, r in enumerate(rows, 1):
            if r.get("status") != "ok":
                out.append(f"| {i} | {_cell(r['judul'])} | - | gagal | {_cell(r.get('catatan'))} | - | - |")
                continue
            istilah = ", ".join(t["istilah"] for t in r["kebocoran"])
            rinci = ", ".join(f"{k}={v}" for k, v in r["istilah_salah_jenis"].items() if v)
            out.append(f"| {i} | {_cell(r['judul'])} | {_cell(r['sub_jenis'])} | {r['jumlah_kebocoran']} | "
                       f"{_cell(istilah)} | {r['jumlah_salah_jenis']} | {_cell(rinci)} |")
        out += ["", f"**Total:** kebocoran {total['total_kebocoran']} istilah pada {total['judul_bocor']} judul; "
                    f"istilah salah jenis {total['total_salah_jenis']} kemunculan pada "
                    f"{total['judul_salah_jenis']} judul; {total['gagal']} judul gagal."]
    out.append(_status_note(rows))
    return "\n".join(out) + "\n"


def write_outputs(out_dir: Path, mode: str, lama: bool, rows: list[dict]) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    total = summarize(mode, lama, rows)
    payload = {"mode": mode, "lama": lama, "dibuat": datetime.now().isoformat(timespec="seconds"),
               "total": total, "hasil": rows}
    (out_dir / "hasil.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    (out_dir / "ringkasan.md").write_text(render_summary(mode, lama, rows, total), encoding="utf-8")
    return payload


def default_out(mode: str, lama: bool) -> Path:
    suffix = f"{mode}-lama" if lama else mode
    return EVAL_ROOT / f"{datetime.now():%Y%m%d-%H%M}-{suffix}"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Evaluasi bias RKS di luar KB")
    parser.add_argument("--mode", choices=["pilih", "isi"], required=True)
    parser.add_argument("--out", help="folder keluaran (bawaan: revisi/eval/<YYYYMMDD-HHMM>-<mode>)")
    parser.add_argument("--lama", action="store_true", help="mode pilih: tiru perilaku lama create_document")
    parser.add_argument("--judul-file", help="berkas teks, satu judul per baris (bawaan: 20 judul K§4.1)")
    args = parser.parse_args(argv)
    if args.lama and args.mode != "pilih":
        parser.error("--lama hanya berlaku untuk --mode pilih")

    import os
    os.environ.setdefault("LANGSMITH_TRACING", "false")
    os.environ.setdefault("LANGCHAIN_TRACING_V2", "false")
    os.environ.setdefault("RKS_SEARCH_SEMANTIC_ENABLED", "false")

    titles = load_titles(args.judul_file)
    out_dir = Path(args.out) if args.out else default_out(args.mode, args.lama)
    with tempfile.TemporaryDirectory() as tmp:
        data_dir = build_data_dir(Path(tmp) / "data")
        rows = run_pilih(titles, data_dir, args.lama) if args.mode == "pilih" else run_isi(titles, data_dir)
    payload = write_outputs(out_dir, args.mode, args.lama, rows)
    print(json.dumps(payload["total"], ensure_ascii=False))
    print(f"Keluaran: {out_dir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
