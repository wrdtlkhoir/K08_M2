"""Uji faithfulness: jalankan ulang jawaban RAG yang benar dengan seluruh chunk sitasinya dikecualikan.

Jika jawaban berubah atau sistem abstain, sitasi tersebut memang dipakai. Jika jawaban tetap sama,
sitasi patut dicurigai hanya tempelan (atau model sudah tahu dari pengetahuan umum).

Penentuan akhir `sitasi_terbukti_dipakai` dilakukan manual oleh kelompok. Skrip hanya mengisi
`usulan_otomatis`; nilai manual yang sudah ada di eval/faithfulness.json dipertahankan.
"""
import argparse
import json
import re
import sys

import config
import korpus
from ask import jalankan


def _normal(teks):
    return re.sub(r"[\W_]+", " ", teks.lower()).strip()


def _usulan(awal, setelah):
    if setelah["abstain"]:
        return True
    if _normal(awal["jawaban"]) == _normal(setelah["jawaban"]):
        return False
    return "cek_manual"


def _muat(path):
    if not path.exists():
        return {}
    with open(path, encoding="utf-8") as f:
        return {h["id"]: h for h in json.load(f)}


def pilih_kandidat(hasil, ids, tanpa_syarat_benar):
    kandidat = []
    for h in hasil:
        rag = h["rag"]
        if ids and h["id"] not in ids:
            continue
        if not rag.get("sitasi") or rag.get("abstain"):
            continue
        if not tanpa_syarat_benar and h.get("benar_rag") is not True:
            continue
        kandidat.append(h)
    return kandidat


def main():
    parser = argparse.ArgumentParser(description="Uji faithfulness dengan --kecualikan")
    parser.add_argument("--ids", nargs="*", default=[], help="Batasi ke ID pertanyaan tertentu")
    parser.add_argument("--tanpa-syarat-benar", action="store_true",
                        help="Abaikan benar_rag (hanya untuk uji coba skrip, bukan untuk hasil laporan)")
    parser.add_argument("--keluaran", default=str(config.PATH_FAITHFULNESS))
    args = parser.parse_args()

    with open(config.PATH_HASIL, encoding="utf-8") as f:
        hasil = json.load(f)
    kandidat = pilih_kandidat(hasil, set(args.ids), args.tanpa_syarat_benar)
    if not kandidat:
        sys.exit("Tidak ada kandidat. Isi benar_rag=true di hasil_evaluasi.json terlebih dahulu.")
    if len(kandidat) < 10 and not args.ids:
        print(f"[PERINGATAN] Hanya {len(kandidat)} kandidat; spesifikasi meminta minimal 10.", file=sys.stderr)

    from pathlib import Path
    path_keluaran = Path(args.keluaran)
    lama = _muat(path_keluaran)
    chunks = korpus.muat_chunk()
    daftar = []

    for h in kandidat:
        awal = h["rag"]
        print(f"Menjalankan {h['id']} tanpa {awal['sitasi']}", file=sys.stderr)
        setelah, peringatan = jalankan(h["pertanyaan"], kecualikan=awal["sitasi"], chunks=chunks)
        daftar.append({
            "id": h["id"],
            "pertanyaan": h["pertanyaan"],
            "sitasi_awal": awal["sitasi"],
            "jawaban_awal": awal["jawaban"],
            "jawaban_setelah": setelah["jawaban"],
            "abstain_setelah": setelah["abstain"],
            "sitasi_setelah": setelah["sitasi"],
            "chunk_terambil_setelah": setelah["chunk_terambil"],
            "peringatan": peringatan,
            "usulan_otomatis": _usulan(awal, setelah),
            "sitasi_terbukti_dipakai": lama.get(h["id"], {}).get("sitasi_terbukti_dipakai"),
            "catatan": lama.get(h["id"], {}).get("catatan"),
        })

    # Gabungkan dengan hasil lama agar run bertahap (--ids) tidak saling menimpa.
    gabungan = {**lama, **{d["id"]: d for d in daftar}}
    with open(path_keluaran, "w", encoding="utf-8") as f:
        json.dump(sorted(gabungan.values(), key=lambda d: d["id"]), f, ensure_ascii=False, indent=2)

    n = len(daftar)
    ya = sum(1 for d in daftar if d["usulan_otomatis"] is True)
    sama = sum(1 for d in daftar if d["usulan_otomatis"] is False)
    cek = n - ya - sama
    print(f"Disimpan ke {path_keluaran}: {n} pertanyaan; usulan terbukti dipakai {ya}, "
          f"jawaban tetap sama {sama}, perlu dicek manual {cek}. "
          "Isi sitasi_terbukti_dipakai (true/false) secara manual.", file=sys.stderr)


if __name__ == "__main__":
    main()
