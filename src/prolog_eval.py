"""Eksperimen 1 (sistem Prolog M1): jalankan pertanyaan cq + parafrase sebagai kueri classify/2.

Setiap pertanyaan diterjemahkan manual menjadi (1) daftar fakta triple yang sesuai
dengan skenario di teks pertanyaan dan (2) satu kueri utama classify(Individu, Kelas)
plus kueri tambahan opsional. Setiap pertanyaan dijalankan di proses swipl BARU
(state terisolasi; hanya kb.pl M1 yang dimuat, abox.pl tidak), lalu hasilnya ditulis ke
eval/prolog_hasil.json.

Pemakaian:
    python src/prolog_eval.py [--kb PATH_KB_PL] [--swipl swipl] [--keluaran eval/prolog_hasil.json]

Default KB: ../m1p2/ironman-ontology-part2/src/kb.pl relatif terhadap folder tubes
(bisa juga diatur lewat env var M1_KB).
"""
import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

AKAR = Path(__file__).resolve().parent.parent
KB_DEFAULT = Path(os.environ.get(
    "M1_KB", AKAR.parent.parent / "m1p2" / "ironman-ontology-part2" / "src" / "kb.pl"))
KELUARAN_DEFAULT = AKAR / "eval" / "prolog_hasil.json"

# Fakta ditulis seperti test/cq.json M1: string yang terbaca sebagai term Prolog ground
# ("30", "true", "date(...)", "[...]") dipakai sebagai term; selain itu dipakai sebagai atom.

# --- skenario fakta (diambil dari test/cq.json M1, disesuaikan dengan teks pertanyaan) ---
F_UMUR = [  # Q01, Q18: Age-Group, lahir 1980, Event 2026, divisi 40-44 (CQ1_A)
    ["P_A", "rdf_type", "PartisipasiAgeGroup"], ["P_A", "hasAtlet", "Atlet_A"],
    ["Atlet_A", "hasTahunLahir", "1980"], ["P_A", "inLomba", "Event2026"],
    ["Event2026", "hasEventYear", "2026"], ["P_A", "competesInDivision", "Div_40_44"],
    ["Div_40_44", "hasMinAge", "40"], ["Div_40_44", "hasMaxAge", "44"]]
F_PRO_WETSUIT = [  # Q03, Q15: Pro, wetsuit, air 22,5 C (CQ3)
    ["P_G", "rdf_type", "PartisipasiPro"], ["P_G", "wearsWetsuit", "W_G"],
    ["P_G", "inLomba", "L_225"], ["L_225", "hasWaterTemp", "22.5"]]
F_KARTU_MERAH = [  # Q08, Q16 (CQ8)
    ["P_M", "menerimaKartu", "KartuMerah_1"], ["KartuMerah_1", "rdf_type", "KartuMerah"]]
F_PEMENANG = [  # Q14, Q17: R 10 jam (600), S 10 jam 30 (630), keduanya memenuhi cut-off (CQ14)
    ["P_R", "inLomba", "Event2026"], ["P_S", "inLomba", "Event2026"],
    ["P_R", "sudahStart", "true"], ["P_R", "melewatiGarisFinish", "true"],
    ["P_R", "hasWaktuFinishMenit", "600"], ["P_R", "hasWaktuRenangMenit", "60"],
    ["P_R", "hasWaktuSepedaMenit", "330"],
    ["P_S", "sudahStart", "true"], ["P_S", "melewatiGarisFinish", "true"],
    ["P_S", "hasWaktuFinishMenit", "630"], ["P_S", "hasWaktuRenangMenit", "65"],
    ["P_S", "hasWaktuSepedaMenit", "340"]]
F_DRAFT_30 = [  # Q06: satu zona draft 30 detik di lintasan sepeda biasa (CQ6, dipangkas ke 1 draft)
    ["P_X", "berada", "Draft_1"], ["Draft_1", "hasDurasiDetik", "30"],
    ["P_X", "dikenaiPenaltiDi", "SegmenSepeda_1"], ["SegmenSepeda_1", "rdf_type", "SegmenSepeda"]]
F_DRAFT_BELOKAN = [  # Q09 (CQ9)
    ["P_Y", "berada", "Draft_4"], ["Draft_4", "hasDurasiDetik", "30"],
    ["Draft_4", "hasKonteksDraft", "belokanTajam"]]
