"""Klasifikasi peran berkas DP3 dan ekstraksi field kunci Dokumen Tender dari paket DP3.

Aturan ekstraksi berbasis label/kata kunci (bukan koordinat sel). Setiap nilai membawa sumbernya
(nama berkas + lokasi + metode) sehingga UI dapat menandai asal data dan field yang tidak ditemukan.
"""
from __future__ import annotations

import io
import re
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

ROLES = ("rks", "oe", "boq", "risk", "nr", "form", "other")
ROLE_PRIORITY = {"rks": 0, "nr": 1, "oe": 2, "boq": 3, "risk": 4, "form": 5, "other": 6}

FIELD_LABELS = {
    "nama_pengadaan": "Nama Pengadaan",
    "resiko_csms": "Risiko CSMS",
    "prime_cost": "HPS Prime Cost",
    "total_dengan_kr": "Total HPS dengan K&R",
    "tkdn_minimal": "TKDN Minimal",
    "metode_pemenuhan": "Metode Pemenuhan",
    "jenis_kontrak": "Jenis Kontrak",
    "golongan_usaha": "Golongan Usaha",
    "jangka_waktu_hari": "Jangka Waktu Pelaksanaan (hari kalender)",
}
NOT_FOUND = "tidak ditemukan"


# ---------------------------------------------------------------------------
# Klasifikasi peran
# ---------------------------------------------------------------------------

def classify_role(filename: str, text: str = "") -> str:
    """Tentukan peran berkas: rks / oe / boq / risk / nr / form / other (nama dulu, lalu isi)."""
    name = Path(filename).stem.lower()
    name = re.sub(r"[_\-]+", " ", name)
    if re.search(r"\b(absensi|daftar hadir)\b", name):
        return "other"
    if re.search(r"risk\s*(register|assessment)|penilaian\s+(resiko|risiko)", name):
        return "risk"
    if re.search(r"\bnr\s+pratender\b|notulen", name):
        return "nr"
    if re.search(r"\bform\s*[a-c]\d", name):
        return "form"
    if re.search(r"\bboq\b|bill\s+of\s+quantit|\brab\b", name):
        return "boq"
    if re.search(r"\boe\b|owner\s+estimate|\bhps\b", name):
        return "oe"
    if re.search(r"\brks\b|rencana\s+kerja\s+dan\s+syarat|\btor\b", name):
        return "rks"
    head = re.sub(r"\s+", " ", text[:3000]).upper()
    if "NOTULEN RAPAT PRA" in head:
        return "nr"
    if "OWNER ESTIMATE" in head:
        return "oe"
    if "BILL OF QUANTITY" in head:
        return "boq"
    if "RENCANA KERJA DAN SYARAT" in head:
        return "rks"
    if re.search(r"RISK (REGISTER|ASSESSMENT)|PENILAIAN RESIKO PEKERJAAN", head):
        return "risk"
    return "other"


def _is_signed(filename: str) -> bool:
    return "fully signed" in filename.lower()


