"""
Extractor module to parse context and parameters from RKS and BOQ supporting documents.
Supports:
- RKS: DOCX, PDF, and plain text
- BOQ: Excel (.xlsx, .xls), CSV, and PDF
"""

import io
import re
import os
import csv
from pathlib import Path
from typing import Dict, Any, List, Optional, Union, Tuple

import docx
import pymupdf
from .officer_extraction import extract_officials


def extract_rks_info(file_input: Union[str, Path, bytes, io.BytesIO], filename: str = "") -> Dict[str, Any]:
    """
    Extracts key tender-relevant information from an RKS document:
    - Judul Pekerjaan / Nama Pengadaan
    - Risiko CSMS (Tinggi, Sedang, Rendah)
    - Ringkasan Lingkup Pekerjaan (Scope of Work)
    - Full text snippet for LLM context
    """
    text_content = ""
    title = ""
    csms = None
    sources = {}
    issues = []
    scope_snippets = []

    # 1. Read content (tahan format .doc lama, PDF terkunci/scan, dll.)
    from .doc_text import read_document
    if isinstance(file_input, (str, Path)) and os.path.exists(str(file_input)):
        fpath = Path(file_input)
        filename = filename or fpath.name
        raw_bytes = fpath.read_bytes()
    elif isinstance(file_input, (bytes, io.BytesIO)):
        raw_bytes = file_input.getvalue() if isinstance(file_input, io.BytesIO) else file_input
    else:
        raw_bytes = b""
    if raw_bytes:
        doc_read = read_document(filename or "rks.txt", raw_bytes)
        text_content = doc_read["text"]
        if doc_read.get("skip_reason"):
            issues.append(f"RKS {filename}: {doc_read['skip_reason']}")

    text_clean = text_content.replace("\xa0", " ").strip()

    # 2. Extract Judul / Nama Pekerjaan
    job_match = re.search(
        r'(?:MELAKSANAKAN\s+PEKERJAAN|PEKERJAAN)\s+([A-Z0-9\s\-\.\/\,\_]+?)(?:PARAF|LAMPIRAN|DAFTAR|PT KILANG|PT PERTAMINA|\n\n)',
        text_clean, re.IGNORECASE
    )
    if job_match:
        extracted = re.sub(r'\s+', ' ', job_match.group(0).strip())
        letters = [c for c in extracted if c.isalpha()]
        mostly_upper = bool(letters) and sum(c.isupper() for c in letters) / len(letters) >= 0.6
        if 15 < len(extracted) < 250 and mostly_upper:
            title = extracted

    if title:
        sources["nama_pengadaan"] = {"filename": filename, "location": "teks RKS"}
    else:
        issues.append("Nama pengadaan tidak ditemukan secara pasti dalam RKS; isi manual.")

    # 3. Extract CSMS Risk Level
    risk_match = re.search(r'(?:RISIKO|RESIKO)\s*(?:PEKERJAAN)?\s*\(?ASPEK\s*CSMS\)?\s*[:\-]?\s*(HIGH|MIDDLE|LOW|TINGGI|SEDANG|RENDAH)\b', text_clean, re.I)
    if not risk_match:
        risk_section = re.search(r'(?:RISIKO|RESIKO)\s*(?:PEKERJAAN)?\s*\(?ASPEK\s*CSMS\)?[^\n]{0,100}', text_clean, re.I)
        if risk_section:
            risk_match = re.search(r'[☑☒✓✔]\s*(HIGH|MIDDLE|LOW|TINGGI|SEDANG|RENDAH)\b', risk_section.group(0), re.I)
    if risk_match:
        csms = {"HIGH": "Tinggi", "MIDDLE": "Sedang", "LOW": "Rendah", "TINGGI": "Tinggi", "SEDANG": "Sedang", "RENDAH": "Rendah"}[risk_match.group(1).upper()]
        sources["resiko_csms"] = {"filename": filename, "location": "teks RKS", "label": risk_match.group(0)}
    else:
        issues.append("Kategori CSMS tidak terbaca dengan pasti; isi manual.")

    # 4. Extract Scope of Work snippet
    scope_match = re.search(
        r'(?:BAB\s+[0-9IVXLCDM]+\.?|LINGKUP\s+KERJA|LINGKUP\s+PEKERJAAN|URAIAN\s+PEKERJAAN)[\s\:\-]+([^\n\r]+(?:\n[^\n\r]+){1,30})',
        text_clean, re.IGNORECASE
    )
    if scope_match:
        scope_snippets.append(scope_match.group(0)[:1500].strip())

    summary_text = (
        f"Dokumen RKS: {filename}\n"
        f"Judul: {title or 'belum ditemukan'}\n"
        f"CSMS: {csms or 'belum ditemukan'}\n"
        f"Lingkup Pekerjaan Utama:\n" + ("\n".join(scope_snippets) if scope_snippets else text_clean[:1200])
    )

    officer_data = extract_officials(file_input, filename)
    issues.extend(officer_data.pop("officials_issues"))
    return {
        **officer_data,
        "nama_pengadaan": title,
        "resiko_csms": csms,
        "context_summary": summary_text[:3000],
        "full_text_snippet": text_clean[:4000],
        "sources": sources,
        "issues": issues,
    }


