"""Pembaca dokumen DP3 yang tahan banting.

Satu pintu masuk (`read_document`) untuk PDF, DOCX, DOC lama (OLE), XLSX/XLS, CSV, dan TXT.
Hasilnya selalu berupa dict; bila berkas tidak bisa dibaca, `skip_reason` berisi alasan yang jelas
bagi pengguna (bukan exception), sehingga satu berkas bermasalah tidak menggagalkan seluruh paket.

Catatan perilaku:
- Format ditentukan dari magic bytes, bukan ekstensi (mis. ".docx" yang sebenarnya Word 97-2003).
- DOC lama dikonversi ke DOCX lewat LibreOffice headless bila ada (env SOFFICE_PATH, `soffice`,
  atau `libreoffice`); bila tidak ada, berkas dilewati dengan alasan jelas.
- PDF terenkripsi: dicoba password kosong; bila gagal -> "PDF terkunci password".
- PDF tanpa lapisan teks -> "PDF hasil scan, butuh OCR" (OCR belum tersedia).
- CSV dibaca sebagai teks tabel sederhana. Daftar hadir/absensi dilewati karena memuat data
  pribadi peserta dan tidak relevan untuk dokumen tender.
"""
from __future__ import annotations

import csv
import io
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional

import docx
import pymupdf

OLE_MAGIC = b"\xd0\xcf\x11\xe0"
SUPPORTED_EXTENSIONS = {".pdf", ".docx", ".doc", ".xlsx", ".xls", ".csv", ".txt"}

REASON_DOC_NO_CONVERTER = "format Word lama (.doc); konversi butuh LibreOffice"
REASON_ENCRYPTED_DRM = ("dokumen Office terenkripsi/dilindungi hak akses (IRM/DRM); "
                        "tidak bisa dibaca, minta versi tanpa proteksi atau PDF")
REASON_ENCRYPTED_PASSWORD = ("dokumen Office terkunci password; tidak bisa dibaca, "
                             "minta versi tanpa password atau PDF")
REASON_PDF_LOCKED = "PDF terkunci password"
REASON_PDF_SCAN = "PDF hasil scan, butuh OCR"
REASON_ATTENDANCE = "daftar hadir/absensi (data pribadi, tidak relevan untuk dokumen tender)"


class ConversionUnavailable(RuntimeError):
    """LibreOffice tidak tersedia di mesin ini."""


def find_soffice() -> Optional[str]:
    return os.getenv("SOFFICE_PATH") or shutil.which("soffice") or shutil.which("libreoffice")


_ENCRYPTED_PACKAGE = "EncryptedPackage".encode("utf-16-le")
_DRM_DATASPACE = "DRMEncryptedDataSpace".encode("utf-16-le")


def encrypted_office_reason(raw: bytes) -> Optional[str]:
    """Alasan skip bila `raw` adalah dokumen OOXML terenkripsi (kontainer OLE berisi EncryptedPackage).

    Berkas seperti ini berheader OLE persis seperti .doc lama, tetapi isinya DOCX/XLSX terenkripsi
    (password atau IRM/DRM), sehingga LibreOffice tidak bisa membukanya.
    """
    if not raw.startswith(OLE_MAGIC) or _ENCRYPTED_PACKAGE not in raw:
        return None
    return REASON_ENCRYPTED_DRM if _DRM_DATASPACE in raw else REASON_ENCRYPTED_PASSWORD


def _summarize_output(*chunks: bytes, limit: int = 300) -> str:
    lines = []
    for chunk in chunks:
        for line in chunk.decode("utf-8", errors="replace").splitlines():
            line = line.strip()
            if line and "javaldx" not in line:
                lines.append(line)
    return " / ".join(lines)[-limit:]