def sort_documents(docs: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Urutan deterministik: peran, lalu berkas bertanda tangan, lalu nama."""
    return sorted(docs, key=lambda d: (ROLE_PRIORITY.get(d.get("role", "other"), 9),
                                       not _is_signed(d["filename"]), d["filename"].lower()))


# ---------------------------------------------------------------------------
# Util angka dan teks
# ---------------------------------------------------------------------------

def parse_money(value: Any) -> Optional[float]:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value) if value >= 0 else None
    raw_value = str(value).strip()
    if "%" in raw_value or not re.search(r"\d", raw_value):
        return None
    cleaned = re.sub(r"[^\d,.-]", "", raw_value)
    if not cleaned or cleaned.startswith("-"):
        return None
    decimal = None
    if "," in cleaned and "." in cleaned:
        decimal = "," if cleaned.rfind(",") > cleaned.rfind(".") else "."
    elif "," in cleaned and len(cleaned.rsplit(",", 1)[-1]) in (1, 2):
        decimal = ","
    elif "." in cleaned and len(cleaned.rsplit(".", 1)[-1]) in (1, 2):
        decimal = "."
    normalized = cleaned.replace(",", "").replace(".", "") if decimal is None else (
        cleaned.replace(".", "").replace(",", ".") if decimal == "," else cleaned.replace(",", ""))
    try:
        return float(normalized)
    except ValueError:
        return None


def _flat(text: str) -> str:
    return re.sub(r"\s+", " ", text.replace("\xa0", " ")).strip()


def _labeled(flat: str, label: str, stop: str = "", maxlen: int = 250) -> Optional[str]:
    """Nilai setelah `label :` hingga butir bernomor berikutnya (mis. ' 2. Kondisi') atau pola `stop`."""
    pattern = (rf"(?:{label})\s*:\s*(.+?)(?=\s\d{{1,2}}\.\s+[A-Z]{('|' + stop) if stop else ''}|$)")
    match = re.search(pattern, flat, re.I)
    if not match:
        return None
    value = match.group(1).strip(" :;-“”\"")
    if not value or len(value) > maxlen:
        return None
    return value


def _clean_title(title: str) -> str:
    title = re.sub(r"\s+", " ", title).strip(" <>“”\"'")
    title = re.sub(r"^Pengadaan\s+(?:Gabungan\s+)?(?:Barang\s*(?:&|dan)\s*Jasa|Barang|Jasa)\s+", "", title, flags=re.I)
    return re.sub(r"\s+", " ", title).strip()


CSMS_MAP = {"HIGH": "Tinggi", "TINGGI": "Tinggi", "MIDDLE": "Sedang", "MEDIUM": "Sedang",
            "MENENGAH": "Sedang", "SEDANG": "Sedang", "LOW": "Rendah", "RENDAH": "Rendah"}
CSMS_WORDS = "HIGH|MIDDLE|MEDIUM|MENENGAH|LOW|TINGGI|SEDANG|RENDAH"


# ---------------------------------------------------------------------------
# Ekstraksi HPS dari OE / BoQ (baris tabel)
# ---------------------------------------------------------------------------

_PRIME_LABEL = re.compile(
    r"^(?:total\s+)?sub\s*(?:jumlah|total)\s*\*?$|^(?:komponen\s+|total\s+nilai\s+)?prime\s*cost\s*\*?$", re.I)
_PRIME_PARTIAL = re.compile(r"^total\s+sub\s*(?:jumlah|total)\s+[ivx]+\s*[-–]\s*[ivx]+\s*$", re.I)
_ROUND_LABEL = re.compile(r"^(?:total\s+)?pembulatan\b", re.I)
_TOTAL_KR_LABEL = re.compile(
    r"^total\s*\+\s*(?:keuntungan|k\s*&\s*r)|^total\s+(?:dengan|termasuk|setelah)\b.*(?:k\s*&\s*r|keuntungan)", re.I)
_KR_LABEL = re.compile(r"^(?:keuntungan\s*(?:&|dan)\s*(?:resiko|risiko)|k\s*&\s*r)\b", re.I)


def _row_parts(cells: List[Any]) -> Tuple[str, List[float], Optional[float], bool]:
    """(label, jumlah-uang, persentase, ada-sel-error) dari satu baris."""
    texts: List[str] = []
    amounts: List[float] = []
    rate: Optional[float] = None
    has_error = False
    expanded: List[Any] = []
    for cell in cells:
        if isinstance(cell, str) and " " in cell.strip():
            tokens = cell.split()
            if all(re.fullmatch(r"(?:rp\.?)|[\d][\d.,]*%?", t, re.I) for t in tokens):
                expanded.extend(t for t in tokens if t.lower().rstrip(".") != "rp")
                continue
        expanded.append(cell)
    for cell in expanded:
        if cell is None or (isinstance(cell, str) and not cell.strip()):
            continue
        if isinstance(cell, str):
            stripped = cell.strip()
            if stripped.startswith("#") and stripped.endswith(("!", "?", "A")):
                has_error = True
                continue
            if stripped.endswith("%"):
                number = parse_money(stripped.rstrip("%"))
                if number is not None and 0 < number <= 100:
                    rate = number / 100
                continue
            if re.fullmatch(r"(?:rp\.?\s*)?[\d][\d.,]*", stripped, re.I):
                value = parse_money(stripped)
                if value is not None:
                    amounts.append(value)
                continue
            texts.append(stripped)
        elif isinstance(cell, (int, float)) and not isinstance(cell, bool):
            if 0 < cell < 1 and rate is None:
                rate = float(cell)
            elif cell >= 1:
                amounts.append(float(cell))
    label = re.sub(r"\s+", " ", " ".join(texts)).strip(" :")
    return label, amounts, rate, has_error


def scan_hps_tables(tables: List[Tuple[str, List[List[Any]]]], filename: str) -> Dict[str, Any]:
    """Cari Prime Cost / K&R / Total / Pembulatan berdasarkan label pada tabel (xlsx/csv/pdf)."""
    found: Dict[str, Any] = {}
    errors: List[str] = []
    rekap = [t for t in tables if re.search(r"rekap|summary|ringkasan", t[0], re.I)]
    # Tanpa sheet rekap, batasi ke beberapa tabel pertama agar subtotal per bagian tidak terbaca sebagai total.
    ordered = rekap or list(tables)[:3]
    for location, rows in ordered:
        for number, row in enumerate(rows, 1):
            label, amounts, rate, has_error = _row_parts(list(row))
            if not label:
                continue
            where = f"{location}, baris {number}"

            def put(key: str, value: float, **extra):
                if key not in found:
                    found[key] = {"value": round(value, 2), "filename": filename, "location": where,
                                  "label": label, **extra}

            if _ROUND_LABEL.search(label):
                if amounts:
                    put("pembulatan", amounts[-1])
                elif has_error:
                    errors.append(f"{where}: nilai pembulatan berupa error rumus di berkas sumber")
            elif _TOTAL_KR_LABEL.search(label):
                if amounts:
                    put("total_kr", amounts[-1])
                elif has_error:
                    errors.append(f"{where}: total + K&R berupa error rumus di berkas sumber")
            elif _KR_LABEL.search(label):
                if rate is not None and "kr_rate" not in found:
                    found["kr_rate"] = {"value": rate, "filename": filename, "location": where, "label": label}
            elif _PRIME_PARTIAL.search(label) and amounts:
                total = amounts[-1] if len(amounts) >= 3 and abs(amounts[-1] - sum(amounts[:-1])) < 1 \
                    else sum(amounts)
                put("prime_partial", total)
            elif _PRIME_LABEL.search(label):
                if amounts:
                    put("prime", amounts[-1])
                elif has_error:
                    errors.append(f"{where}: total sub jumlah berupa error rumus di berkas sumber")
    return {"found": found, "errors": errors}


def extract_oe_info(file_input, filename: str = "") -> Dict[str, Any]:
    """Baca nilai HPS dari berkas OE/BoQ (xlsx/xls/csv/pdf).

    Hasil: prime_cost, total_dengan_kr, kr_rate, total_dengan_kr_tidak_dibulatkan, sources, issues.
    Nilai eksplisit di berkas diutamakan; bila total tidak ada (mis. sel rumus rusak) nilai
    dihitung dari subtotal (prime) dan persentase K&R dan diberi tanda `computed`.
    """
    from .doc_text import read_document
    if isinstance(file_input, (str, Path)):
        path = Path(file_input)
        filename = filename or path.name
        raw = path.read_bytes()
    else:
        raw = file_input.getvalue() if isinstance(file_input, io.BytesIO) else file_input
    doc = read_document(filename, raw)
    return hps_from_tables(doc.get("tables", []), filename, doc.get("skip_reason"))


def hps_from_tables(tables, filename: str, skip_reason: Optional[str] = None) -> Dict[str, Any]:
    result: Dict[str, Any] = {"prime_cost": None, "total_dengan_kr": None, "kr_rate": None,
                              "total_dengan_kr_tidak_dibulatkan": None, "sources": {}, "issues": []}
    if skip_reason:
        result["issues"].append(f"{filename}: {skip_reason}")
        return result
    scan = scan_hps_tables(tables, filename)
    found = scan["found"]
    result["issues"].extend(scan["errors"])

    def source(key, method="eksplisit"):
        entry = found[key]
        return {"filename": entry["filename"], "location": entry["location"],
                "label": entry["label"], "value": entry["value"], "method": method}

    prime = found.get("prime")
    prime_method = "eksplisit"
    if not prime and found.get("prime_partial"):
        prime = found["prime_partial"]
        prime_method = "dihitung (total material + jasa pada baris subtotal)"
    if prime:
        result["prime_cost"] = prime["value"]
        key = "prime" if found.get("prime") else "prime_partial"
        result["sources"]["prime_cost"] = source(key, prime_method)
    rate = found.get("kr_rate")
    if rate:
        result["kr_rate"] = rate["value"]
    total_kr = found.get("total_kr")
    if total_kr:
        result["total_dengan_kr_tidak_dibulatkan"] = total_kr["value"]
    rounded = found.get("pembulatan")
    if rounded:
        result["total_dengan_kr"] = rounded["value"]
        result["sources"]["total_dengan_kr"] = source("pembulatan")
    elif total_kr:
        result["total_dengan_kr"] = total_kr["value"]
        result["sources"]["total_dengan_kr"] = source("total_kr")
    elif result["prime_cost"] is not None and result["kr_rate"]:
        computed = round(result["prime_cost"] * (1 + result["kr_rate"]), 2)
        result["total_dengan_kr"] = computed
        result["total_dengan_kr_tidak_dibulatkan"] = computed
        result["sources"]["total_dengan_kr"] = {
            "filename": filename, "location": found["kr_rate"]["location"],
            "label": "Prime Cost x (1 + persentase K&R)", "value": computed,
            "method": f"dihitung (prime cost x {1 + result['kr_rate']:.2f}); nilai di berkas rusak/kosong, belum dibulatkan"}
    # Sanity: total termasuk K&R tidak boleh lebih kecil dari prime cost.
    if (result["prime_cost"] is not None and result["total_dengan_kr"] is not None
            and result["total_dengan_kr"] < result["prime_cost"]):
        result["issues"].append(f"{filename}: total K&R lebih kecil dari Prime Cost; diabaikan.")
        result["total_dengan_kr"] = None
        result["sources"].pop("total_dengan_kr", None)
    return result


# ---------------------------------------------------------------------------
# Ekstraksi field teks
# ---------------------------------------------------------------------------

def _src(doc, location: str, method: str, label: str = "") -> Dict[str, Any]:
    entry = {"filename": doc["filename"], "location": location, "method": method}
    if label:
        entry["label"] = label
    return entry


def _title_from_tables(doc) -> Optional[str]:
    """Judul pekerjaan pada kop OE/BoQ: teks panjang pertama di baris-baris awal setelah judul dokumen."""
    skip = re.compile(r"owner\s+estimate|bill\s+of\s+quantity|pt\s+pertamina|subholding|reliability|"
                      r"tanggal|estimate\s+rev|percentile|^no\b|uraian", re.I)
    for location, rows in doc.get("tables", [])[:2]:
        seen_header = False
        for row in rows[:14]:
            texts = [str(c).strip() for c in row if isinstance(c, str) and c.strip()]
            joined = " ".join(texts)
            if re.search(r"owner\s+estimate|bill\s+of\s+quantity", joined, re.I):
                seen_header = True
                continue
            if seen_header and texts and not skip.search(joined) and len(joined) > 15:
                return re.sub(r"\s+", " ", joined)
    return None


def _candidates(docs: List[Dict[str, Any]]) -> Dict[str, List[Dict[str, Any]]]:
    cand: Dict[str, List[Dict[str, Any]]] = {k: [] for k in FIELD_LABELS}

    def add(field: str, value: Any, doc, location: str, method: str, label: str = ""):
        if value in (None, ""):
            return
        cand[field].append({"value": value, "source": _src(doc, location, method, label)})

    for doc in docs:
        flat = _flat(doc.get("text", ""))
        role = doc.get("role", "other")
        if role == "rks":
            title = _labeled(flat, r"Judul\s+Pekerjaan")
            if title:
                add("nama_pengadaan", _clean_title(title), doc, "teks RKS, label 'Judul Pekerjaan'", "label")
            m = re.search(r"Syarat\s+Kualifikasi\s+CSMS\s*:\s*(?:\S+\s+){0,1}?(" + CSMS_WORDS + r")\b", flat, re.I)
            if m:
                add("resiko_csms", CSMS_MAP[m.group(1).upper()], doc,
                    "teks RKS, label 'Syarat Kualifikasi CSMS'", "label", m.group(0)[:80])
            m = re.search(r"(?:Resiko|Risiko)\s+Pekerjaan\s*:\s*(" + CSMS_WORDS + r")\b", flat, re.I)
            if m:
                add("resiko_csms", CSMS_MAP[m.group(1).upper()], doc,
                    "teks RKS, label 'Resiko Pekerjaan'", "label", m.group(0)[:80])
            m = re.search(r"TKDN[^%]{0,80}?sebesar\s+([\d.,]+)\s*%", flat, re.I)
            if m:
                number = parse_money(m.group(1).replace(",", ".")) if "," in m.group(1) and "." not in m.group(1) \
                    else parse_money(m.group(1))
                if number is not None and 0 <= number <= 100:
                    add("tkdn_minimal", number, doc, "teks RKS, evaluasi TKDN", "label", m.group(0)[:80])
            value = _labeled(flat, r"Mekanisme\s+Pemilihan\s+Penyedia", maxlen=80)
            if value:
                add("metode_pemenuhan", value, doc, "teks RKS, label 'Mekanisme Pemilihan Penyedia'", "label")
            value = _labeled(flat, r"Jenis\s+Kontrak", stop=r"Berdasarkan\s", maxlen=100)
            if value and not re.match(r"^[-\s]*$", value):
                add("jenis_kontrak", value, doc, "teks RKS, label 'Jenis Kontrak'", "label")
            value = _labeled(flat, r"Syarat\s+Golongan\s+Usaha", maxlen=60)
            if value and re.search(r"kecil|menengah|besar|non[- ]?kecil|mikro", value, re.I):
                add("golongan_usaha", value, doc, "teks RKS, label 'Syarat Golongan Usaha'", "label")
            m = re.search(r"Lama\s+Pekerjaan\s*:?\s*(\d{1,4})\s*Hari", flat, re.I)
            if m:
                add("jangka_waktu_hari", int(m.group(1)), doc, "teks RKS, 'Lama Pekerjaan'", "label")
            # Nilai HPS di RKS (cadangan; angka kerap terpotong di PDF sehingga hanya diterima bila utuh)
            m = re.search(r"Total\s+nilai\s+Prime\s+Cost\s+Rp\s*([\d.,]+)\s", flat, re.I)
            if m and parse_money(m.group(1)) and re.fullmatch(r"\d{1,3}(?:[.,]\d{3})+(?:[.,]\d{2})?", m.group(1)):
                add("prime_cost", parse_money(m.group(1)), doc, "teks RKS, 'Informasi Nilai HPS/OE'", "label")
        elif role == "nr":
            title = _labeled(flat, r"Judul\s+Pekerjaan\s*&\s*PPL", stop=r"PPL\s*:", maxlen=250)
            if title:
                add("nama_pengadaan", _clean_title(title), doc, "teks NR Pratender, 'Judul Pekerjaan & PPL'", "label")
            m = re.search(r"Masa\s+Penyelesaian\s+Lingkup\s+Pekerjaan\s*\(MPL\)\s*(\d{1,4})\s*Hari", flat, re.I)
            if m:
                add("jangka_waktu_hari", int(m.group(1)), doc, "teks NR Pratender, 'Masa Penyelesaian (MPL)'", "label")
            m = re.search(r"Komponen\s+Prime\s+Cost\s*Rp\s*([\d.,]+)", flat, re.I)
            if m and parse_money(m.group(1)):
                add("prime_cost", parse_money(m.group(1)), doc, "teks NR Pratender, 'Komponen Prime Cost'", "label")
            m = re.search(r"Total\s+Pembulatan\s*\+\s*K&R\s*Rp\s*([\d.,]+)", flat, re.I)
            if m and parse_money(m.group(1)):
                add("total_dengan_kr", parse_money(m.group(1)), doc,
                    "teks NR Pratender, 'Total Pembulatan + K&R'", "label")
        elif role == "risk":
            m = re.search(r"Lama\s+Pekerjaan\s*:?\s*(\d{1,4})\s*Hari", flat, re.I)
            if m:
                add("jangka_waktu_hari", int(m.group(1)), doc, "Risk Assessment, 'Lama Pekerjaan'", "label")
        elif role in {"oe", "boq"}:
            title = _title_from_tables(doc)
            if title:
                add("nama_pengadaan", title, doc, "kop dokumen OE/BoQ", "judul")
    return cand


def _filename_title(docs: List[Dict[str, Any]]) -> Optional[Tuple[str, Dict[str, Any]]]:
    """Pola nama berkas '<n>. <jenis> - <Nama Pekerjaan>.<ext>': ambil nama yang paling sering muncul."""
    names: Counter = Counter()
    sample: Dict[str, Dict[str, Any]] = {}
    for doc in docs:
        if doc.get("role") not in {"rks", "oe", "boq", "risk", "nr"}:
            continue
        stem = Path(doc["filename"]).stem
        match = re.search(r"\s-\s(.{12,200})$", stem)
        if match:
            value = match.group(1).strip()
            names[value] += 1
            sample.setdefault(value, doc)
    if not names:
        return None
    value, _ = names.most_common(1)[0]
    return value, _src(sample[value], "pola nama berkas", "nama berkas")


def extract_fields_from_documents(docs: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Kembalikan {field: {value, source}} untuk field yang ditemukan di paket DP3 plus 'hps_issues'."""
    docs = sort_documents(docs)
    cand = _candidates(docs)

    # HPS dari tabel OE lalu BoQ (eksplisit), lalu teks NR/RKS, lalu hasil hitung.
    hps_issues: List[str] = []
    explicit: Dict[str, List[Tuple[int, Dict[str, Any]]]] = {"prime_cost": [], "total_dengan_kr": []}
    computed: Dict[str, List[Tuple[int, Dict[str, Any]]]] = {"prime_cost": [], "total_dengan_kr": []}
    extra: Dict[str, Any] = {}
    for doc in docs:
        if doc.get("role") not in {"oe", "boq"} or not doc.get("tables"):
            continue
        rank = 0 if doc["role"] == "oe" else 1
        info = hps_from_tables(doc["tables"], doc["filename"])
        hps_issues.extend(i for i in info["issues"])
        for field in ("prime_cost", "total_dengan_kr"):
            if info[field] is None:
                continue
            src = info["sources"][field]
            bucket = computed if src["method"].startswith("dihitung") else explicit
            bucket[field].append((rank, {"value": info[field], "source": src}))
        if info["total_dengan_kr_tidak_dibulatkan"] and "total_dengan_kr_tidak_dibulatkan" not in extra \
                and info["total_dengan_kr"] and info["total_dengan_kr"] != info["total_dengan_kr_tidak_dibulatkan"]:
            extra["total_dengan_kr_tidak_dibulatkan"] = info["total_dengan_kr_tidak_dibulatkan"]
    fields: Dict[str, Any] = {}
    for field in ("prime_cost", "total_dengan_kr"):
        chain = [c for _, c in sorted(explicit[field], key=lambda x: x[0])]
        chain += [{"value": c["value"], "source": {**c["source"], "method": "label"}}
                  for c in cand[field]]
        chain += [c for _, c in sorted(computed[field], key=lambda x: x[0])]
        if chain:
            fields[field] = chain[0]
            fields[field]["alternatives"] = [c for c in chain[1:4]]
        # Samakan kandidat teks (NR/RKS) dengan hasil tabel agar field_status memberi tahu bila berbeda.

    # Prime cost dari teks/label boleh menimpa nilai "dihitung" tetapi tidak nilai eksplisit tabel.
    for field in ("nama_pengadaan", "resiko_csms", "tkdn_minimal", "metode_pemenuhan", "jenis_kontrak",
                  "golongan_usaha", "jangka_waktu_hari"):
        chain = list(cand[field])
        if field == "nama_pengadaan":
            fallback = _filename_title(docs)
            if fallback:
                chain.append({"value": fallback[0], "source": fallback[1]})
        if chain:
            fields[field] = {**chain[0], "alternatives": chain[1:4]}
    # Validasi silang: bila total K&R < prime cost, buang total.
    pc, tk = fields.get("prime_cost"), fields.get("total_dengan_kr")
    if pc and tk and tk["value"] < pc["value"]:
        hps_issues.append("Total K&R dari DP3 lebih kecil dari Prime Cost; total diabaikan.")
        fields.pop("total_dengan_kr")
    for doc in docs:
        if doc.get("role") in {"nr", "rks", "oe", "boq", "risk"} and "mpa_hari" not in extra:
            m = re.search(r"Masa\s+Pemeliharaan[^()]{0,80}\(MPA\)\s*:?\s*(\d{1,4})\s*Hari", _flat(doc.get("text", "")), re.I)
            if m:
                extra["mpa_hari"] = int(m.group(1))
                extra["mpa_sumber"] = _src(doc, "teks dokumen, 'Masa Pemeliharaan (MPA)'", "label")
    fields["_extra"] = extra
    fields["_issues"] = hps_issues
    return fields


# ---------------------------------------------------------------------------
# Penggabungan dengan input pengguna -> field_status
# ---------------------------------------------------------------------------

def build_field_status(user_values: Dict[str, Tuple[Any, Optional[Dict[str, Any]]]],
                       dp3_fields: Dict[str, Any]) -> Dict[str, Dict[str, Any]]:
    """Gabungkan nilai input pengguna (menang) dan hasil DP3.

    `user_values[field] = (value, source_or_None)`; hanya field bernilai (bukan kosong/None) dianggap
    diberikan pengguna. Hasil per field: {label, status, value, source}; status salah satu dari
    "ditemukan", "dihitung", atau "tidak ditemukan"; `asal` menandai nilai dari berkas RKS/BoQ unggahan
    pengguna (selalu menang atas DP3).
    """
    status: Dict[str, Dict[str, Any]] = {}
    for field, label in FIELD_LABELS.items():
        value, source = user_values.get(field, (None, None))
        entry: Dict[str, Any] = {"label": label}
        if value not in (None, ""):
            entry.update(status="ditemukan", value=value, source=source, asal="berkas RKS/BoQ yang diunggah")
        elif field in dp3_fields:
            found = dp3_fields[field]
            method = found["source"].get("method", "")
            entry.update(status="dihitung" if method.startswith("dihitung") else "ditemukan",
                         value=found["value"], source=found["source"])
            if found.get("alternatives"):
                entry["alternatif"] = found["alternatives"]
        else:
            entry.update(status=NOT_FOUND, value=None, source=None)
        status[field] = entry
    return status
