# Recall retrieval: apakah chunk S3 dari aturan_terkait ikut terambil di top-k.
import argparse
import json
import sys
from pathlib import Path

import config
import korpus
import rag


def id_s3(aturan):
    return f"S3_c{int(aturan[1:]):02d}"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("path", nargs="?", default=str(config.PATH_PERTANYAAN))
    parser.add_argument("--k", nargs="*", type=int, default=[3, 5, 8])
    parser.add_argument("--detail", action="store_true")
    args = parser.parse_args()

    with open(Path(args.path), encoding="utf-8") as f:
        daftar = json.load(f)
    chunks = korpus.muat_chunk()
    kmax = max(args.k)

    total = {k: [0, 0] for k in args.k}
    lengkap = {k: 0 for k in args.k}
    n_q = 0
    for q in daftar:
        aturan = q.get("aturan_terkait") or []
        if not aturan:
            continue
        n_q += 1
        urutan = [c["id"] for _, _, c in rag.skor_retrieval(q["pertanyaan"], chunks)[:kmax]]
        target = [id_s3(a) for a in aturan]
        for k in args.k:
            ketemu = [t for t in target if t in urutan[:k]]
            total[k][0] += len(ketemu)
            total[k][1] += len(target)
            lengkap[k] += len(ketemu) == len(target)
        if args.detail:
            print(f"{q['id']:4} {','.join(aturan):22} top{kmax}: {' '.join(urutan)}", file=sys.stderr)

    print(f"Pertanyaan dengan aturan_terkait: {n_q}")
    for k in args.k:
        d, b = total[k]
        print(f"k={k}: recall aturan {d}/{b} ({d / b:.0%}), pertanyaan lengkap {lengkap[k]}/{n_q}")


if __name__ == "__main__":
    main()