F_TIGA_BIRU = [  # Q10: 3 kartu biru, finish 13 jam (780), renang 80, sepeda 400 (CQ10)
    ["P_Z", "menerimaKartu", "KartuBiru_1"], ["P_Z", "menerimaKartu", "KartuBiru_2"],
    ["P_Z", "menerimaKartu", "KartuBiru_3"], ["KartuBiru_1", "rdf_type", "KartuBiru"],
    ["KartuBiru_2", "rdf_type", "KartuBiru"], ["KartuBiru_3", "rdf_type", "KartuBiru"],
    ["P_Z", "inLomba", "Event2026"], ["P_Z", "sudahStart", "true"],
    ["P_Z", "melewatiGarisFinish", "true"], ["P_Z", "hasWaktuFinishMenit", "780"],
    ["P_Z", "hasWaktuRenangMenit", "80"], ["P_Z", "hasWaktuSepedaMenit", "400"]]
F_SEPEDA = [  # Q07 (CQ7)
    ["P_K", "memberiPerlengkapanKe", "P_L"], ["P_K", "memberikan", "Sepeda_S1"],
    ["Sepeda_S1", "rdf_type", "PerlengkapanUtama"]]


def k(individu, kelas, harapan):
    """Satu kueri classify/2; harapan = hasil yang sesuai jawaban_benar pertanyaan.json."""
    return {"individu": individu, "kelas": kelas, "harapan": harapan}


KASUS = [
    {"id": "Q01", "m1": "CQ1_A", "fakta": F_UMUR,
     "utama": k("P_A", "age_division_violation", True)},
    {"id": "Q02", "m1": "CQ2_E", "fakta": [
        ["P_E", "rdf_type", "PartisipasiAgeGroup"], ["P_E", "inWaveNonKompetitif", "false"],
        ["P_E", "wearsWetsuit", "W_E"], ["P_E", "inLomba", "L_26"], ["L_26", "hasWaterTemp", "26.5"]],
     "utama": k("P_E", "wetsuit_temperature_violation", True)},
    {"id": "Q03", "m1": "CQ3", "fakta": F_PRO_WETSUIT,
     "utama": k("P_G", "wetsuit_temperature_violation", True)},
    {"id": "Q04", "m1": "CQ4", "fakta": [
        ["P_C", "rdf_type", "PartisipasiAgeGroup"], ["Atlet_C", "participatesIn", "P_C"],
        ["Atlet_C", "hasIronmanProMembership", "true"]],
     "utama": k("P_C", "pro_age_group_violation", True)},
    {"id": "Q05", "m1": "CQ5", "fakta": [
        ["P_W1", "wearsWetsuit", "W1"], ["W1", "hasPiece", "W1_atas"], ["W1", "hasPiece", "W1_bawah"],
        ["W1_atas", "hasPieceThickness", "3.0"], ["W1_bawah", "hasPieceThickness", "2.0"],
        ["W1", "hasOverlapGroup", "['W1_atas','W1_bawah']"]],
     "utama": k("P_W1", "wetsuit_thickness_violation", False)},
    {"id": "Q06", "m1": "CQ6_F (+CQ6_B, CQ6_E)", "fakta": F_DRAFT_30,
     "utama": k("P_X", "menjalani_penalti_di_penalty_tent", True),
     "tambahan": [k("Draft_1", "pelanggaran_drafting", True),
                  k("P_X", "penalti_waktu_5_menit", True),
                  k("P_X", "dsq", False)],
     "catatan": "Rantai R4->R8->R9->R1 dicek dengan kueri tambahan; kartu biru tidak punya "
                "kelas unary (kartu_biru_diterima/2), jadi dibuktikan lewat penalti_waktu_5_menit."},
    {"id": "Q07", "m1": "CQ7_A + CQ7_B", "fakta": F_SEPEDA,
     "utama": k("P_K", "dsq", True), "tambahan": [k("P_L", "dsq", True)],
     "catatan": "Benar hanya jika pemberi (P_K) dan penerima (P_L) sama-sama DSQ. "
                "Fakta 'K tidak bisa melanjutkan' tidak dimodelkan di KB (R6 tidak mensyaratkannya)."},
    {"id": "Q08", "m1": "CQ8", "fakta": F_KARTU_MERAH, "utama": k("P_M", "dsq", True)},
    {"id": "Q09", "m1": "CQ9_B (+CQ9_A)", "fakta": F_DRAFT_BELOKAN,
     "utama": k("P_Y", "menerima_penalti_waktu", False),
     "tambahan": [k("Draft_4", "pelanggaran_drafting", False)]},
    {"id": "Q10", "m1": "CQ10_A (+CQ10_B)", "fakta": F_TIGA_BIRU,
     "utama": k("P_Z", "status_dsq", True), "tambahan": [k("P_Z", "finisher", False)]},
    {"id": "Q11", "m1": "CQ11", "fakta": [
        ["P_N", "inLomba", "Event2026"], ["P_N", "sudahStart", "true"],
        ["P_N", "melewatiGarisFinish", "true"], ["P_N", "hasWaktuFinishMenit", "990"],
        ["P_N", "hasWaktuRenangMenit", "150"], ["P_N", "hasWaktuSepedaMenit", "500"]],
     "utama": k("P_N", "partisipasi_nc", True)},
    {"id": "Q12", "m1": "CQ12_O", "fakta": [
        ["P_O", "inLomba", "Event2026"], ["P_O", "sudahStart", "true"],
        ["P_O", "melewatiGarisFinish", "false"]],
     "utama": k("P_O", "partisipasi_dnf", True),
     "catatan": "Waktu split CQ12_O (renang 75, sepeda 420) dihapus karena tidak ada di teks pertanyaan."},
    {"id": "Q13", "m1": "CQ13_A (+CQ13_B)", "fakta": [
        ["P_Q", "rdf_type", "PartisipasiOpen"], ["P_Q", "inLomba", "Event2026"],
        ["P_Q", "sudahStart", "true"], ["P_Q", "melewatiGarisFinish", "true"],
        ["P_Q", "hasWaktuFinishMenit", "660"], ["P_Q", "hasWaktuRenangMenit", "70"],
        ["P_Q", "hasWaktuSepedaMenit", "360"]],
     "utama": k("P_Q", "berhak_penghargaan", False),
     "tambahan": [k("P_Q", "berhak_slot_world_championship", False)]},
    {"id": "Q14", "m1": "CQ14_R + CQ14_S", "fakta": F_PEMENANG,
     "utama": k("P_R", "pemenang", True), "tambahan": [k("P_S", "pemenang", False)],
     "catatan": "Split renang/sepeda (R 60/330, S 65/340) diambil dari CQ14 M1 sebagai "
                "representasi 'memenuhi seluruh cut-off'."},
    {"id": "Q15", "m1": "CQ3 (parafrase Q03)", "fakta": F_PRO_WETSUIT,
     "utama": k("P_G", "wetsuit_temperature_violation", True)},
    {"id": "Q16", "m1": "CQ8 (parafrase Q08)", "fakta": F_KARTU_MERAH,
     "utama": k("P_M", "dsq", True)},
    {"id": "Q17", "m1": "CQ14 (parafrase Q14)", "fakta": F_PEMENANG,
     "utama": k("P_R", "pemenang", True), "tambahan": [k("P_S", "pemenang", False)],
     "catatan": "Atlet tanpa nama di pertanyaan; P_R = atlet 10 jam, P_S = atlet 10 jam 30 menit."},
    {"id": "Q18", "m1": "CQ1_A (parafrase Q01)", "fakta": F_UMUR,
     "utama": k("P_A", "age_division_violation", True),
     "catatan": "Pertanyaan 'sesuai ketentuan?'; jawaban 'Tidak sesuai' = classify pelanggaran true."},
]

