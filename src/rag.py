import hashlib
import json
import math
import re
from collections import Counter

import config
import llm

# Retrieval hybrid: dense (bge-m3) + BM25, digabung dengan Reciprocal Rank Fusion.
RRF_K = 60
BOBOT_DENSE = 1.0
BOBOT_BM25 = 1.0
BM25_K1 = 1.5
BM25_B = 0.75

POLA_TOKEN = re.compile(r"[0-9a-zA-ZÀ-ɏ]+(?:[.,][0-9]+)?")


def _token(teks):
    return [t.lower() for t in POLA_TOKEN.findall(teks)]


def _hash(teks):
    return hashlib.sha1(f"{config.MODEL_EMBEDDING}\n{teks}".encode("utf-8")).hexdigest()


def _path_cache():
    nama = re.sub(r"[^0-9a-zA-Z]+", "_", config.MODEL_EMBEDDING)
    return config.PATH_INDEKS / f"embedding_{nama}.json"


def _muat_cache():
    path = _path_cache()
    if path.exists():
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    return {}


def _simpan_cache(cache):
    path = _path_cache()
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(cache, f)


# Embedding chunk dengan cache di indeks/ (kunci = hash model + teks).
def embedding_chunk(chunks):
    cache = _muat_cache()
    kurang = [c for c in chunks if _hash(c["teks"]) not in cache]
    for i in range(0, len(kurang), 16):
        batch = kurang[i:i + 16]
        for c, v in zip(batch, llm.embed([c["teks"] for c in batch])):
            cache[_hash(c["teks"])] = v
    if kurang:
        _simpan_cache(cache)
    return [cache[_hash(c["teks"])] for c in chunks]


def _cosine(a, b):
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    return dot / (na * nb) if na and nb else 0.0


def _skor_bm25(token_q, daftar_token):
    n = len(daftar_token)
    rata = sum(len(t) for t in daftar_token) / n if n else 0
    df = Counter()
    for t in daftar_token:
        df.update(set(t))
    skor = []
    for t in daftar_token:
        tf = Counter(t)
        s = 0.0
        for q in set(token_q):
            if q not in tf:
                continue
            idf = math.log(1 + (n - df[q] + 0.5) / (df[q] + 0.5))
            s += idf * tf[q] * (BM25_K1 + 1) / (tf[q] + BM25_K1 * (1 - BM25_B + BM25_B * len(t) / rata))
        skor.append(s)
    return skor


def _peringkat(skor):
    urutan = sorted(range(len(skor)), key=lambda i: -skor[i])
    return {i: r for r, i in enumerate(urutan, start=1)}


# List (skor_rrf, skor_dense, chunk) terurut menurun.
def skor_retrieval(pertanyaan, chunks):
    if not chunks:
        return []
    v_q = llm.embed(pertanyaan)[0]
    dense = [_cosine(v_q, v) for v in embedding_chunk(chunks)]
    bm25 = _skor_bm25(_token(pertanyaan), [_token(c["teks"]) for c in chunks])
    r_dense, r_bm25 = _peringkat(dense), _peringkat(bm25)
    hasil = []
    for i, c in enumerate(chunks):
        rrf = BOBOT_DENSE / (RRF_K + r_dense[i])
        if bm25[i] > 0:
            rrf += BOBOT_BM25 / (RRF_K + r_bm25[i])
        hasil.append((rrf, dense[i], c))
    hasil.sort(key=lambda x: (-x[0], x[2]["id"]))
    return hasil


# Ambil k chunk paling relevan, terurut dari yang paling relevan.
def ambil_chunk(pertanyaan, chunks, k=config.JUMLAH_CHUNK):
    return [c for _, _, c in skor_retrieval(pertanyaan, chunks)[:k]]


ATURAN_VALID = {f"R{i}" for i in range(1, 30)}
POLA_ATURAN = re.compile(r"^\s*[Rr]\s*0*(\d+)\s*$")