def convert_doc_to_docx(raw: bytes, timeout: int = 90) -> bytes:
    """Konversi Word lama (.doc) ke DOCX dengan LibreOffice headless."""
    executable = find_soffice()
    if not executable:
        raise ConversionUnavailable(REASON_DOC_NO_CONVERTER)
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / "input.doc"
        src.write_bytes(raw)
        out_dir = Path(tmp) / "out"
        out_dir.mkdir()
        profile = Path(tmp) / "profile"
        try:
            proc = subprocess.run(
                [executable, f"-env:UserInstallation={profile.as_uri()}", "--headless",
                 "--convert-to", "docx", "--outdir", str(out_dir), str(src)],
                timeout=timeout, capture_output=True,
            )
        except subprocess.TimeoutExpired:
            raise RuntimeError(f"LibreOffice melebihi batas waktu {timeout} detik") from None
        produced = out_dir / "input.docx"
        if proc.returncode != 0 or not produced.exists():
            detail = _summarize_output(proc.stderr, proc.stdout)
            raise RuntimeError(
                f"LibreOffice tidak menghasilkan berkas DOCX (kode keluar {proc.returncode}"
                + (f"; {detail}" if detail else "") + ")")
        return produced.read_bytes()


def detect_format(filename: str, raw: bytes) -> str:
    """Kembalikan 'pdf', 'docx', 'doc', 'xlsx', 'xls', 'csv', 'txt', atau 'unknown'."""
    ext = Path(filename).suffix.lower()
    head = raw[:8]
    if head.startswith(b"%PDF"):
        return "pdf"
    if head.startswith(OLE_MAGIC):
        return "xls" if ext in {".xls", ".xlsx"} else "doc"
    if head.startswith(b"PK"):
        if ext in {".xlsx", ".xls"}:
            return "xlsx"
        return "docx" if ext in {".docx", ".doc"} else ("xlsx" if ext == ".xlsm" else "docx")
    if ext in {".csv", ".txt"}:
        return ext[1:]
    if ext in {".pdf", ".docx", ".doc", ".xlsx", ".xls"}:
        # Ekstensi menjanjikan format biner, tetapi isinya bukan: biarkan pembaca melaporkan error.
        return ext[1:]
    return "unknown"


_XML_CONTROL_CHAR_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def sanitize_xml_text(text: str) -> str:
    """Hapus karakter kontrol XML yang tidak valid, tetap pertahankan \\t, \\n, \\r."""
    if not text:
        return text
    return _XML_CONTROL_CHAR_RE.sub("", text)


def _decode(raw: bytes) -> str:
    for encoding in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def _docx_text(raw: bytes) -> str:
    document = docx.Document(io.BytesIO(raw))
    lines: List[str] = []
    for block in document.iter_inner_content():
        if hasattr(block, "rows"):
            for row in block.rows:
                seen: List[str] = []
                last_cell = None
                for cell in row.cells:
                    if cell._tc is last_cell:  # sel gabungan muncul berulang di python-docx
                        continue
                    last_cell = cell._tc
                    value = cell.text.strip()
                    if value and value not in seen[-1:]:
                        seen.append(value)
                if seen:
                    lines.append(" | ".join(seen))
        else:
            if block.text.strip():
                lines.append(block.text)
    return "\n".join(lines)


def _pdf_rows(page) -> List[List[str]]:
    """Susun ulang baris tabel dari kata-kata PDF (kata sebaris y -> satu baris, jarak lebar -> sel baru)."""
    words = page.get_text("words")
    if not words:
        return []
    words = sorted(words, key=lambda w: ((w[1] + w[3]) / 2, w[0]))
    lines: List[List[tuple]] = []
    for word in words:
        center = (word[1] + word[3]) / 2
        if lines and abs(center - lines[-1][0]) <= 3.0:
            lines[-1][1].append(word)
        else:
            lines.append((center, [word]))
    rows: List[List[str]] = []
    for _, items in lines:
        items.sort(key=lambda w: w[0])
        cells: List[str] = []
        previous_end = None
        for word in items:
            if previous_end is not None and word[0] - previous_end <= 12 and cells:
                cells[-1] += " " + word[4]
            else:
                cells.append(word[4])
            previous_end = word[2]
        rows.append(cells)
    return rows


