"""B9: revisi RKS lewat chat. Hanya bagian yang diminta (butir/subbab/bab) yang berubah.

Hasil revisi disimpan sebagai artifact baru (versi baru) yang menautkan versi sebelumnya dan memuat riwayat;
artifact lama tidak diubah sehingga tetap dapat diunduh.
"""
from __future__ import annotations

import copy
import json
import re
import shutil
from pathlib import Path
from uuid import uuid4

from api import jobs

from . import chapters, llm
from .compose import OUTPUT_DIR, _now, write_artifact
from .service import get_document
from . import archive
from .structure import LOCKED_LABELS, Ctx, baseline_lampiran_iii, baseline_tabel_teknis, normalize_text

_STOP = {"dan", "atau", "yang", "di", "ke", "untuk", "pada", "dari", "dalam", "bab", "subbab", "butir", "bagian"}
_REPLACE = (
    re.compile(r"\bganti(?:kan|lah)?\b(?P<what>.+?)\b(?:menjadi|jadi|dengan|ke)\b\s*(?P<value>.+)", re.I | re.S),
    re.compile(r"\bubah(?:lah)?\b(?P<what>.+?)\b(?:menjadi|jadi|ke)\b\s*(?P<value>.+)", re.I | re.S),
)


_INTENT = re.compile(
    r"\b(ganti|ubah|revisi|perbaiki|perjelas|jelaskan|rinci|perinci|tambah|tambahkan|hapus|hilangkan|kurangi|"
    r"lengkapi|sesuaikan|ringkas|perpanjang|perpendek|perbarui|koreksi|naikkan|turunkan|tingkatkan|tulis|"
    r"susun|buat|pakai|gunakan|masukkan|sebutkan|samakan|ketatkan|longgarkan)\w*", re.I)
_CHITCHAT = re.compile(
    r"^\W*(?:(?:ok(?:e|ay)?|siap|sip|mantap|bagus|baik|good|nice|keren|terima\s*kasih|makasih|thanks?|thx|"
    r"halo|hai|hi|hello|ya|iya|yes|y|sudah|cukup|mantul|wah|hmm+|test|tes|ping|banget|sekali|"
    r"sangat|deh|dong|kok|lah|nih|tuh|ini|itu|dan|atau|yang)\b\W*)+$", re.I)
PESAN_TIDAK_DIPETAKAN = ("Instruksi belum dapat dipetakan ke bagian tertentu. Sebutkan butir, bab, atau subbab "
                         "(mis. \"perjelas subbab II.3\", \"ganti pengawas pekerjaan menjadi Kepala Terminal\", "
                         "atau \"ubah bobot evaluasi teknis menjadi ...\").")


def _bermakna(instruksi: str) -> bool:
    """Saring pujian/obrolan/teks acak sebelum memanggil pemilih LLM: harus ada kata kerja perubahan atau cukup panjang."""
    if _CHITCHAT.match(instruksi):
        return False
    return bool(_INTENT.search(instruksi)) or len(re.findall(r"[a-zA-Z0-9]+", instruksi)) >= 4


def _tokens(text: str) -> set[str]:
    out = set()
    for w in re.findall(r"[a-z0-9]+", text.casefold()):
        if w.endswith("nya") and len(w) > 5:
            w = w[:-3]
        if w not in _STOP:
            out.add(w)
    return out


def _units(content: dict) -> list[dict]:
    units = [{"id": f"ketentuan:{r['no']}", "unit": "ketentuan", "no": r["no"], "judul": r["label"]}
             for r in content.get("ketentuan", [])]
    units += [{"id": f"subbab:{s['nomor']}", "unit": "subbab", "nomor": s["nomor"], "judul": s["judul"]}
              for s in content.get("lampiran_ii", {}).get("subbab", [])]
    units += [{"id": f"lampiran_i:{s['nomor']}", "unit": "lampiran_i_bagian", "nomor": s["nomor"], "judul": s["judul"]}
              for s in content.get("lampiran_i", [])]
    units += [{"id": "kualifikasi", "unit": "kualifikasi", "judul": "Persyaratan Kualifikasi Khusus"},
              {"id": "evaluasi", "unit": "evaluasi", "judul": "Persyaratan Evaluasi Teknis"},
              {"id": "cover", "unit": "cover", "judul": "Cover, KBUP, dan KBLI"},
              {"id": "tabel_teknis", "unit": "tabel_teknis",
               "judul": "Tabel Teknis Lampiran II (Personil Inti, Milestone Jadwal, Spesifikasi/ABL, Daftar Gambar)"},
              {"id": "lampiran_iii", "unit": "lampiran_iii",
               "judul": "Lampiran III: Struktur Bill of Quantity (BoQ — Tanpa Harga)"}]
    return units


