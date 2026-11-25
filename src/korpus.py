import json
import re
import sys
from pathlib import Path

import config

POLA_ID_CHUNK = re.compile(r"^S\d+_c\d+$")
POLA_KODE_SUMBER = re.compile(r"^(S\d+)_")

# Panjang maksimal chunk (karakter); section yang lebih panjang dipecah per butir.
MAKS_KARAKTER = 1200

# Header halaman, penanda lampiran, dan daftar isi S1 yang dibuang.
POLA_SAMPAH_S1 = [
    re.compile(r"^\d{4} Competition Rules – Page \d+$"),
    re.compile(r"^\[Appendix A Follows this Page\]$"),
    re.compile(r"…{3,}"),
    re.compile(r"^\d{4} COMPETITION RULES( TABLE OF CONTENTS)?$"),
]
POLA_ARTICLE = re.compile(r"^Article ([IVX]+)\.\s+(.*)$")
POLA_SECTION = re.compile(r"^Section (\d+\.\d+)\s+(.*)$")
POLA_APPENDIX = re.compile(r"^APPENDIX A:\s*(.*)$")
POLA_SUBAPPENDIX = re.compile(r"^\**SUMMARY OF ")
POLA_BUTIR = re.compile(r"^\([a-z]{1,4}\)\s")


def _baca_pdf(path):
    from pypdf import PdfReader

    return "\n".join(halaman.extract_text() or "" for halaman in PdfReader(path).pages)


def _rapikan(baris):
    teks = " ".join(b.strip() for b in baris if b.strip())
    return re.sub(r"\s+", " ", teks).strip()


# Gabungkan unit berurutan hingga MAKS_KARAKTER, diawali judul section.
def _kemas(judul, unit):
    hasil, sekarang = [], ""
    for u in unit:
        if sekarang and len(sekarang) + len(u) + 1 > MAKS_KARAKTER:
            hasil.append(sekarang)
            sekarang = ""
        sekarang = f"{sekarang} {u}".strip()
    if sekarang:
        hasil.append(sekarang)
    return [f"[{judul}] {isi}" for isi in hasil]


# Pecah isi section per butir (a), (b), ...
def _pecah_unit(baris):
    unit, sekarang = [], []
    for b in baris:
        if POLA_BUTIR.match(b.strip()) and sekarang:
            unit.append(_rapikan(sekarang))
            sekarang = []
        sekarang.append(b)
    if sekarang:
        unit.append(_rapikan(sekarang))
    return [u for u in unit if u]


# S1: satu chunk per section, section panjang dipecah per butir.
def _chunk_s1(teks):
    baris_bersih = []
    for b in teks.splitlines():
        s = b.strip()
        if not s or any(p.search(s) for p in POLA_SAMPAH_S1):
            continue
        baris_bersih.append(s)

    blok = []
    article = ""
    judul, isi = None, []
    for s in baris_bersih:
        m_art, m_sec, m_app = POLA_ARTICLE.match(s), POLA_SECTION.match(s), POLA_APPENDIX.match(s)
        m_sub = POLA_SUBAPPENDIX.match(s) and judul and judul.startswith("Appendix A")
        if m_art or m_sec or m_app or m_sub:
            # Judul Article yang terpotong ke baris berikutnya
            if m_sec and judul == article and isi and len(" ".join(isi)) < 150:
                article = f"{article} {' '.join(isi)}"
                isi = []
            if judul and isi:
                blok.append((judul, isi))
            isi = []
            if m_art:
                article = f"Article {m_art.group(1)}. {m_art.group(2).strip()}"
                judul = article
            elif m_sec:
                judul = f"{article} – Section {m_sec.group(1)} {m_sec.group(2).strip()}"
            elif m_app:
                judul = f"Appendix A: {m_app.group(1).strip()}"
            else:
                judul = f"Appendix A: {s.strip('* ')}"
                isi = []
            continue
        if judul:
            isi.append(s)
    if judul and isi:
        blok.append((judul, isi))

    chunks = []
    for judul, isi in blok:
        # Tabel Appendix A tidak memakai butir, jadi dipecah per baris
        unit = isi if judul.startswith("Appendix A") else _pecah_unit(isi)
        chunks.extend(_kemas(f"S1 {judul}", unit))
    return chunks


