"""Ekstraktor field bersama untuk Tender dan Amandemen (kontrak-02).

Modul:
- schema: FieldSpec, status, bentuk hasil field (terkunci).
- pages: baca dokumen per halaman, tandai halaman scan.
- verify: normalisasi teks dan verifikasi kutipan.
- llm: pemanggilan LLM ekstraksi (EXTRACT_LLM_MODEL).
- engine: penggabungan kandidat dan pengisian celah oleh LLM.
- upload: validasi unggahan dan ekstraksi ZIP yang aman.
- skor: kunci jawaban contoh klien dan skor akurasi (terkunci).
"""