def resolve_targets(instruksi: str, content: dict) -> list[dict]:
    """Petakan instruksi ke unit yang diubah. Aturan eksplisit dulu; LLM hanya bila aturan tidak menemukan apa pun."""
    units = _units(content)
    by_id = {u["id"]: u for u in units}
    low = instruksi.casefold()
    found: list[dict] = []

    def add(uid: str):
        if uid in by_id and by_id[uid] not in found:
            found.append(by_id[uid])

    for m in re.finditer(r"\b(i{1,2})\.(\d{1,2})\b", low):  # nomor subbab eksplisit: "II.3", "I.2"
        add(("subbab:" if m.group(1) == "ii" else "lampiran_i:") + f"{m.group(1).upper()}.{m.group(2)}")
    if found:
        return found
    words = _tokens(instruksi)
    best, best_len = [], 0
    for u in units:
        if u["unit"] not in ("ketentuan", "subbab", "lampiran_i_bagian"):
            continue
        t = _tokens(u["judul"])
        if t and t <= words and len(t) >= 2 or (len(t) == 1 and t <= words and u["unit"] == "ketentuan"):
            if len(t) > best_len:
                best, best_len = [u], len(t)
            elif len(t) == best_len:
                best.append(u)
    if best:
        return best[:1] if all(b["unit"] == "ketentuan" for b in best) else best[:2]
    chapter_words = (
        ("kualifikasi", "kualifikasi"),
        ("evaluasi", "evaluasi"),
        ("bobot", "evaluasi"),
        ("kbup", "cover"),
        ("kbli", "cover"),
        ("boq", "lampiran_iii"),
        ("bill of quantity", "lampiran_iii"),
        ("lampiran iii", "lampiran_iii"),
        ("lampiran 3", "lampiran_iii"),
        ("personil inti", "tabel_teknis"),
        ("personel inti", "tabel_teknis"),
        ("approved brand", "tabel_teknis"),
        ("abl", "tabel_teknis"),
        ("milestone", "tabel_teknis"),
        ("daftar gambar", "tabel_teknis"),
    )
    for word, uid in chapter_words:
        matched = (re.search(rf"\b{re.escape(word)}(?:nya)?\b", low) is not None
                   if len(word) <= 3 else word in low)
        if matched:
            add(uid)
    if found:
        return found
    # Terakhir: LLM memilih dari daftar unit (tanpa isi, hanya id dan judul); boleh menjawab "tidak ada".
    if not _bermakna(instruksi):
        return []
    listing = "\n".join(f"{u['id']}: {u['judul']}" for u in units)
    data = llm.parse_json(llm.complete(
        f"Instruksi revisi pengguna: {instruksi}\n\nDaftar bagian dokumen (id: judul):\n{listing}\n\n"
        "Pilih paling banyak 3 id bagian yang HARUS diubah. Jika instruksi bukan permintaan perubahan dokumen "
        "(pujian, ucapan terima kasih, obrolan, teks tidak bermakna) atau Anda tidak yakin bagian mana yang dimaksud, "
        'jawab tidak ada. Balas JSON saja: {"targets":["id"]} atau {"targets":[]}',
        temperature=0, timeout=40))
    if isinstance(data, dict) and isinstance(data.get("targets"), list) and len(data["targets"]) <= 3:
        for uid in data["targets"]:
            if isinstance(uid, str):
                add(uid.strip())
    return found


def _replacement(instruksi: str) -> str | None:
    m = next((x for x in (r.search(instruksi) for r in _REPLACE) if x), None)
    if not m:
        return None
    value = m.group("value").strip().strip("\"'“”").strip().rstrip(".").strip()
    return value or None