# S2: satu chunk per aturan bernomor.
def _chunk_s2(teks):
    bagian, sekarang = [], []
    for b in teks.splitlines():
        s = b.strip()
        if re.match(r"^\d+\.\s+\S", s) and sekarang:
            bagian.append(_rapikan(sekarang))
            sekarang = []
        sekarang.append(s)
    if sekarang:
        bagian.append(_rapikan(sekarang))
    return [f"[S2 House Rules Kelompok K08] {_rapikan_tabel_s2(b)}" for b in bagian if b]


# Ubah baris tabel S2 menjadi kalimat, mis. "... = 17 jam (1020 menit), dipakai oleh R22".
def _rapikan_tabel_s2(teks):
    teks = teks.replace("Batas waktu Nilai Dalam menit Dipakai oleh ", "")
    return re.sub(
        r"((?:Cut-off|Lintasan)[^0-9]*?) (\d+ jam(?: \d+ menit)?) (\d+) (R\d+(?:, R\d+)*)",
        r"\1 = \2 (\3 menit), dipakai oleh \4;",
        teks,
    )


# S3: satu chunk per aturan, sehingga S3_cNN = RNN.
def _chunk_s3(teks):
    chunks = {}
    for b in teks.splitlines():
        m = re.match(r"^R(\d+)\.\s+(.*)$", b.strip())
        if m:
            chunks[int(m.group(1))] = f"[S3 Daftar Aturan K08] R{m.group(1)}. {m.group(2).strip()}"
    nomor = sorted(chunks)
    if nomor != list(range(1, len(nomor) + 1)):
        raise ValueError(f"Nomor aturan di S3 tidak berurutan: {nomor}")
    return [chunks[n] for n in nomor]


# Sumber tambahan (S4 dst.): per paragraf.
def _chunk_umum(teks):
    paragraf = [_rapikan(p.splitlines()) for p in re.split(r"\n\s*\n", teks)]
    return _kemas("Sumber tambahan", [p for p in paragraf if p])


def _baca_berkas(path):
    if path.suffix.lower() == ".pdf":
        return _baca_pdf(path)
    return path.read_text(encoding="utf-8")


# Baca data/sumber dan pecah menjadi chunk {id, sumber, teks} dengan ID stabil.
def bangun_chunk(path_sumber):
    path_sumber = Path(path_sumber)
    berkas = sorted(
        (p for p in path_sumber.iterdir() if p.is_file() and POLA_KODE_SUMBER.match(p.name)),
        key=lambda p: int(POLA_KODE_SUMBER.match(p.name).group(1)[1:]),
    )
    pemecah = {"S1": _chunk_s1, "S2": _chunk_s2, "S3": _chunk_s3}

    hasil = []
    for p in berkas:
        kode = POLA_KODE_SUMBER.match(p.name).group(1)
        teks_chunk = pemecah.get(kode, _chunk_umum)(_baca_berkas(p))
        for i, teks in enumerate(teks_chunk, start=1):
            hasil.append({"id": f"{kode}_c{i:02d}", "sumber": kode, "teks": teks})
    return hasil


def simpan_chunk(chunks, path=config.PATH_CHUNKS):
    validasi_chunk(chunks)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        for chunk in chunks:
            f.write(json.dumps(chunk, ensure_ascii=False) + "\n")


def muat_chunk(path=config.PATH_CHUNKS):
    if not path.exists():
        raise FileNotFoundError(f"{path} belum ada. Jalankan 'python src/korpus.py' terlebih dahulu.")
    with open(path, encoding="utf-8") as f:
        chunks = [json.loads(baris) for baris in f if baris.strip()]
    validasi_chunk(chunks)
    return chunks


def validasi_chunk(chunks):
    ids = set()
    for i, chunk in enumerate(chunks):
        for kolom in ("id", "sumber", "teks"):
            if kolom not in chunk:
                raise ValueError(f"Chunk ke-{i} tidak memiliki kolom '{kolom}'")
        if not POLA_ID_CHUNK.match(chunk["id"]):
            raise ValueError(f"ID chunk '{chunk['id']}' tidak sesuai format, contoh yang benar S1_c03")
        if not chunk["id"].startswith(chunk["sumber"] + "_"):
            raise ValueError(f"ID chunk '{chunk['id']}' tidak sesuai dengan sumber '{chunk['sumber']}'")
        if chunk["id"] in ids:
            raise ValueError(f"ID chunk '{chunk['id']}' muncul lebih dari sekali")
        ids.add(chunk["id"])


if __name__ == "__main__":
    chunks = bangun_chunk(config.PATH_SUMBER)
    simpan_chunk(chunks)
    print(f"{len(chunks)} chunk disimpan ke {config.PATH_CHUNKS}", file=sys.stderr)