DRIVER = r"""
:- use_module(library(http/json)).
:- initialization(main, main).

json_term(Value, Term) :-
    string(Value), !,
    (   catch(term_string(Parsed, Value), _, fail), ground(Parsed)
    ->  Term = Parsed
    ;   atom_string(Term, Value)
    ).
json_term(Value, Value).

json_fact([S0, P0, O0], triple(S, P, O)) :-
    json_term(S0, S), json_term(P0, P), json_term(O0, O).

proof_rules(Proof, Rules) :-
    findall(R, sub_term(bukti(R, _, _), Proof), All), list_to_set(All, Rules).

run_query(Q, _{individu:IndS, kelas:KelS, hasil:Hasil, aturan:Rules, alasan:Alasan}) :-
    atom_string(Ind, Q.individu), atom_string(Kel, Q.kelas),
    IndS = Q.individu, KelS = Q.kelas,
    catch(( classify(Ind, Kel) -> Hasil = true ; Hasil = false ), E,
          ( Hasil = error, format(string(Err), "~q", [E]) )),
    (   Hasil == true
    ->  catch(( explain(classify(Ind, Kel), Proof) -> proof_rules(Proof, Rs) ; Rs = [] ), _, Rs = []),
        maplist(atom_string, Rs, Rules), Alasan = []
    ;   Hasil == false
    ->  catch(( why_not(classify(Ind, Kel), Reasons) -> true ; Reasons = [] ), _, Reasons = []),
        findall(R, member(gagal(R, _), Reasons), Rs0), list_to_set(Rs0, Rs),
        maplist(atom_string, Rs, Rules),
        findall(T, ( member(gagal(R, G), Reasons),
                     \+ sub_atom(R, 0, _, _, derive_),
                     copy_term(G, G1), numbervars(G1, 0, _),
                     format(string(T), "~w gagal pada ~W", [R, G1, [quoted(true), numbervars(true)]]) ),
                Alasan)
    ;   Rules = [], Alasan = [Err]
    ).

main :-
    % Path kb.pl dikirim di dalam JSON kasus: argumen berakhiran .pl akan dimuat swipl sebagai skrip.
    current_prolog_flag(argv, [CasePath|_]),
    setup_call_cleanup(open(CasePath, read, In, [encoding(utf8)]),
                       json_read_dict(In, Case), close(In)),
    atom_string(KbPath, Case.kb),
    consult(KbPath),
    retractall(triple(_, _, _)),
    maplist(json_fact, Case.fakta, Facts),
    maplist(assertz, Facts),
    maplist(run_query, Case.kueri, Results),
    with_output_to(string(S), json_write_dict(current_output, Results, [width(0)])),
    format("~s~n", [S]).
"""