def _sheet_rows(raw: bytes) -> Dict[str, List[List[Any]]]:
    """Baca semua sheet. XLSX lewat openpyxl (nilai cache; sel error seperti #REF! tetap terlihat)."""
    if raw[:2] == b"PK":
        import openpyxl
        wb = openpyxl.load_workbook(io.BytesIO(raw), data_only=True)
        try:
            return {str(ws.title): [["" if v is None else v for v in row]
                                    for row in ws.iter_rows(values_only=True)]
                    for ws in wb.worksheets}
        finally:
            wb.close()
    import pandas as pd
    sheets = pd.read_excel(io.BytesIO(raw), sheet_name=None, header=None, dtype=object, keep_default_na=False)
    return {str(name): frame.fillna("").values.tolist() for name, frame in sheets.items()}


def _rows_to_text(sheets: Dict[str, List[List[Any]]], limit: int = 40) -> str:
    lines: List[str] = []
    for name, rows in sheets.items():
        lines.append(f"[Sheet {name}]")
        for row in rows[:limit]:
            line = " | ".join(str(c) for c in row if str(c).strip())
            if line:
                lines.append(line)
    return "\n".join(lines)


def read_document(filename: str, raw: bytes) -> Dict[str, Any]:
    """Baca satu berkas. Hasil: filename, format, text, tables, skip_reason, note."""
    result: Dict[str, Any] = {"filename": filename, "format": "unknown", "text": "",
                              "tables": [], "skip_reason": None, "note": None}
    try:
        fmt = detect_format(filename, raw)
        result["format"] = fmt
        encrypted = encrypted_office_reason(raw)
        if encrypted:
            result["skip_reason"] = encrypted
            return result
        if fmt == "unknown":
            ext = Path(filename).suffix.lower()
            result["skip_reason"] = (f"Format {ext or 'tanpa ekstensi'} tidak didukung "
                                     "(didukung: PDF, DOCX, DOC, XLSX, XLS, CSV, TXT, ZIP)")
        elif fmt == "pdf":
            with pymupdf.open(stream=raw, filetype="pdf") as pdf:
                if pdf.needs_pass and not pdf.authenticate(""):
                    result["skip_reason"] = REASON_PDF_LOCKED
                    return result
                pages = [page.get_text() for page in pdf]
                result["text"] = "\n".join(p for p in pages if p.strip())
                if not result["text"].strip():
                    result["skip_reason"] = REASON_PDF_SCAN
                    return result
                result["tables"] = [(f"halaman {i}", _pdf_rows(page)) for i, page in enumerate(pdf, 1)
                                    if i <= 25]
        elif fmt == "docx":
            result["text"] = _docx_text(raw)
        elif fmt == "doc":
            try:
                converted = convert_doc_to_docx(raw)
            except ConversionUnavailable:
                result["skip_reason"] = REASON_DOC_NO_CONVERTER
                return result
            except Exception as exc:  # LibreOffice ada tetapi gagal/timeout
                result["skip_reason"] = f"Konversi .doc ke DOCX gagal: {exc}"
                return result
            result["text"] = _docx_text(converted)
            result["note"] = "dikonversi dari format Word lama (.doc) via LibreOffice"
        elif fmt in {"xlsx", "xls"}:
            sheets = _sheet_rows(raw)
            result["tables"] = [(f"sheet {name}", rows) for name, rows in sheets.items()]
            result["text"] = _rows_to_text(sheets)
        elif fmt == "csv":
            decoded = _decode(raw)
            try:
                dialect = csv.Sniffer().sniff(decoded[:4096], delimiters=",;\t")
            except csv.Error:
                dialect = csv.excel
            rows = [r for r in csv.reader(io.StringIO(decoded, newline=""), dialect)]
            result["tables"] = [("CSV", rows)]
            result["text"] = "\n".join(" | ".join(c for c in r if c.strip()) for r in rows if any(r))
        else:  # txt
            result["text"] = _decode(raw)
    except Exception as exc:
        result["skip_reason"] = f"Gagal membaca teks: {exc}"
        return result
    result["text"] = sanitize_xml_text(result["text"])
    result["tables"] = [
        (label, [[sanitize_xml_text(cell) if isinstance(cell, str) else cell for cell in row] for row in rows])
        for label, rows in result["tables"]
    ]
    if not re.sub(r"\s+", "", result["text"]):
        result["skip_reason"] = result["skip_reason"] or (
            "Dokumen tidak memiliki teks terbaca (kemungkinan scan/gambar murni)")
    return result