def extract_boq_info(file_input: Union[str, Path, bytes, io.BytesIO], filename: str = "") -> Dict[str, Any]:
    """Read explicit BOQ totals and all structured item rows with provenance."""
    if isinstance(file_input, (str, Path)):
        path = Path(file_input)
        filename = filename or path.name
        raw = path.read_bytes()
    else:
        raw = file_input.getvalue() if isinstance(file_input, io.BytesIO) else file_input
    extension = Path(filename).suffix.lower()
    result = {"prime_cost": None, "total_dengan_kr": None, "items": [],
              "sources": {}, "issues": [], "summary": ""}

    def money(value):
        if isinstance(value, bool) or value is None:
            return None
        if isinstance(value, (int, float)):
            return float(value) if value >= 0 else None
        raw_value = str(value).strip()
        if "%" in raw_value or not re.search(r"\d", raw_value):
            return None
        value = re.sub(r"[^\d,.-]", "", raw_value)
        if not value or value.startswith("-"):
            return None
        decimal = None
        if "," in value and "." in value:
            decimal = "," if value.rfind(",") > value.rfind(".") else "."
        elif "," in value and len(value.rsplit(",", 1)[-1]) in (1, 2):
            decimal = ","
        elif "." in value and len(value.rsplit(".", 1)[-1]) in (1, 2):
            decimal = "."
        normalized = value.replace(",", "").replace(".", "") if decimal is None else (
            value.replace(".", "").replace(",", ".") if decimal == "," else value.replace(",", ""))
        try:
            return float(normalized)
        except ValueError:
            return None

    def scan_rows(rows, location):
        header = None
        columns = {}
        for number, row in enumerate(rows, 1):
            cells = [str(cell).strip() if cell is not None else "" for cell in row]
            if not any(cells):
                continue
            labels = " ".join(cells[:-1]).lower() if len(cells) > 1 else cells[0].lower()
            amounts = [(index, money(cell)) for index, cell in enumerate(cells)]
            amounts = [(index, amount) for index, amount in amounts if amount is not None]
            if amounts and re.search(r"\b(prime\s*cost|sub\s*total|subtotal|hps|grand\s*total|total)\b", labels):
                field = ("prime_cost" if re.search(r"prime\s*cost|sub\s*total|subtotal", labels)
                         else "total_dengan_kr" if re.search(r"k\s*&\s*r|keuntungan\s*(?:dan|&)\s*risiko", labels)
                         else None)
                # Only accept a numeric amount to the right of the total label.
                label_positions = [index for index, cell in enumerate(cells)
                                   if re.search(r"\b(prime\s*cost|sub\s*total|subtotal|hps|grand\s*total|total)\b", cell, re.I)]
                amounts = [(index, amount) for index, amount in amounts
                           if index > min(label_positions or [len(cells)])]
                if amounts and field:
                    amount = amounts[-1][1]
                    if amount > 0:
                        result[field] = amount
                        result["sources"][field] = {"filename": filename, "location": f"{location}, baris {number}",
                                                    "label": labels.strip(), "value": amount}
                elif amounts and not field and not any("Total BOQ belum jelas" in issue for issue in result["issues"]):
                    result["issues"].append("Total BOQ belum jelas termasuk K&R; periksa dan isi total HPS manual.")
                continue
            if any(re.search(r"\b(uraian|deskripsi|keterangan|nama pekerjaan)\b", cell, re.I)
                   for cell in cells) and any(re.search(r"\b(vol(?:ume)?|qty|kuantitas|satuan)\b", cell, re.I)
                                         for cell in cells):
                header = number
                columns = {}
                for index, cell in enumerate(cells):
                    if re.search(r"\b(uraian|deskripsi|keterangan|nama pekerjaan)\b", cell, re.I):
                        columns["uraian"] = index
                    elif re.search(r"\b(vol(?:ume)?|qty|kuantitas)\b", cell, re.I):
                        columns["volume"] = index
                    elif re.search(r"\b(satuan|unit)\b", cell, re.I):
                        columns["satuan"] = index
                continue
            if header and number > header and "uraian" in columns:
                def cell_at(field):
                    index = columns.get(field)
                    return cells[index] if index is not None and index < len(cells) else ""
                description = cell_at("uraian")
                if description and not re.match(r"^(total|sub\s*total|jumlah|hps)\b", description, re.I):
                    result["items"].append({"no": len(result["items"]) + 1,
                                            "uraian": description, "volume": cell_at("volume"),
                                            "satuan": cell_at("satuan"),
                                            "source": {"filename": filename,
                                                       "location": f"{location}, baris {number}"}})

    try:
        if extension in {".xlsx", ".xls"}:
            import pandas as pd
            sheets = pd.read_excel(io.BytesIO(raw), sheet_name=None, header=None, dtype=object)
            for sheet, frame in sheets.items():
                scan_rows(frame.where(pd.notna(frame), "").values.tolist(), f"sheet {sheet}")
        elif extension == ".csv":
            decoded = raw.decode("utf-8-sig")
            try:
                dialect = csv.Sniffer().sniff(decoded[:4096], delimiters=",;\t")
            except csv.Error:
                dialect = csv.excel
            scan_rows(list(csv.reader(io.StringIO(decoded), dialect)), "CSV")
        elif extension == ".pdf":
            with pymupdf.open(stream=raw, filetype="pdf") as pdf:
                for index, page in enumerate(pdf, 1):
                    tables = page.find_tables()
                    for table in tables.tables:
                        scan_rows(table.extract(), f"halaman {index}")
                    # Text-only PDF totals are accepted only when explicitly labeled.
                    for line in page.get_text().splitlines():
                        match = re.match(
                            r"^\s*((?:prime\s*cost|sub\s*total|subtotal|hps|grand\s*total|total)\b[^\d\n]{0,90}?)\s*(?:Rp\.?\s*)?([\d][\d.,]*)\s*$",
                            line, re.I)
                        if match:
                            scan_rows([[match.group(1), match.group(2)]], f"halaman {index}")
        else:
            result["issues"].append(f"Format BOQ {extension or 'tanpa ekstensi'} belum didukung.")
    except Exception as exc:
        result["issues"].append(f"BOQ {filename} belum dapat dibaca: {exc}")

    if result["prime_cost"] is None:
        result["issues"].append("Prime Cost tidak ditemukan secara eksplisit di BOQ; isi manual setelah meninjau dokumen.")
    if result["total_dengan_kr"] is None:
        result["issues"].append("Total HPS termasuk keuntungan dan risiko tidak ditemukan secara eksplisit di BOQ; isi manual.")
    if not result["items"]:
        result["issues"].append("Tabel item BOQ belum terbaca; periksa format tabel sumber.")
    result["summary"] = (f"BOQ: {filename}. {len(result['items'])} item terbaca; "
                         f"nilai yang tidak ditemukan tidak dihitung otomatis.")
    return result