def kueri_str(q):
    return f"classify('{q['individu']}', {q['kelas']})"


def ringkas(r):
    if r["hasil"] is True:
        return "true (explain: " + ", ".join(r["aturan"]) + ")"
    if r["hasil"] is False:
        alasan = "; ".join(r["alasan"]) if r["alasan"] else "tidak ada aturan yang cocok"
        return "false (why_not: " + alasan + ")"
    return "error: " + "; ".join(r["alasan"])


def jalankan_kasus(kasus, kb, swipl, tmpdir):
    semua = [kasus["utama"]] + kasus.get("tambahan", [])
    path_kasus = Path(tmpdir) / f"{kasus['id']}.json"
    path_kasus.write_text(json.dumps({"kb": str(kb), "fakta": kasus["fakta"], "kueri": semua}), encoding="utf-8")
    path_driver = Path(tmpdir) / "driver.pl"
    proses = subprocess.run(
        [swipl, "-q", str(path_driver), str(path_kasus)],
        capture_output=True, text=True, encoding="utf-8", timeout=60)
    if proses.returncode != 0:
        raise RuntimeError(f"{kasus['id']}: swipl gagal\n{proses.stderr}")
    baris = [b for b in proses.stdout.splitlines() if b.strip().startswith("[")]
    hasil = json.loads(baris[-1])
    for q, r in zip(semua, hasil):
        # json_write_dict menulis true/false sebagai boolean JSON; error sebagai string "error"
        r["sesuai"] = (r["hasil"] is q["harapan"])
    return semua, hasil


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--kb", default=str(KB_DEFAULT))
    ap.add_argument("--swipl", default="swipl")
    ap.add_argument("--keluaran", default=str(KELUARAN_DEFAULT))
    args = ap.parse_args()
    kb = Path(args.kb).resolve()
    if not kb.exists():
        sys.exit(f"kb.pl tidak ditemukan: {kb}")

    keluaran = []
    with tempfile.TemporaryDirectory() as tmp:
        (Path(tmp) / "driver.pl").write_text(DRIVER, encoding="utf-8")
        for kasus in KASUS:
            semua, hasil = jalankan_kasus(kasus, kb, args.swipl, tmp)
            utama, r_utama = semua[0], hasil[0]
            tambahan = [{"kueri_prolog": kueri_str(q), "harapan": q["harapan"],
                         "hasil_prolog": ringkas(r), "sesuai": r["sesuai"]}
                        for q, r in zip(semua[1:], hasil[1:])]
            # benar_prolog: kueri utama DAN semua kueri tambahan sesuai jawaban_benar
            benar = all(r["sesuai"] for r in hasil)
            keluaran.append({
                "id": kasus["id"],
                "kueri_prolog": kueri_str(utama),
                "fakta_prolog": kasus["fakta"],
                "hasil_prolog": ringkas(r_utama),
                "benar_prolog": benar,
                "harapan_kueri_utama": utama["harapan"],
                "kueri_tambahan": tambahan,
                "kasus_m1": kasus["m1"],
                "catatan_prolog": kasus.get("catatan"),
            })
            tanda = "OK " if benar else "XX "
            print(f"{tanda}{kasus['id']}  {kueri_str(utama)}  -> {ringkas(r_utama)}")
            for t in tambahan:
                print(f"      + {t['kueri_prolog']}  -> {t['hasil_prolog']}"
                      f"{'' if t['sesuai'] else '  [TIDAK SESUAI]'}")

    Path(args.keluaran).write_text(json.dumps(keluaran, ensure_ascii=False, indent=2) + "\n",
                                   encoding="utf-8")
    n = sum(h["benar_prolog"] for h in keluaran)
    print(f"\nbenar_prolog: {n}/{len(keluaran)}  -> {args.keluaran}")


if __name__ == "__main__":
    main()