def _rewrite_butir(ctx: Ctx, row: dict, instruksi: str) -> str | None:
    answer = llm.complete(
        f"Judul pengadaan: {ctx.judul}\nButir RKS: {row['label']}\nIsi saat ini: {row['isi']}\n\n"
        f"Instruksi revisi: {instruksi}\n\nTulis ulang isi butir ini sesuai instruksi, satu paragraf polos, "
        "tanpa markdown. Jangan mengarang angka/nama yang tidak diberikan; gunakan [placeholder] bila perlu. "
        "Balas hanya isi butir.", system=chapters.SYSTEM, temperature=0.2, timeout=60)
    text = chapters.clean(answer).replace("\n", " ") if answer else ""
    return text if len(text) >= 5 else None


def _apply(ctx: Ctx, content: dict, target: dict, instruksi: str) -> bool:
    """Ubah satu unit di ``content`` (sudah salinan). True bila isinya berubah."""
    unit = target["unit"]
    if unit == "ketentuan":
        row = next(r for r in content["ketentuan"] if r["no"] == target["no"])
        if row["label"] in LOCKED_LABELS:
            raise ValueError(f"Butir \"{row['label']}\" ditetapkan pada form awal dan tidak diubah lewat revisi. "
                             "Buat RKS baru bila perlu mengubahnya.")
        new = _replacement(instruksi) if re.search(r"\b(ganti|ubah)", instruksi, re.I) else None
        if new is None:
            new = _rewrite_butir(ctx, row, instruksi)
        if new is None:
            raise ValueError("Layanan AI tidak tersedia untuk menulis ulang butir ini; coba lagi atau gunakan "
                             "format \"ganti <butir> menjadi <nilai>\".")
        changed = new != row["isi"]
        row["isi"] = new
        if row["label"] == "Jangka Waktu Pelaksanaan":
            m = re.search(r"(\d{2,4})\s*(?:\([^)]*\)\s*)?hari", new, re.I)
            content.setdefault("_jangka", None)
            content["_jangka"] = int(m.group(1)) if m else None
        return changed
    if unit == "subbab":
        sub = next(s for s in content["lampiran_ii"]["subbab"] if s["nomor"] == target["nomor"])
        text, source = chapters.gen_subbab(ctx, "", sub["nomor"], sub["judul"], instruksi, current=sub["isi"])
        if source != "llm":
            raise ValueError("Layanan AI tidak tersedia untuk merevisi subbab ini; coba lagi.")
        changed = normalize_text(text) != normalize_text(sub["isi"])
        sub["isi"], sub["sumber"] = text, "llm"
        return changed
    if unit == "lampiran_i_bagian":
        part = next(s for s in content["lampiran_i"] if s["nomor"] == target["nomor"])
        answer = llm.complete(
            f"Judul pengadaan: {ctx.judul}\nBagian: {part['nomor']} {part['judul']}\nIsi saat ini:\n{part['isi']}\n\n"
            f"Instruksi revisi: {instruksi}\nTulis ulang isi bagian ini, teks polos satu paragraf/butir per baris, "
            "placeholder [..] untuk data yang tidak diketahui. Balas hanya isinya.",
            system=chapters.SYSTEM, temperature=0.2, timeout=90)
        text = chapters.clean(answer) if answer else ""
        if len(text.split()) < 15:
            raise ValueError("Layanan AI tidak tersedia untuk merevisi bagian ini; coba lagi.")
        changed = text != normalize_text(part["isi"])
        part["isi"] = text
        return changed
    if unit == "tabel_teknis":
        lampiran_ii = content.setdefault("lampiran_ii", {})
        current_tt = lampiran_ii.get("tabel_teknis") or baseline_tabel_teknis(ctx)
        new, source = chapters.gen_tabel_teknis(ctx, instruksi, current_tt)
        if source != "llm":
            raise ValueError("Layanan AI tidak tersedia untuk merevisi tabel teknis ini; coba lagi.")
        changed = new != lampiran_ii.get("tabel_teknis")
        lampiran_ii["tabel_teknis"] = new
        return changed
    if unit == "lampiran_iii":
        current_l3 = content.get("lampiran_iii") or baseline_lampiran_iii(ctx)
        new, source = chapters.gen_lampiran_iii(ctx, instruksi, current_l3)
        if source != "llm":
            raise ValueError("Layanan AI tidak tersedia untuk merevisi Lampiran III (BoQ) ini; coba lagi.")
        changed = new != content.get("lampiran_iii")
        content["lampiran_iii"] = new
        return changed
    generators = {"kualifikasi": chapters.gen_kualifikasi, "evaluasi": chapters.gen_evaluasi, "cover": chapters.gen_cover}
    new, source = generators[unit](ctx, instruksi, content[unit])
    if source != "llm":
        raise ValueError("Layanan AI tidak tersedia untuk merevisi bab ini; coba lagi.")
    changed = new != content[unit]
    content[unit] = new
    if unit == "cover":
        content[unit]["judul"] = ctx.judul
    return changed