def _expand_dp3_inputs(files: List[Tuple[str, bytes]]) -> Tuple[List[Tuple[str, bytes]], List[Dict[str, str]]]:
    """Ratakan ZIP dan unggahan per berkas ke daftar (nama, isi) yang sama, apa pun cara pengunggahannya."""
    import zipfile
    from .doc_text import SUPPORTED_EXTENSIONS
    expanded: List[Tuple[str, bytes]] = []
    skipped: List[Dict[str, str]] = []

    def add(name: str, data: bytes):
        ext = Path(name).suffix.lower()
        if ext in SUPPORTED_EXTENSIONS:
            expanded.append((name, data))
        else:
            skipped.append({"filename": name,
                            "reason": f"Format {ext or 'tanpa ekstensi'} tidak didukung "
                                      "(didukung: PDF, DOCX, DOC, XLSX, XLS, CSV, TXT, ZIP)"})

    for fname, data in files:
        clean_name = os.path.basename(fname.replace("\\", "/")).strip()
        if not clean_name or not data:
            continue
        if Path(clean_name).suffix.lower() == ".zip":
            try:
                with zipfile.ZipFile(io.BytesIO(data)) as zf:
                    for zinfo in zf.infolist():
                        if zinfo.is_dir() or "__MACOSX" in zinfo.filename:
                            continue
                        sub_name = os.path.basename(zinfo.filename)
                        if not sub_name or sub_name.startswith((".", "~$")):
                            continue
                        add(sub_name, zf.read(zinfo))
            except Exception as e:
                skipped.append({"filename": clean_name, "reason": f"Gagal membaca file ZIP: {e}"})
        else:
            add(clean_name, data)
    return expanded, skipped


