import json
import sys

import config
import korpus
from ask import jalankan

JENIS_VALID = {"cq", "parafrase", "twist", "tak_terjawab", "multi_sumber"}
KOLOM_WAJIB = ("id", "jenis", "pertanyaan", "jawaban_benar", "aturan_terkait", "sumber_terkait")


def muat_pertanyaan(path=config.PATH_PERTANYAAN):
    with open(path, encoding="utf-8") as f:
        daftar = json.load(f)
    ids = set()
    for i, q in enumerate(daftar):
        for kolom in KOLOM_WAJIB:
            if kolom not in q:
                raise ValueError(f"Pertanyaan ke-{i} tidak memiliki kolom '{kolom}'")
        if q["jenis"] not in JENIS_VALID:
            raise ValueError(f"Pertanyaan {q['id']} memiliki jenis '{q['jenis']}' yang tidak valid")
        if q["id"] in ids:
            raise ValueError(f"ID pertanyaan '{q['id']}' muncul lebih dari sekali")
        ids.add(q["id"])
    return daftar


def muat_hasil_lama(path=config.PATH_HASIL):
    if not path.exists():
        return {}
    with open(path, encoding="utf-8") as f:
        return {h["id"]: h for h in json.load(f)}


def main():
    daftar = muat_pertanyaan()
    chunks = korpus.muat_chunk()
    hasil_lama = muat_hasil_lama()
    hasil = []

    for q in daftar:
        print(f"Menjalankan {q['id']}", file=sys.stderr)
        keluaran_rag, peringatan = jalankan(q["pertanyaan"], chunks=chunks)
        keluaran_tanpa, _ = jalankan(q["pertanyaan"], tanpa_retrieval=True)
        lama = hasil_lama.get(q["id"], {})
        hasil.append({
            **q,
            "rag": keluaran_rag,
            "peringatan_rag": peringatan,
            "tanpa_retrieval": keluaran_tanpa["jawaban"],
            "benar_rag": lama.get("benar_rag"),
            "benar_tanpa_retrieval": lama.get("benar_tanpa_retrieval"),
            "kategori_kesalahan": lama.get("kategori_kesalahan"),
            "catatan": lama.get("catatan"),
            # Hasil Prolog (cq dan parafrase), diisi manual
            "kueri_prolog": lama.get("kueri_prolog"),
            "hasil_prolog": lama.get("hasil_prolog"),
            "benar_prolog": lama.get("benar_prolog"),
        })

    with open(config.PATH_HASIL, "w", encoding="utf-8") as f:
        json.dump(hasil, f, ensure_ascii=False, indent=2)
    print(f"Hasil disimpan ke {config.PATH_HASIL}. Isi kolom benar_rag, benar_tanpa_retrieval, "
          "dan kategori_kesalahan secara manual.", file=sys.stderr)


if __name__ == "__main__":
    main()