def revise_rks(artifact_id: str, instruksi: str, *, output_dir: Path = OUTPUT_DIR,
               render_preview: bool = True) -> dict:
    instruksi = (instruksi or "").strip()
    if len(instruksi) < 4:
        raise ValueError(PESAN_TIDAK_DIPETAKAN)
    old = get_document(artifact_id, output_dir)
    if old.get("status") == "gagal" or "content" not in old or "compose" not in old:
        raise ValueError("RKS ini dibuat dengan alur lama dan tidak mendukung revisi per bab. Susun ulang lewat form.")
    jobs.report_progress("Menentukan bagian yang perlu direvisi", 10)
    content = copy.deepcopy(old["content"])
    targets = resolve_targets(instruksi, content)
    if not targets:
        raise ValueError(PESAN_TIDAK_DIPETAKAN)
    meta_in = old["compose"]
    ctx_file = output_dir / artifact_id / "context.json"
    ctx_data = json.loads(ctx_file.read_text(encoding="utf-8")) if ctx_file.is_file() else {}
    refs = chapters.normalize_refs(ctx_data.get("refs", {}))
    ctx = Ctx(meta_in["judul"], meta_in["kualifikasi_csms"], meta_in["golongan_usaha"], meta_in["jenis_pengadaan"],
              meta_in.get("jangka_waktu_hari"), refs, sub_jenis=ctx_data.get("sub_jenis") or None)
    changed_labels = []
    for i, target in enumerate(targets, 1):
        jobs.report_progress(f"Merevisi {target['judul']} ({i}/{len(targets)})", 15 + 65 * i / len(targets))
        if _apply(ctx, content, target, instruksi):
            changed_labels.append(target["id"])
    if not changed_labels:
        raise ValueError("Revisi tidak menghasilkan perubahan pada bagian yang dituju.")
    jangka = content.pop("_jangka", ...) if "_jangka" in content else ...
    meta = dict(meta_in)
    if jangka is not ...:
        meta["jangka_waktu_hari"] = jangka
    meta["evidence"] = old.get("evidence", [])
    jobs.report_progress("Menyimpan versi baru dan membuat preview", 88)
    new_id = uuid4().hex
    folder = output_dir / new_id
    folder.mkdir(parents=True)
    if ctx_file.is_file():
        shutil.copyfile(ctx_file, folder / "context.json")
    versi = int(old.get("versi", 1)) + 1
    riwayat = list(old.get("riwayat") or [{"versi": 1, "artifact_id": artifact_id, "dibuat": old.get("created_at"),
                                           "instruksi": None, "bagian_diubah": ["semua"]}])
    riwayat.append({"versi": versi, "artifact_id": new_id, "dibuat": _now(), "instruksi": instruksi,
                    "bagian_diubah": changed_labels})
    extra = {
        "versi": versi, "parent_artifact_id": artifact_id,
        "root_artifact_id": old.get("root_artifact_id") or artifact_id, "riwayat": riwayat,
        "bab_status": old.get("bab_status", []), "bagian_diubah": changed_labels}
    if old.get("label_sumber"):
        extra["label_sumber"] = old["label_sumber"]
    manifest = write_artifact(content, meta, folder, new_id, render_preview=render_preview, extra=extra)
    manifest["message"] = f"Versi {versi} dibuat. Bagian yang berubah: {', '.join(changed_labels)}."
    (folder / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    archive.save_folder(folder)  # simpan ulang: manifest berubah setelah write_artifact
    jobs.report_progress("Selesai", 100)
    return manifest