def _dp3_corpus_budget(count: int) -> int:
    return min(6000, max(900, 26000 // max(count, 1)))


def _summarize_dp3(combined_dp3_text: str, processed_files: List[Dict[str, Any]]) -> Tuple[str, str]:
    """Ringkas teks DP3 dengan LLM; bila gagal, ringkasan heuristik. Mengembalikan (ringkasan, sumber)."""
    try:
        from langchain_openrouter import ChatOpenRouter
        from langchain_core.messages import SystemMessage

        import config
        llm = ChatOpenRouter(model=config.EXTRACT_LLM_MODEL, temperature=0)
        system_prompt = (
            "Kamu adalah Legal & Procurement Specialist PT Pertamina Patra Niaga.\n"
            "Berikut adalah kumpulan Dokumen Pendukung Pemilihan Pengadaan (DP3) pelengkap RKS dan BOQ.\n"
            "Ekstrak dan rangkum HANYA informasi penting yang krusial untuk Dokumen Tender:\n"
            "1. Ruang Lingkup Khusus & Spesifikasi Teknis Utama\n"
            "2. Kriteria/Persyaratan Kualifikasi Penyedia (Izin, Sertifikasi, Personil Inti, Peralatan)\n"
            "3. Ketentuan Mutu, Standar K3LL / HSSE / CSMS, atau Lingkungan\n"
            "4. Jadwal, Batas Waktu, Garansi, atau Lokasi Pekerjaan Khusus\n\n"
            f"Dokumen DP3:\n{combined_dp3_text[:26000]}\n\n"
            "Format jawaban dalam poin-poin terstruktur yang padat, akurat, dan langsung dapat digunakan sebagai konteks Dokumen Tender."
        )
        resp = llm.invoke([SystemMessage(content=system_prompt)])
        summary = resp.content.strip() if hasattr(resp, "content") else str(resp).strip()
        if summary:
            return summary, "llm"
    except Exception:
        pass
    key_matches = []
    for line in combined_dp3_text.splitlines():
        if re.search(r"\b(lingkup|spesifikasi|kualifikasi|syarat|jadwal|lokasi|csms|hsse|peralatan|personil|garansi|izin|sertifikat)\b", line, re.I):
            clean_l = line.strip()
            if len(clean_l) > 20:
                key_matches.append(f"- {clean_l[:150]}")
        if len(key_matches) >= 10:
            break
    return ("Ringkasan Poin Penting Dokumen DP3:\n" +
            ("\n".join(key_matches) if key_matches else
             f"Terbaca {len(processed_files)} dokumen DP3: " + ", ".join(f['filename'] for f in processed_files))
            ), "heuristik"


def extract_dp3_info(files: List[Tuple[str, bytes]]) -> Dict[str, Any]:
    """
    Ekstrak teks dan field kunci dari paket DP3 (PDF, DOCX, DOC lama, XLSX/XLS, CSV, TXT, ZIP).

    Urutan berkas dinormalkan (peran lalu nama) dan berkas identik (isi sama) digabung, sehingga
    unggahan ZIP dan unggahan per berkas menghasilkan konteks yang sama. Kunci hasil tambahan:
    `dp3_fields` (field kunci + sumber), `dp3_documents` (peran tiap berkas), `rks_info`
    (hasil extract_rks_info pada RKS terbaik), `boq_info` (item BoQ/OE), `dp3_summary_source`.
    """
    import hashlib
    from .doc_text import read_document, REASON_ATTENDANCE
    from .dp3_fields import classify_role, sort_documents, extract_fields_from_documents

    empty = {"files_processed": [], "files_skipped": [], "dp3_summary": "", "dp3_file_summaries": [],
             "dp3_documents": [], "dp3_fields": {}, "rks_info": None, "boq_info": None,
             "dp3_summary_source": None, "dp3_lingkup": None, "dp3_docs": []}
    if not files:
        return empty

    expanded, skipped_files = _expand_dp3_inputs(files)
    docs: List[Dict[str, Any]] = []
    seen_hashes: Dict[str, str] = {}
    for fname, raw in expanded:
        digest = hashlib.sha256(raw).hexdigest()
        if digest in seen_hashes:
            skipped_files.append({"filename": fname, "reason": f"Duplikat isi dari {seen_hashes[digest]}; diabaikan"})
            continue
        seen_hashes[digest] = fname
        if re.search(r"absensi|daftar\s*hadir", fname, re.I):
            # Data pribadi peserta: tidak dibaca sama sekali.
            doc = {"filename": fname, "format": Path(fname).suffix.lower().lstrip("."), "text": "",
                   "tables": [], "skip_reason": REASON_ATTENDANCE, "note": None}
        else:
            doc = read_document(fname, raw)
        doc["role"] = classify_role(fname, doc.get("text", ""))
        doc["size_kb"] = round(len(raw) / 1024, 1)
        doc["raw"] = raw
        docs.append(doc)

    docs = sort_documents(docs)
    readable = []
    for doc in docs:
        if doc.get("skip_reason"):
            skipped_files.append({"filename": doc["filename"], "reason": doc["skip_reason"]})
        else:
            readable.append(doc)
    skipped_files.sort(key=lambda s: s["filename"].lower())

    documents_meta = [{"filename": d["filename"], "role": d["role"], "readable": not d.get("skip_reason"),
                       "note": d.get("note")} for d in docs]
    if not readable:
        return {**empty, "files_skipped": skipped_files, "dp3_documents": documents_meta}

    budget = _dp3_corpus_budget(len(readable))
    processed_files: List[Dict[str, Any]] = []
    corpus_parts: List[str] = []
    for doc in readable:
        clean_text = re.sub(r"\s+", " ", doc["text"]).strip()
        processed_files.append({
            "filename": doc["filename"], "size_kb": doc["size_kb"], "role": doc["role"],
            "snippet": clean_text[:200] + "..." if len(clean_text) > 200 else clean_text,
        })
        corpus_parts.append(f"--- DOKUMEN DP3 ({doc['role'].upper()}): {doc['filename']} ---\n{clean_text[:budget]}")

    combined_dp3_text = "\n\n".join(corpus_parts)
    dp3_summary, summary_source = _summarize_dp3(combined_dp3_text, processed_files)
    dp3_fields = extract_fields_from_documents(readable)

    # RKS terbaik (peran rks, punya teks): dipakai untuk pejabat, judul/CSMS cadangan, dan ringkasan konteks.
    rks_info = None
    rks_docs = [d for d in readable if d["role"] == "rks"]
    if rks_docs:
        best = max(rks_docs, key=lambda d: (bool(re.search(r"docgen", d["filename"], re.I)), len(d["text"])))
        try:
            rks_info = extract_rks_info(best["raw"], filename=best["filename"])
        except Exception:
            rks_info = None
        if rks_info:
            for field in ("nama_pengadaan", "resiko_csms"):
                if field in dp3_fields:
                    rks_info[field] = dp3_fields[field]["value"]
                    rks_info["context_summary"] = re.sub(
                        r"^Judul: .*$" if field == "nama_pengadaan" else r"^CSMS: .*$",
                        ("Judul: " if field == "nama_pengadaan" else "CSMS: ") + str(rks_info[field]),
                        rks_info["context_summary"], flags=re.M)
            stale = {"nama_pengadaan": "Nama pengadaan tidak ditemukan", "resiko_csms": "Kategori CSMS tidak terbaca"}
            rks_info["issues"] = [i for i in rks_info.get("issues", [])
                                  if not any(msg in i and (field in dp3_fields or rks_info.get(field))
                                             for field, msg in stale.items())]
            for field in ("nama_pengadaan", "resiko_csms"):
                if rks_info.get(field) and field not in dp3_fields:
                    src = rks_info.get("sources", {}).get(field) or {"filename": best["filename"], "location": "teks RKS"}
                    dp3_fields[field] = {"value": rks_info[field], "source": {**src, "method": "pola teks RKS"},
                                         "alternatives": []}

    # Teks Lingkup Pekerjaan (cadangan untuk Lampiran B Rancangan Kontrak bila tidak ada paket RKS).
    dp3_lingkup = None
    from .lingkup import extract_lingkup_text
    for doc in readable:
        if doc["role"] not in {"rks", "other"} or not doc.get("text"):
            continue
        teks = extract_lingkup_text(doc["text"])
        # Lampiran RKS aspek teknis diutamakan daripada dokumen RKS/RK gabungan.
        preferred = bool(re.search(r"aspek\s+teknis|lampiran\s+rks", doc["filename"], re.I))
        rank = (preferred, len(teks or ""))
        if teks and (dp3_lingkup is None or rank > dp3_lingkup["_rank"]):
            dp3_lingkup = {"teks": teks, "sumber": f"DP3: {doc['filename']}", "_rank": rank}

    # Daftar item BoQ dari DP3: BoQ xlsx dulu, lalu OE xlsx.
    boq_info = None
    for role in ("boq", "oe"):
        for doc in readable:
            if doc["role"] == role and doc["format"] in {"xlsx", "xls", "csv"}:
                try:
                    candidate = extract_boq_info(doc["raw"], filename=doc["filename"])
                except Exception:
                    continue
                if candidate.get("items"):
                    # Nilai HPS datang dari dp3_fields (OE); jangan bawa pesan "tidak ditemukan" milik BoQ.
                    candidate["issues"] = [i for i in candidate["issues"] if "Tabel item" in i]
                    boq_info = candidate
                    break
        if boq_info:
            break

    # Dokumen terbaca per halaman (kontrak §5.3) untuk autofill_tender; kegagalan satu berkas tidak fatal.
    dp3_docs: List[Dict[str, Any]] = []
    from tools.extract.pages import read_pages
    for doc in readable:
        try:
            paged = read_pages(doc["filename"], doc["raw"])
        except Exception:
            continue
        paged["peran"] = doc["role"]
        dp3_docs.append(paged)

    file_summaries = [{"filename": pf["filename"], "size_kb": pf["size_kb"], "snippet": pf["snippet"]}
                      for pf in processed_files]
    return {
        "files_processed": processed_files,
        "files_skipped": skipped_files,
        "dp3_summary": dp3_summary,
        "dp3_file_summaries": file_summaries,
        "dp3_documents": documents_meta,
        "dp3_fields": dp3_fields,
        "rks_info": rks_info,
        "boq_info": boq_info,
        "dp3_summary_source": summary_source,
        "dp3_docs": dp3_docs,
        "dp3_lingkup": ({k: v for k, v in dp3_lingkup.items() if k != "_rank"} if dp3_lingkup else None),
    }