PROMPT_SISTEM = """Kamu adalah asisten tanya jawab aturan lomba triathlon IRONMAN untuk Kelompok K08.
Jawab HANYA berdasarkan KONTEKS yang diberikan. Jangan memakai pengetahuan umum di luar konteks.

Tentang konteks:
- Setiap potongan konteks diawali ID dalam kurung siku, misalnya [S1_c22].
- S1 = 2023 IRONMAN Competition Rules (bahasa Inggris).
- S2 = house rules Kelompok K08. Jika S2 berbeda atau lebih spesifik daripada S1 atau pengetahuan umum, S2 yang berlaku.
- S3 = daftar aturan final kelompok, setiap aturan punya ID R1 sampai R29.

Cara menjawab:
1. Pertama, putuskan apakah konteks memuat aturan atau fakta yang cukup untuk menjawab. Jika TIDAK (misalnya pertanyaan tentang biaya, jadwal, lokasi, atau hal lain yang tidak dibahas konteks), jangan menebak: isi "abstain" dengan true, isi "jawaban" dengan alasan singkat, dan kosongkan "sitasi" serta "langkah_penalaran". Jawaban seperti "tidak ada informasi" WAJIB memakai "abstain": true.
2. Jika cukup, terapkan aturan langkah demi langkah. Baca SELURUH kalimat aturan, termasuk frasa yang memperluas atau membatasi aturan seperti "begitu juga", "kecuali", "tetap", "tidak dihitung", dan sebutkan SEMUA pihak yang terkena aturan. Hitung angka dengan teliti (jumlah kartu, usia, durasi, suhu) dan perhatikan pengecualian serta prioritas aturan.
3. Setiap langkah penalaran berisi satu klaim singkat, ID chunk konteks yang mendukung klaim tersebut, dan ID aturan (R1 sampai R29) jika klaim menerapkan aturan dari daftar aturan; jika tidak ada aturan yang sesuai, isi aturan dengan null.
4. Hanya pakai ID chunk yang benar-benar ada di konteks dan benar-benar mendukung klaim. Jangan mengarang ID chunk atau ID aturan.
5. Tulis jawaban, klaim, dan alasan dalam bahasa Indonesia. Jawaban akhir singkat dan langsung menjawab pertanyaan.
6. Setiap klaim maksimal dua kalimat dan hanya berisi fakta atau kesimpulan, bukan proses berpikir. Jangan menulis keraguan, koreksi diri, atau catatan di dalam JSON.
7. Tulis "langkah_penalaran" LEBIH DULU, baru "jawaban". Isi "jawaban" harus sama persis dengan kesimpulan akhir pada langkah_penalaran dan tidak boleh bertentangan dengan langkah mana pun.

Keluarkan HANYA JSON dengan format berikut:
{
  "abstain": false,
  "langkah_penalaran": [
    {"klaim": "fakta atau kesimpulan antara", "sitasi": ["S3_c07"], "aturan": "R7"},
    {"klaim": "kesimpulan akhir", "sitasi": ["S1_c29"], "aturan": null}
  ],
  "jawaban": "jawaban singkat yang sama dengan kesimpulan akhir langkah_penalaran",
  "sitasi": ["S3_c07", "S1_c29"]
}"""

TEMPLATE_PENGGUNA = """KONTEKS:
{konteks}

PERTANYAAN: {pertanyaan}

Jawab dalam format JSON yang diminta."""

ALASAN_ABSTAIN_BAWAAN = "Korpus tidak memuat bukti yang cukup untuk menjawab pertanyaan ini."

# Jawaban "tidak ada informasi" dianggap abstain walau model lupa mengisi abstain.
POLA_TIDAK_ADA_INFO = re.compile(
    r"\b(tidak|tak|belum)\s+(ada|terdapat|disebutkan|dijelaskan|dibahas|ditemukan|memuat|tersedia)\s+"
    r"(informasi|keterangan|data)\b"
    r"|\b(informasi|keterangan|konteks|korpus)\b.{0,40}\b(tidak|tak)\s+(ada|cukup|tersedia|memuat|menyebutkan|membahas)\b",
    re.IGNORECASE,
)


