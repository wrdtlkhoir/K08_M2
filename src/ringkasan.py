"""Ringkasan hasil: tabel akurasi tiga sistem per jenis, jumlah kategori kesalahan, dan penanda otomatis.

Hanya membaca eval/hasil_evaluasi.json yang sudah dinilai manual (benar_rag, benar_tanpa_retrieval,
benar_prolog, kategori_kesalahan). Penanda otomatis hanya membantu menelusuri, bukan penilaian.
"""
import json
from collections import Counter, OrderedDict

import config

JENIS = ["cq", "parafrase", "twist", "tak_terjawab", "multi_sumber"]
KATEGORI = ["retrieval_gagal", "konteks_diabaikan", "penalaran_salah", "halusinasi", "gagal_abstain"]


def _skor(daftar, kolom):
    nilai = [h.get(kolom) for h in daftar]
    if all(v is None for v in nilai):
        return "-"
    return f"{sum(1 for v in nilai if v is True)}/{len(nilai)}"


def tabel_akurasi(hasil):
    baris = []
    for jenis in JENIS + ["total"]:
        d = hasil if jenis == "total" else [h for h in hasil if h["jenis"] == jenis]
        prolog = [h for h in d if h["jenis"] in ("cq", "parafrase")]
        baris.append(OrderedDict(
            jenis=jenis, jumlah=len(d),
            prolog=_skor(prolog, "benar_prolog") if prolog else "Tidak diuji",
            tanpa_retrieval=_skor(d, "benar_tanpa_retrieval"),
            rag=_skor(d, "benar_rag"),
        ))
    return baris


def penanda_otomatis(h):
    """Petunjuk untuk analisis kesalahan RAG; keputusan akhir tetap manual."""
    rag = h["rag"]
    petunjuk = []
    terambil = set(rag["chunk_terambil"])
    butuh = {f"S3_c{int(a[1:]):02d}" for a in h["aturan_terkait"]}
    hilang = sorted(butuh - terambil)
    if hilang:
        petunjuk.append(f"chunk aturan S3 tidak terambil: {hilang}")
    if h["jenis"] == "tak_terjawab" and not rag["abstain"]:
        petunjuk.append("menjawab padahal seharusnya abstain (gagal_abstain)")
    if h["jenis"] != "tak_terjawab" and rag["abstain"]:
        petunjuk.append("abstain padahal seharusnya menjawab (gagal_abstain)")
    return petunjuk


def main():
    with open(config.PATH_HASIL, encoding="utf-8") as f:
        hasil = json.load(f)

    print("| Jenis | Jumlah | Prolog | Qwen tanpa retrieval | RAG |")
    print("|---|---|---|---|---|")
    for b in tabel_akurasi(hasil):
        print(f"| {b['jenis']} | {b['jumlah']} | {b['prolog']} | {b['tanpa_retrieval']} | {b['rag']} |")

    salah = [h for h in hasil if h.get("benar_rag") is False]
    print(f"\nJawaban RAG salah: {len(salah)}")
    hitung = Counter(h.get("kategori_kesalahan") or "belum_dikategorikan" for h in salah)
    for k in KATEGORI + ["belum_dikategorikan"]:
        ids = [h["id"] for h in salah if (h.get("kategori_kesalahan") or "belum_dikategorikan") == k]
        if hitung.get(k) or k in KATEGORI:
            print(f"- {k}: {hitung.get(k, 0)} {ids}")

    print("\nPenanda otomatis untuk jawaban RAG salah:")
    for h in salah:
        print(f"- {h['id']}: {penanda_otomatis(h) or 'tidak ada penanda'}")


if __name__ == "__main__":
    main()
