# K08 Milestone 2: RAG Aturan IRONMAN

Proyek IF4070 Representasi Pengetahuan dan Penalaran ini menjawab pertanyaan tentang aturan lomba triathlon IRONMAN menggunakan retrieval-augmented generation (RAG). Pengetahuan berasal dari dokumen dan daftar aturan Milestone 1 Kelompok 08. 

## Sistem

- **Model bahasa:** `qwen3:4b-instruct-2507-q4_K_M` (Qwen3 4B), dijalankan secara lokal melalui Ollama.
- **Model embedding:** `bge-m3`, dijalankan melalui Ollama.
- **Retrieval:** hybrid dense similarity dan BM25, digabung dengan Reciprocal Rank Fusion; secara default mengambil 5 chunk.
- **Konfigurasi:** temperature 0, context window 8192, dan batas keluaran 1024 token. Konfigurasi berada di `src/config.py`.
- **Sumber:** aturan kompetisi IRONMAN 2023 (S1), house rules kelompok (S2), dan daftar aturan final (S3).

Korpus disimpan dalam `data/chunks.jsonl`, satu objek JSON per baris dengan ID, sumber, dan teks. Jawaban RAG berbentuk JSON yang memuat jawaban, status abstain, sitasi, langkah penalaran, dan chunk yang terambil. Sistem meminta model menjawab berdasarkan konteks.

## Persiapan

1. Pasang Python 3.10 atau lebih baru dan [Ollama](https://ollama.com/download).
2. Pastikan Ollama berjalan, lalu unduh model:

   ```bash
   ollama pull qwen3:4b-instruct-2507-q4_K_M
   ollama pull bge-m3
   ```

   Jika layanan Ollama belum berjalan, jalankan `ollama serve` di terminal terpisah.
3. Dari direktori proyek, buat virtual environment dan pasang dependensi:

   ```bash
   python -m venv .venv
   ```

   Aktifkan dengan `.venv\Scripts\activate` di Windows atau `source .venv/bin/activate` di macOS/Linux, lalu jalankan:

   ```bash
   pip install -r requirements.txt
   ```


## Menjalankan sistem

`data/chunks.jsonl` sudah tersedia. Untuk membangun ulang korpus dari `data/sumber/`:

```bash
python src/korpus.py
```

Jalankan pertanyaan dengan atau tanpa retrieval, atau kecualikan chunk untuk uji faithfulness:

```bash
python src/ask.py "Atlet yang menerima kartu merah mendapat konsekuensi apa?"
python src/ask.py "Atlet yang menerima kartu merah mendapat konsekuensi apa?" --tanpa-retrieval
python src/ask.py "Atlet yang menerima kartu merah mendapat konsekuensi apa?" --kecualikan S3_c02
```

Dengan retrieval, keluaran mencakup `jawaban`, `abstain`, `sitasi`, `langkah_penalaran`, dan `chunk_terambil`. Jika bukti dianggap tidak cukup, sistem dapat abstain. Tanpa retrieval, keluaran hanya memuat pertanyaan dan jawaban.

## Evaluasi

- `eval/pertanyaan.json` berisi pertanyaan CQ, parafrase, twist, tak terjawab, dan multi-sumber.
- `python src/evaluasi.py` menjalankan seluruh pertanyaan dengan dan tanpa retrieval dan menulis `eval/hasil_evaluasi.json`. Nilai benar/salah dan kategori kesalahan diisi secara manual; nilai yang sudah ada dipertahankan saat dijalankan ulang, sehingga perlu diperiksa kembali jika keluaran berubah.
- `python src/faithfulness.py` menjalankan ulang jawaban RAG yang dinilai benar dengan semua chunk sitasinya dikecualikan, lalu menyimpan hasil di `eval/faithfulness.json`.
- `python src/ringkasan.py` menampilkan tabel akurasi dan ringkasan kategori kesalahan berdasarkan penilaian di `eval/hasil_evaluasi.json`.
- `python src/uji_retrieval.py --detail` mengukur apakah chunk S3 untuk aturan terkait terambil.

## Struktur

```text
data/sumber/          dokumen sumber S1, S2, dan S3
data/chunks.jsonl     korpus hasil chunking
eval/                 pertanyaan dan hasil eksperimen
src/                  kode korpus, RAG, antarmuka, dan evaluasi
doc/                  tempat laporan
contoh/               contoh format chunk dari starter kit
```

## Identitas dan video

| | |
| --- | --- |
| Kelompok | 08 |
| Anggota | Wardatul Khoiroh (13523001)<br> Henry Filberto Shenelo (13523108)<br> Mahesa Fadhillah Andre (13523140) |
| Video | https://drive.google.com/file/d/11usO5TyZOWC8NNvqCvbKpOMP5XN9X_bb/view?usp=drive_link |