def susun_konteks(chunk_terambil):
    return "\n\n".join(f"[{c['id']}] {c['teks']}" for c in chunk_terambil)


def _parse_json(teks):
    try:
        return json.loads(teks)
    except (json.JSONDecodeError, TypeError):
        m = re.search(r"\{.*\}", teks or "", flags=re.DOTALL)
        if m:
            try:
                return json.loads(m.group(0))
            except json.JSONDecodeError:
                pass
    return None


# Normalisasi ID aturan ke R1-R29, selain itu None.
def _normalisasi_aturan(nilai):
    if not isinstance(nilai, str):
        return None
    m = POLA_ATURAN.match(nilai)
    if not m:
        return None
    rid = f"R{int(m.group(1))}"
    return rid if rid in ATURAN_VALID else None


def _sebagai_bool(nilai):
    if isinstance(nilai, bool):
        return nilai
    if isinstance(nilai, str):
        return nilai.strip().lower() in ("true", "ya", "yes", "1")
    return bool(nilai)


# Validasi sitasi dan ID aturan; jawaban tanpa sitasi valid menjadi abstain.
def validasi_jawaban(data, chunk_terambil):
    if not isinstance(data, dict):
        return {"jawaban": ALASAN_ABSTAIN_BAWAAN, "abstain": True, "sitasi": [], "langkah_penalaran": []}

    id_terambil = {c["id"] for c in chunk_terambil}
    jawaban = data.get("jawaban")
    jawaban = jawaban.strip() if isinstance(jawaban, str) else ""

    if _sebagai_bool(data.get("abstain", False)) or POLA_TIDAK_ADA_INFO.search(jawaban):
        return {"jawaban": jawaban or ALASAN_ABSTAIN_BAWAAN, "abstain": True, "sitasi": [], "langkah_penalaran": []}

    langkah_bersih, sitasi = [], []
    langkah_mentah = data.get("langkah_penalaran")
    for langkah in langkah_mentah if isinstance(langkah_mentah, list) else []:
        if not isinstance(langkah, dict):
            continue
        klaim = langkah.get("klaim")
        if not isinstance(klaim, str) or not klaim.strip():
            continue
        sit = langkah.get("sitasi")
        sit = [sit] if isinstance(sit, str) else (sit if isinstance(sit, list) else [])
        sit_valid = []
        for s in sit:
            s = s.strip().strip("[]") if isinstance(s, str) else s
            if s in id_terambil and s not in sit_valid:
                sit_valid.append(s)
        if not sit_valid:
            continue
        langkah_bersih.append({"klaim": klaim.strip(), "sitasi": sit_valid, "aturan": _normalisasi_aturan(langkah.get("aturan"))})
        for s in sit_valid:
            if s not in sitasi:
                sitasi.append(s)

    if not sitasi or not jawaban:
        return {"jawaban": ALASAN_ABSTAIN_BAWAAN, "abstain": True, "sitasi": [], "langkah_penalaran": []}

    return {"jawaban": jawaban, "abstain": False, "sitasi": sitasi, "langkah_penalaran": langkah_bersih}


# Hasilkan jawaban, abstain, sitasi, dan langkah_penalaran dari chunk terambil.
def buat_jawaban(pertanyaan, chunk_terambil):
    if not chunk_terambil:
        return validasi_jawaban(None, chunk_terambil)
    pesan = TEMPLATE_PENGGUNA.format(konteks=susun_konteks(chunk_terambil), pertanyaan=pertanyaan)
    keluaran = llm.chat(PROMPT_SISTEM, pesan, format_json=True)
    return validasi_jawaban(_parse_json(keluaran), chunk_terambil)


def jawab_tanpa_retrieval(pertanyaan):
    return llm.chat(
        "Jawab pertanyaan berikut dengan singkat dan jelas dalam bahasa Indonesia.",
        pertanyaan,
    )
